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
import json, os, re, shutil, sys, tempfile, time

from lib import agent, arms as arms_lib, ballerina, config as config_lib, scrub, tasks as tasks_lib, trace as trace_lib


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def slug(text):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")


def matrix(resolved, tasks):
    """Arms alternate inside each (rep, task, model) so drift hits every arm alike."""
    entries = []
    for rep in range(1, max(resolved["reps"].values()) + 1):
        for task in tasks:
            if rep > resolved["reps"][task["kind"]]:
                continue
            for model in resolved["models"]:
                for arm in resolved["arms"]:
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
    template = None
    if any(a["discover"] for a in resolved["arms"]):
        log(f"preparing a Ballerina home with bal discover {resolved['discover_version']}")
        template = ballerina.build_template(os.path.join(batch, "env", "bal-home"), resolved["discover_version"])
    else:
        template = os.path.join(batch, "env", "bal-home-empty")
        os.makedirs(template, exist_ok=True)
    fallback = ballerina.fallback_bin(os.path.join(batch, "env", "no-discover-bin")) \
        if any(not a["discover"] for a in resolved["arms"]) else None

    models = {}
    with tempfile.TemporaryDirectory(prefix="bench-preflight-") as tmp:
        for model in resolved["models"]:
            cfg = os.path.join(tmp, slug(model["id"])); os.makedirs(cfg, exist_ok=True)
            got, source = agent.preflight(model["id"], model["effort"], cfg, agent.run_env({}), tmp)
            require(source == "ANTHROPIC_API_KEY", f"model {model['id']}: Claude Code billed {source!r}, not ANTHROPIC_API_KEY")
            models[(model["id"], model["effort"])] = got
            log(f"model {model['id']} (effort {model['effort'] or 'default'}) -> {got}")

    manifest = {"batch_id": batch_id, "config_hash": digest, "config": {k: v for k, v in resolved.items()},
                "task_set_version": resolved["task_set_version"], "resolved_models": {f"{k[0]}:{k[1] or ''}": v for k, v in models.items()},
                "versions": {"ballerina": bal_version, "claude": os.popen("claude --version 2>/dev/null").read().strip(),
                             "python": sys.version.split()[0]},
                "started": json.load(open(manifest_path))["started"] if os.path.exists(manifest_path) else time.strftime("%Y-%m-%dT%H:%M:%S")}
    json.dump(manifest, open(manifest_path, "w"), indent=2)

    secrets = scrub.secrets()
    spent = 0.0
    for name in os.listdir(os.path.join(batch, "runs")):
        meta = os.path.join(batch, "runs", name, "meta.json")
        if os.path.exists(meta):
            spent += json.load(open(meta)).get("cost_usd") or 0
    try:
        for index, entry in enumerate(entries, 1):
            name = run_name(entry)
            run_dir = os.path.join(batch, "runs", name)
            if os.path.exists(os.path.join(run_dir, "meta.json")):
                continue
            if spent >= resolved["budget_usd"]:
                log(f"budget ${resolved['budget_usd']:.2f} reached (spent ${spent:.2f}); stopping")
                break
            for attempt in (1, 2, 3):
                meta = execute(entry, run_dir, attempt, arm_dirs[entry["arm"]["name"]], template, fallback, resolved,
                               models[(entry["model"]["id"], entry["model"]["effort"])], secrets)
                spent += meta.get("cost_usd") or 0
                if meta["void"] and attempt < 3:
                    void_dir = f"{run_dir}.void{attempt}"
                    shutil.rmtree(void_dir, ignore_errors=True)
                    os.replace(run_dir, void_dir)
                    log(f"    void (skill not loaded from the arm), re-running")
                    continue
                break
            log(f"{index}/{len(entries)} {name}: {meta['status']}{' (void)' if meta['void'] else ''} "
                f"${meta.get('cost_usd') or 0:.3f} {meta.get('wall_s') or 0:.0f}s  {meta.get('evidence', '')[:80]}")
    except agent.StopBatch as stop:
        log(f"STOP: {stop}. Finished runs are kept; restart with --batch-id {batch_id} once it is fixed.")
        return batch
    log(f"done: {batch}  (spent ${spent:.2f}); run: bench.py report {batch}")
    return batch


