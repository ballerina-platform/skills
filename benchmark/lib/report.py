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
"""Report a batch: report.md and summary.json at the top, a page per run with its full trace."""
import collections, glob, itertools, json, os, statistics

from lib import stats

NOTE = ("Scores are automatic checks. Read the runs listed under \"Read by hand\" before claiming a result: a scorer "
        "can misread an unusual but correct answer. The answer tasks are a regression suite, picked where earlier "
        "skill versions failed, so their pass rates are not a general quality score. A run a scorer marks n/a (it "
        "can't decide) counts as not passed; the tables say how many there are.")


def arm_label(arm):
    no_discover = "" if arm["discover"] else ", no discover"
    if arm.get("source") == "none":
        return f"no skill{no_discover}"
    return f"{arm['ref']} ({(arm.get('sha') or '')[:7]}{no_discover})"


def load_runs(batch):
    runs = []
    for meta_path in sorted(glob.glob(os.path.join(batch, "runs", "*", "meta.json"))):
        if ".void" in os.path.basename(os.path.dirname(meta_path)):
            continue
        with open(meta_path) as handle:
            meta = json.load(handle)
        if meta.get("status") == "wait":
            continue
        meta["dir"] = os.path.dirname(meta_path)
        meta["name"] = os.path.basename(meta["dir"])
        runs.append(meta)
    set_aside = [d for d in glob.glob(os.path.join(batch, "runs", "*.void*")) if os.path.isdir(d)]
    metas = [os.path.join(d, "meta.json") for d in set_aside]
    return runs, {"voids": len([d for d in set_aside if ".void-wait" not in d]),
                  "waits": len([d for d in set_aside if ".void-wait" in d]),
                  "cost": sum(json.load(open(m)).get("cost_usd") or 0 for m in metas if os.path.exists(m))}


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def money(value):
    return "-" if value is None else f"${value:.3f}"


def secs(value):
    return "-" if value is None else f"{value:.0f}s"


def counted(runs):
    """Runs that measure the arm: not void, and not an infrastructure error."""
    return [r for r in runs if not r["void"] and r["status"] != "error"]


def cell_stats(runs):
    valid = counted(runs)
    passed = sum(r["status"] == "pass" for r in valid)
    lo, hi = stats.wilson(passed, len(valid))
    tok = [sum(r["tokens"].values()) for r in valid]
    return {"n": len(valid), "passed": passed, "unscored": sum(r["status"] == "n/a" for r in valid),
            "wilson": [round(lo, 2), round(hi, 2)],
            "median_cost": median([r["cost_usd"] for r in valid]), "median_wall": median([r["wall_s"] for r in valid]),
            "median_tokens": median(tok), "median_turns": median([r["turns"] for r in valid]),
            "failed_builds": sum(r["facts"]["failed_builds"] for r in valid),
            "discover_calls": sum(r["facts"]["discover_calls"] for r in valid),
            "library_agent_calls": sum(r["facts"]["library_agent_calls"] for r in valid),
            "bal_tool_writes": sum(r["facts"]["bal_tool_writes"] for r in valid),
            "void": sum(r["void"] for r in runs), "errors": sum(r["status"] == "error" for r in runs)}


def write_run_page(run):
    trace_path = os.path.join(run["dir"], "trace.json")
    trace = json.load(open(trace_path)) if os.path.exists(trace_path) else {"turns": [], "tool_calls": []}
    lines = [f"# {run['name']}", "",
             "| | |", "|---|---|"]
    for key in ("task", "kind", "arm", "arm_sha", "discover", "model", "effort", "resolved_model", "rep", "attempt",
                "started", "status", "evidence", "void", "timed_out", "cost_usd", "wall_s", "turns", "api_key_source"):
        lines.append(f"| {key} | {str(run.get(key)).replace('|', '/')[:200]} |")
    lines.append(f"| tokens | {', '.join(f'{k} {v}' for k, v in run['tokens'].items())} |")
    lines.append(f"| plugins | {', '.join(run['plugins'])} |")
    lines.append(f"| facts | {', '.join(f'{k} {v}' for k, v in run['facts'].items())} |")
    checks_path = os.path.join(run["dir"], "checks.json")
    if os.path.exists(checks_path):
        lines += ["", "## Checks", "", "| check | scored | status | evidence |", "|---|---|---|---|"]
        for c in json.load(open(checks_path)).get("checks", []):
            lines.append(f"| {c['check']} | {c.get('scored')} | {c['status']} | {str(c.get('evidence'))[:160].replace('|', '/')} |")
    lines += ["", "## Trace", "", "| turn | t (s) | tool | input | duration (s) | output bytes | note |", "|---|---|---|---|---|---|---|"]
    for c in trace["tool_calls"]:
        note = ("subagent " if c.get("subagent") else "") + ("error " if c.get("error") else "") + \
               ("failed build" if c.get("failed_build") else "")
        lines.append(f"| {c['turn']} | {c['start']} | {c['tool']} | {str(c['input']).replace('|', '/').replace(chr(10), ' ')[:140]} | "
                     f"{c.get('duration')} | {c.get('output_bytes')} | {note.strip()} |")
    lines += ["", "## Tokens per turn", "", "| turn | t (s) | input | cache write | cache read | output | subagent | from |",
              "|---|---|---|---|---|---|---|---|"]
    for t in trace["turns"]:
        lines.append(f"| {t['turn']} | {t['t']} | {t['input_tokens']} | {t['cache_creation_tokens']} | {t['cache_read_tokens']} | "
                     f"{t['output_tokens']} | {t['subagent']} | {t.get('usage_from', 'stream')} |")
    files = sorted(os.path.relpath(os.path.join(d, f), run["dir"]) for d, _, fs in os.walk(run["dir"]) for f in fs
                   if f != "README.md")
    lines += ["", "## Files", ""] + [f"- [{f}]({f})" for f in files[:200]]
    open(os.path.join(run["dir"], "README.md"), "w").write("\n".join(lines) + "\n")


