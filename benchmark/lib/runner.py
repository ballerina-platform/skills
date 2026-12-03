# Copyright (c) 2026, WSO2 LLC. (https://www.wso2.com).
#
# WSO2 LLC. licenses this file to you under the Apache License,
# Version 2.0 (the "License"); you may not use this file except
# in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied. See the License for the
# specific language governing permissions and limitations
# under the License.
"""Run a batch: every task x model x arm x repetition, restartable, within a budget."""
import fcntl, glob, json, os, re, shutil, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

from lib import agent, arms as arms_lib, ballerina, config as config_lib, scrub, tasks as tasks_lib, trace as trace_lib


PAUSE = "PAUSE"
MAX_WAIT_S = 12 * 3600


class Paused(Exception):
    """bench.py pause was run for this batch."""


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def slug(text):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")


def matrix(resolved, tasks):
    """Every arm runs once per (rep, task, model); which arm goes first rotates, so drift and a budget stop hit all."""
    entries, arms = [], resolved["arms"]
    for rep in range(1, max(resolved["reps"].values()) + 1):
        for index, task in enumerate(tasks):
            if rep > resolved["reps"][task["kind"]]:
                continue
            shift = (rep - 1 + index) % len(arms)
            for model in resolved["models"]:
                for arm in arms[shift:] + arms[:shift]:
                    entries.append({"task": task, "model": model, "arm": arm, "rep": rep})
    return entries


def run_name(entry):
    model = slug(entry["model"]["id"] + (f"-{entry['model']['effort']}" if entry["model"]["effort"] else ""))
    return f"{entry['task']['id']}__{entry['arm']['name']}__{model}__r{entry['rep']}"


def in_container():
    return os.path.exists("/.dockerenv") or os.environ.get("BENCH_IN_CONTAINER") == "1"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def online():
    """True when the Anthropic API (or ANTHROPIC_BASE_URL) and Ballerina Central both answer."""
    api = urllib.parse.urlsplit(os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com")
    api_url = f"{api.scheme}://{api.hostname}" + (f":{api.port}" if api.port else "")
    for url in (api_url, "https://central.ballerina.io"):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=10):
                pass
        except urllib.error.HTTPError:
            pass
        except Exception:
            return False
    return True


def hold(batch, why, seconds):
    """Wait out a limit or an outage, in steps, so that a pause request ends the wait."""
    log(f"    waiting {max(1, seconds // 60)} min: {why} (to stop: bench.py pause {batch})")
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if os.path.exists(os.path.join(batch, PAUSE)):
            raise Paused()
        time.sleep(min(10, max(0, end - time.monotonic())))


def set_aside(run_dir, kind):
    """Keep a failed attempt as <run>.<kind><n>, numbered past any earlier ones (also from before a restart)."""
    n = len(glob.glob(f"{glob.escape(run_dir)}.{kind}[0-9]*")) + 1
    os.replace(run_dir, f"{run_dir}.{kind}{n}")


def finished(run_dir):
    meta = os.path.join(run_dir, "meta.json")
    return os.path.exists(meta) and json.load(open(meta)).get("status") != "wait"


def lock(batch):
    """Hold <batch>/LOCK until the returned handle is closed, so two processes never run one batch."""
    handle = open(os.path.join(batch, "LOCK"), "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit(f"{batch} is already running in another process; a paused batch stops after its current "
                         "run, so resume it once that process has ended") from None
    return handle


def run_entry(batch, run_dir, run_once, budget_left):
    """One matrix entry. Voids and infrastructure errors are re-run twice at most; limits, outages and machine sleep
    are waited out (backing off to 15 min, 12 h of waiting at most) and don't count as attempts. No attempt starts
    once this entry has spent budget_left. Returns (meta, cost)."""
    attempt, delay, held, cost, waiting = 1, 60, 0, 0.0, False
    while True:
        if os.path.exists(os.path.join(batch, PAUSE)):
            raise Paused()
        if cost >= budget_left:
            raise agent.StopBatch(f"the budget ran out while re-running {os.path.basename(run_dir)}")
        if not waiting or online():
            meta = run_once(attempt)
            cost += meta.get("budget_charge", meta.get("cost_usd") or 0)
            if meta["status"] != "wait":
                if (meta["void"] or meta["status"] == "error") and attempt < 3:
                    set_aside(run_dir, "void")
                    log(f"    {'void (skill not loaded from the arm, or loaded in a no-skill arm)' if meta['void'] else 'infrastructure error'}: "
                        f"{meta['evidence'][:80]}; re-running")
                    attempt += 1
                    continue
                return meta, cost
            why = meta["evidence"]
            set_aside(run_dir, "void-wait")
        else:
            why = "the Anthropic API or Ballerina Central can't be reached"
        waiting = True
        if held >= MAX_WAIT_S:
            raise agent.StopBatch(f"still waiting after {held // 3600} h: {why}")
        hold(batch, why, delay)
        held += delay
        delay = min(delay * 2, 900)