def execute(entry, run_dir, attempt, arm_dir, template, fallback, resolved, resolved_model, secrets):
    task, model, arm = entry["task"], entry["model"], entry["arm"]
    kind = task["kind"]
    shutil.rmtree(run_dir, ignore_errors=True)
    os.makedirs(run_dir)
    scratch = tempfile.mkdtemp(prefix="bench-")
    try:
        work = os.path.join(scratch, "work"); os.makedirs(work)
        config_dir = os.path.join(scratch, "claude-config"); os.makedirs(config_dir)
        home, cache = ballerina.run_home(template, scratch)
        env = agent.run_env({"BALLERINA_HOME_DIR": home, "BAL_DISCOVER_CACHE_DIR": cache},
                            None if arm["discover"] else fallback)
        started = time.strftime("%Y-%m-%dT%H:%M:%S")
        clock = time.monotonic()
        result, events = agent.run_claude(task["prompt"], arm_dir, model["id"], model["effort"], kind, work, config_dir,
                                          env, run_dir, resolved["timeouts_s"][kind], resolved["run_budget_usd"].get(kind))
        wall = round(time.monotonic() - clock, 1)
        try:
            agent.check_stop(result)
        except agent.StopBatch:
            shutil.rmtree(run_dir, ignore_errors=True)
            raise
        init = agent.init_event(events)
        loaded = agent.skill_loaded_from(events, arm_dir)
        trace = trace_lib.build(events)
        facts = trace_lib.facts(trace)
        json.dump({**trace, "facts": facts}, open(os.path.join(run_dir, "trace.json"), "w"), indent=1)
        if kind == "answer":
            answer = (result or {}).get("result") or ""
            open(os.path.join(run_dir, "answer.md"), "w").write(answer)
            verdict = tasks_lib.score_answer(task, answer) if answer else {"status": "fail", "evidence": "no answer"}
            json.dump(verdict, open(os.path.join(run_dir, "score.json"), "w"), indent=1)
        else:
            transcript = next((os.path.join(d, f) for d, _, fs in os.walk(os.path.join(run_dir, "transcripts"))
                               for f in fs if f.endswith(".jsonl") and "subagents" not in d), None)
            verdict = tasks_lib.grade_build(task, work, env, os.path.join(run_dir, "checks.json"), transcript)
            shutil.copytree(work, os.path.join(run_dir, "work"),
                            ignore=shutil.ignore_patterns("target", ".ballerina", "node_modules"))
        usage = (result or {}).get("usage") or {}
        plugins = [p.get("name") for p in init.get("plugins", [])]
        meta = {
            "task": task["id"], "kind": kind, "arm": arm["name"], "arm_sha": arm["sha"], "discover": arm["discover"],
            "model": model["id"], "effort": model["effort"], "resolved_model": resolved_model, "rep": entry["rep"],
            "attempt": attempt, "started": started, "wall_s": wall,
            "status": verdict["status"], "evidence": verdict["evidence"],
            "void": not loaded, "timed_out": any(x["e"].get("type") == "bench_timeout" for x in events),
            "cost_usd": (result or {}).get("total_cost_usd"), "turns": (result or {}).get("num_turns"),
            "tokens": {k: usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens",
                                                     "cache_read_input_tokens", "output_tokens")},
            "api_key_source": init.get("apiKeySource"), "plugins": plugins,
            "extra_plugins": [p for p in plugins if p != "ballerina"], "claude_model": init.get("model"),
            "facts": facts,
        }
        json.dump(meta, open(os.path.join(run_dir, "meta.json"), "w"), indent=1)
        scrub.scrub_tree(run_dir, secrets)
        return meta
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