def build(batch):
    manifest = json.load(open(os.path.join(batch, "manifest.json")))
    runs, aside = load_runs(batch)
    for run in runs:
        write_run_page(run)
    arms = [a["name"] for a in manifest["config"]["arms"]]
    models = sorted({(r["model"], r["effort"]) for r in runs}, key=lambda m: (m[0], m[1] or ""))
    tasks = list(dict.fromkeys(r["task"] for r in runs))
    kinds = {r["task"]: r["kind"] for r in runs}
    groups = collections.defaultdict(list)
    for r in runs:
        groups[(r["task"], r["model"], r["effort"], r["arm"])].append(r)

    summary = {"batch_id": manifest["batch_id"], "task_set_version": manifest["task_set_version"],
               "config_hash": manifest["config_hash"], "cells": [], "headline": []}
    out = [f"# Benchmark report: {manifest['batch_id']}", "", NOTE, "",
           f"- Task set version {manifest['task_set_version']}, config `{manifest['config_hash']}`, started {manifest['started']}",
           f"- Versions: " + ", ".join(f"{k} {v}" for k, v in manifest["versions"].items()),
           f"- Models: " + ", ".join(f"{k.rstrip(':')} -> {v}" for k, v in manifest["resolved_models"].items()),
           "- Arms: " + ", ".join(f"`{a['name']}` = {arm_label(a)}" for a in manifest["config"]["arms"]),
           f"- Runs: {len(runs)} kept, {sum(r['void'] for r in runs)} void after retries, {aside['voids']} void attempts re-run, "
           f"{aside['waits']} attempts re-run after a limit, outage or sleep; cost ${sum(r['cost_usd'] or 0 for r in runs):.2f} "
           f"for kept runs, ${sum(r['cost_usd'] or 0 for r in runs) + aside['cost']:.2f} in total"]
    no_cost = sum(r["cost_usd"] is None for r in runs)
    if no_cost:
        out.append(f"- {no_cost} run(s) ended without a cost figure (timed out or interrupted); the totals leave them out")
    extra = sorted({p for r in runs for p in r["extra_plugins"]})
    if extra:
        out.append(f"- **Warning:** other plugins loaded in the runs (org-managed or user): {', '.join(extra)}")
    sources = sorted({str(r["api_key_source"]) for r in runs})
    if sources != ["ANTHROPIC_API_KEY"]:
        out.append(f"- **Warning:** credential sources seen: {', '.join(sources)}")
    peeked = [r["name"] for r in runs if r["facts"].get("task_folder_reads")]
    if peeked:
        out.append(f"- **Warning:** {len(peeked)} run(s) touched benchmark/tasks (references or scorers): {', '.join(peeked)}")
    for label, values in (("Claude Code versions", {r.get("claude_version") for r in runs}),):
        if len(values) > 1:
            out.append(f"- **Warning:** {label} differ between runs: {', '.join(sorted(map(str, values)))}")
    for model, effort in sorted({(r["model"], r["effort"]) for r in runs}, key=lambda m: (m[0], m[1] or "")):
        ids = {r.get("resolved_model") for r in runs if r["model"] == model and r["effort"] == effort}
        if len(ids) > 1:
            out.append(f"- **Warning:** {model} resolved to more than one model id: {', '.join(sorted(map(str, ids)))}")
    errors = [r["name"] for r in runs if r["status"] == "error"]
    if errors:
        out.append(f"- **Warning:** {len(errors)} run(s) ended in an infrastructure error and are left out of the numbers")
    timed = [r["name"] for r in runs if r["timed_out"]]
    if timed:
        out.append(f"- **Warning:** {len(timed)} run(s) timed out")

    for model, effort in models:
        label = model + (f" (effort {effort})" if effort else "")
        for kind in ("answer", "build"):
            kind_tasks = [t for t in tasks if kinds[t] == kind]
            if not kind_tasks:
                continue
            out += ["", f"## {label}: {kind} tasks", ""]
            for a, b in itertools.combinations(arms, 2):
                strata = []
                for t in kind_tasks:
                    ra = counted(groups[(t, model, effort, a)])
                    rb = counted(groups[(t, model, effort, b)])
                    pa, pb = sum(r["status"] == "pass" for r in ra), sum(r["status"] == "pass" for r in rb)
                    strata.append((pb, len(rb) - pb, pa, len(ra) - pa))
                na_a, na_b = (sum(r["status"] == "n/a" for t in kind_tasks for r in counted(groups[(t, model, effort, x)]))
                              for x in (a, b))
                pooled_b = sum(s[0] for s in strata), sum(s[0] + s[1] for s in strata)
                pooled_a = sum(s[2] for s in strata), sum(s[2] + s[3] for s in strata)
                test = stats.cmh(strata)
                cost_a = [r["cost_usd"] for t in kind_tasks for r in counted(groups[(t, model, effort, a)]) if r["cost_usd"] is not None]
                cost_b = [r["cost_usd"] for t in kind_tasks for r in counted(groups[(t, model, effort, b)]) if r["cost_usd"] is not None]
                wall_a = [r["wall_s"] for t in kind_tasks for r in counted(groups[(t, model, effort, a)])]
                wall_b = [r["wall_s"] for t in kind_tasks for r in counted(groups[(t, model, effort, b)])]
                cost_ci, wall_ci = stats.bootstrap_median_diff(cost_b, cost_a), stats.bootstrap_median_diff(wall_b, wall_a)
                head = {"model": model, "effort": effort, "kind": kind, "a": a, "b": b, "pass_a": pooled_a, "pass_b": pooled_b,
                        "cmh": test, "median_cost": [median(cost_a), median(cost_b)], "cost_diff_ci": cost_ci,
                        "median_wall": [median(wall_a), median(wall_b)], "wall_diff_ci": wall_ci}
                summary["headline"].append(head)
                n_runs = pooled_a[1] + pooled_b[1]
                p_text = "no test (no variance)" if not test else \
                    f"p = {test[2]:.3g} (CMH across {len(kind_tasks)} tasks, odds ratio {'inf' if test[0] is None else f'{test[0]:.3g}'}" + \
                    ("; few runs, so treat as rough)" if n_runs < 20 else ")")
                ci = lambda x, f: "-" if not x else f"[{f(x[0])}, {f(x[1])}]"
                na_text = f" (n/a, counted as not passed: {na_b} vs {na_a})" if na_a or na_b else ""
                out.append(f"- `{b}` vs `{a}`: passed {pooled_b[0]}/{pooled_b[1]} vs {pooled_a[0]}/{pooled_a[1]}{na_text}, {p_text}; "
                           f"median cost {money(median(cost_b))} vs {money(median(cost_a))} (difference 95% CI {ci(cost_ci, money)}); "
                           f"median time {secs(median(wall_b))} vs {secs(median(wall_a))} ({ci(wall_ci, secs)})")
            out += ["", "| task | arm | passed (95% CI) | cost | time | tokens | turns | failed builds | discover | library agent | bal tool writes | void | errors |",
                    "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for t in kind_tasks:
                for arm in arms:
                    cell = groups[(t, model, effort, arm)]
                    if not cell:
                        continue
                    s = cell_stats(cell)
                    summary["cells"].append({"task": t, "model": model, "effort": effort, "arm": arm, **s})
                    links = " ".join(f"[{r['rep']}](runs/{r['name']}/README.md)" for r in sorted(cell, key=lambda r: r["rep"]))
                    na = f", {s['unscored']} n/a" if s["unscored"] else ""
                    out.append(f"| {t} | {arm} | {s['passed']}/{s['n']}{na} ({s['wilson'][0]:.2f}-{s['wilson'][1]:.2f}) {links} | "
                               f"{money(s['median_cost'])} | {secs(s['median_wall'])} | {s['median_tokens'] or '-'} | "
                               f"{s['median_turns'] or '-'} | {s['failed_builds']} | {s['discover_calls']} | "
                               f"{s['library_agent_calls']} | {s['bal_tool_writes']} | {s['void']} | {s['errors']} |")
    hand = [r for r in runs if r["status"] != "pass" and not r["void"]]
    hand.sort(key=lambda r: (r["status"] != "error", r["name"]))
    out += ["", "## Read by hand", "", f"{len(hand)} run(s) did not pass (infrastructure errors first). Check each before quoting a number.", ""]
    for r in hand:
        out.append(f"- [{r['name']}](runs/{r['name']}/README.md): {r['status']}, {r['evidence'][:160]}")
    open(os.path.join(batch, "report.md"), "w").write("\n".join(out) + "\n")
    json.dump(summary, open(os.path.join(batch, "summary.json"), "w"), indent=1)
    return os.path.join(batch, "report.md")