def run_batch(config, results_root, batch_id=None, dry_run=False, unsafe_host=False):
    resolved = config_lib.resolve(config)
    all_tasks = tasks_lib.all_tasks()
    tasks = [all_tasks[t] for t in resolved["task_ids"]]
    entries = matrix(resolved, tasks)
    by_kind = {}
    for e in entries:
        by_kind[e["task"]["kind"]] = by_kind.get(e["task"]["kind"], 0) + 1
    estimate = sum(n * resolved["estimate_usd"].get(k, 0.2) for k, n in by_kind.items())
    log(f"{len(entries)} runs ({', '.join(f'{n} {k}' for k, n in by_kind.items())}) over {len(tasks)} tasks, "
        f"{len(resolved['models'])} model(s), {len(resolved['arms'])} arm(s); rough cost ${estimate:.2f} "
        f"(Sonnet-based estimate); budget ${resolved['budget_usd']:.2f}")
    if dry_run:
        for e in entries:
            print("  " + run_name(e))
        return None

    require(shutil.which("claude"), "claude (Claude Code CLI) is not on PATH")
    require(shutil.which("bal"), "bal (Ballerina) is not on PATH")
    require(os.environ.get("ANTHROPIC_API_KEY"), "set ANTHROPIC_API_KEY: the benchmark bills an API key, not a subscription")
    if any(t["kind"] == "build" for t in tasks) and not in_container() and not unsafe_host:
        raise SystemExit("build tasks run an agent with a full shell; run inside a container (see benchmark/Dockerfile) "
                         "or pass --unsafe-host to accept the risk on this machine")
    bal_version = ballerina.version()
    for task in tasks:
        if task.get("ballerina") and task["ballerina"] != (bal_version or "").split("-")[0]:
            log(f"warning: {task['id']} expects Ballerina {task['ballerina']}, found {bal_version}")

    batch_id = batch_id or config_lib.batch_id(config)
    batch = os.path.join(results_root, batch_id)
    os.makedirs(os.path.join(batch, "runs"), exist_ok=True)
    _lock = lock(batch)
    if os.path.exists(os.path.join(batch, PAUSE)):
        os.remove(os.path.join(batch, PAUSE))
    manifest_path = os.path.join(batch, "manifest.json")
    digest = config_lib.config_hash(resolved)
    if os.path.exists(manifest_path):
        old = json.load(open(manifest_path))
        require(old["config_hash"] == digest, f"{batch_id} was started with a different configuration "
                                              f"({old['config_hash']} vs {digest}); start a new batch")
    tmp_root = os.path.realpath(tempfile.gettempdir())
    require(not tmp_root.startswith(os.path.realpath(os.path.expanduser("~")) + os.sep),
            f"the temp dir {tmp_root} is inside $HOME, where a user CLAUDE.md could reach the agent; set TMPDIR")

    arm_dirs = {a["name"]: arms_lib.export(resolved["repo"], a, os.path.join(batch, "arms", a["name"]))
                for a in resolved["arms"]}
    templates = {}
    if any(a["discover"] for a in resolved["arms"]):
        log(f"preparing a Ballerina home with bal discover {resolved['discover_version']}")
        templates[True] = ballerina.build_template(os.path.join(batch, "env", "bal-home"), resolved["discover_version"])
    if any(not a["discover"] for a in resolved["arms"]):
        templates[False] = ballerina.build_template(os.path.join(batch, "env", "bal-home-no-discover"), None)

    models = {}
    with tempfile.TemporaryDirectory(prefix="bench-preflight-") as tmp:
        for model in resolved["models"]:
            cfg = os.path.join(tmp, slug(model["id"])); os.makedirs(cfg, exist_ok=True)
            try:
                got, source = agent.preflight(model["id"], model["effort"], cfg, agent.run_env({}), tmp)
            except agent.StopBatch as stop:
                raise SystemExit(f"STOP: {stop}") from None
            require(source == "ANTHROPIC_API_KEY", f"model {model['id']}: Claude Code billed {source!r}, not ANTHROPIC_API_KEY")
            models[(model["id"], model["effort"])] = got
            log(f"model {model['id']} (effort {model['effort'] or 'default'}) -> {got}")

    claude_version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    resolved_models = {f"{k[0]}:{k[1] or ''}": v for k, v in models.items()}
    versions = {"ballerina": bal_version, "claude": claude_version, "python": sys.version.split()[0]}
    if os.path.exists(manifest_path):
        old = json.load(open(manifest_path))
        drift = [f"{k}: {old['versions'].get(k)} -> {versions[k]}" for k in ("ballerina", "claude") if old["versions"].get(k) != versions[k]]
        drift += [f"model {k}: {old['resolved_models'].get(k)} -> {v}" for k, v in resolved_models.items()
                  if old["resolved_models"].get(k) != v]
        require(not drift, f"{batch_id} can't be continued: {'; '.join(drift)}. Start a new batch.")
        manifest = dict(old, restarts=old.get("restarts", []) + [time.strftime("%Y-%m-%dT%H:%M:%S")],
                        config=dict(old["config"], budget_usd=resolved["budget_usd"], reps=resolved["reps"]))
    else:
        manifest = {"batch_id": batch_id, "config_hash": digest, "config": resolved,
                    "task_set_version": resolved["task_set_version"], "resolved_models": resolved_models,
                    "versions": versions, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with open(manifest_path, "w") as handle:
        json.dump(manifest, handle, indent=2)

    secrets = scrub.secrets()
    spent = 0.0
    for name in os.listdir(os.path.join(batch, "runs")):
        meta = os.path.join(batch, "runs", name, "meta.json")
        if os.path.exists(meta):
            recorded = json.load(open(meta))
            spent += recorded.get("budget_charge", recorded.get("cost_usd") or 0)
    try:
        for index, entry in enumerate(entries, 1):
            name = run_name(entry)
            run_dir = os.path.join(batch, "runs", name)
            if finished(run_dir):
                continue
            if spent >= resolved["budget_usd"]:
                log(f"budget ${resolved['budget_usd']:.2f} reached (spent ${spent:.2f}); stopping")
                break
            meta, cost = run_entry(batch, run_dir, lambda attempt: execute(
                entry, run_dir, attempt, arm_dirs[entry["arm"]["name"]], templates[entry["arm"]["discover"]],
                resolved, models[(entry["model"]["id"], entry["model"]["effort"])], secrets, claude_version),
                resolved["budget_usd"] - spent)
            spent += cost
            log(f"{index}/{len(entries)} {name}: {meta['status']}{' (void)' if meta['void'] else ''} "
                f"${meta.get('cost_usd') or 0:.3f} {meta.get('wall_s') or 0:.0f}s  {meta.get('evidence', '')[:80]}")
    except Paused:
        log(f"paused; finished runs are kept. Continue with: bench.py resume {batch}")
        return batch
    except agent.StopBatch as stop:
        log(f"STOP: {stop}. Finished runs are kept; continue with: bench.py resume {batch} once it is fixed.")
        return batch
    log(f"done: {batch}  (spent ${spent:.2f}); run: bench.py report {batch}")
    return batch


def execute(entry, run_dir, attempt, arm_export, template, resolved, resolved_model, secrets, claude_version):
    task, model, arm = entry["task"], entry["model"], entry["arm"]
    kind = task["kind"]
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(run_dir)
    scratch = tempfile.mkdtemp(prefix="bench-")
    try:
        work = os.path.join(scratch, "work"); os.makedirs(work)
        config_dir = os.path.join(scratch, "claude-config"); os.makedirs(config_dir)
        arm_dir = os.path.join(scratch, "plugin")
        shutil.copytree(arm_export, arm_dir)
        home, cache = ballerina.run_home(template, scratch)
        # bal (Java) takes its home from the user record, not $HOME, so it needs BALLERINA_HOME_DIR as well.
        env = agent.run_env({"HOME": home, "BALLERINA_HOME_DIR": os.path.join(home, ".ballerina"), "BAL_DISCOVER_CACHE_DIR": cache})
        started = time.strftime("%Y-%m-%dT%H:%M:%S")
        clock, wall_clock = time.monotonic(), time.time()
        result, events = agent.run_claude(task["prompt"], arm_dir, model["id"], model["effort"], kind, work, config_dir,
                                          env, run_dir, resolved["timeouts_s"][kind], resolved["run_budget_usd"].get(kind))
        wall = round(time.monotonic() - clock, 1)
        timed_out = any(x["e"].get("type") == "bench_timeout" for x in events)
        init = agent.init_event(events)
        try:
            outcome, why = agent.classify(result, init, timed_out)
        except agent.StopBatch:
            shutil.rmtree(run_dir, ignore_errors=True)
            raise
        loaded = agent.skill_loaded_from(events, arm_dir)
        trace = trace_lib.build(events, trace_lib.transcript_usage(os.path.join(run_dir, "transcripts")))
        facts = trace_lib.facts(trace)
        with open(os.path.join(run_dir, "trace.json"), "w") as handle:
            json.dump({**trace, "facts": facts}, handle, indent=1)
        if outcome in ("infra", "wait"):
            verdict = {"status": "error" if outcome == "infra" else "wait", "evidence": why}
        elif kind == "answer":
            answer = (result or {}).get("result") or ""
            with open(os.path.join(run_dir, "answer.md"), "w") as handle:
                handle.write(answer)
            verdict = tasks_lib.score_answer(task, answer) if answer else {"status": "fail", "evidence": why or "no answer"}
            with open(os.path.join(run_dir, "score.json"), "w") as handle:
                json.dump(verdict, handle, indent=1)
        else:
            transcript = next((os.path.join(d, f) for d, _, fs in os.walk(os.path.join(run_dir, "transcripts"))
                               for f in fs if f.endswith(".jsonl") and "subagents" not in d), None)
            grade_env = dict(env)
            grade_env.pop("ANTHROPIC_API_KEY", None)
            verdict = tasks_lib.grade_build(task, work, grade_env, os.path.join(run_dir, "checks.json"), transcript,
                                            task.get("timeout_s", 900))
            shutil.copytree(work, os.path.join(run_dir, "work"), symlinks=True,
                            ignore=shutil.ignore_patterns("target", ".ballerina", "node_modules"))
        # The monotonic clock stops while the machine sleeps; the wall clock doesn't.
        slept = (time.time() - wall_clock) - (time.monotonic() - clock)
        if slept > 60:
            verdict = {"status": "wait", "evidence": f"the machine slept for {slept / 60:.0f} min during the run"}
        elif verdict["status"] in ("fail", "error") and (kind == "build" or verdict["status"] == "error") and not online():
            verdict = {"status": "wait", "evidence": "the network went down during the run"}
        if outcome == "budget" and verdict["status"] != "pass":
            verdict["evidence"] = f"{why}; {verdict['evidence']}"
        if timed_out and verdict["status"] != "pass":
            verdict["evidence"] = f"timed out after {resolved['timeouts_s'][kind]}s; {verdict['evidence']}"
        usage = (result or {}).get("usage") or {}
        plugins = [p.get("name") for p in init.get("plugins", [])]
        meta = {
            "task": task["id"], "kind": kind, "arm": arm["name"], "arm_sha": arm["sha"], "arm_dirty": arm.get("dirty"),
            "discover": arm["discover"], "model": model["id"], "effort": model["effort"], "resolved_model": resolved_model,
            "claude_model": init.get("model"), "claude_version": claude_version, "rep": entry["rep"], "attempt": attempt,
            "started": started, "wall_s": wall, "status": verdict["status"], "evidence": verdict["evidence"],
            # A no-skill run that loaded the skill anyway (an organisation-managed plugin) is no baseline.
            "void": ("ballerina" in plugins or agent.skill_loaded(events)) if arm.get("source") == "none" else not loaded,
            "timed_out": timed_out,
            "cost_usd": (result or {}).get("total_cost_usd"), "turns": (result or {}).get("num_turns"),
            "budget_charge": (result or {}).get("total_cost_usd") if (result or {}).get("total_cost_usd") is not None
                             else resolved["run_budget_usd"].get(kind) or 0,
            "tokens": {k: usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                     "cache_read_input_tokens", "output_tokens")},
            "api_key_source": init.get("apiKeySource"), "plugins": plugins,
            "extra_plugins": [p for p in plugins if p != "ballerina"], "facts": facts,
        }
        with open(os.path.join(run_dir, "meta.json"), "w") as handle:
            json.dump(meta, handle, indent=1)
        return meta
    finally:
        # Services the agent backgrounds leave Claude Code's process group, but their command lines name this folder.
        if shutil.which("pkill"):
            subprocess.run(["pkill", "-KILL", "-f", re.escape(scratch)], capture_output=True)
        scrub.scrub_tree(run_dir, secrets)
        shutil.rmtree(scratch, ignore_errors=True)
