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
"""Tasks and suites: load them, score answers, grade build projects, calibrate."""
import glob, importlib.util, json, os, re, shutil, signal, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKS, SUITES = os.path.join(ROOT, "tasks"), os.path.join(ROOT, "suites")


def task_set_version():
    return open(os.path.join(TASKS, "VERSION")).read().strip()


def all_tasks():
    found = {}
    for path in sorted(glob.glob(os.path.join(TASKS, "*", "*", "task.json"))):
        task = json.load(open(path))
        task["dir"] = os.path.dirname(path)
        task["prompt"] = open(os.path.join(task["dir"], "prompt.md")).read()
        found[task["id"]] = task
    return found


def suite(name):
    path = os.path.join(SUITES, f"{name}.json")
    if not os.path.exists(path):
        raise SystemExit(f"unknown suite {name!r}; see benchmark/suites/")
    return json.load(open(path))["tasks"]


def select(suite_names, task_ids):
    tasks = all_tasks()
    wanted = list(task_ids or [])
    for name in suite_names or []:
        wanted += [t for t in suite(name) if t not in wanted]
    missing = [t for t in wanted if t not in tasks]
    if missing:
        raise SystemExit(f"unknown task(s): {', '.join(missing)}")
    return [tasks[t] for t in wanted]


def scorer(task):
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    spec = importlib.util.spec_from_file_location(f"score_{task['id'].replace('-', '_')}", os.path.join(task["dir"], "score.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.score


def score_answer(task, answer):
    status, evidence = scorer(task)(answer)
    return {"status": status, "evidence": str(evidence)}


def kill_group(pgid):
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def grade_build(task, project_root, env, out_path, transcript=None, timeout_s=900):
    """Run the grader. pass = every scored check passes; error = the grader itself failed (not the agent)."""
    grader = os.path.join(ROOT, "lib", "grade_ho.py")
    cmd = [sys.executable, "-I", grader, task["grader"], project_root, "--out", out_path]
    if transcript:
        cmd += ["--transcript", transcript]
    log_path = os.path.join(os.path.dirname(out_path), "grader.log")
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            start_new_session=True)
    try:
        output = proc.communicate(timeout=timeout_s)[0]
    except subprocess.TimeoutExpired:
        kill_group(proc.pid)
        output = f"grader timed out after {timeout_s}s\n{proc.communicate()[0]}"
    finally:
        kill_group(proc.pid)
        # The programs the grader started run in their own sessions; their command lines name the project's jar.
        if shutil.which("pkill"):
            subprocess.run(["pkill", "-KILL", "-f", re.escape(os.path.join(project_root, ""))], capture_output=True)
    with open(log_path, "w") as handle:
        handle.write(output if isinstance(output, str) else output.decode(errors="replace"))
    if not os.path.exists(out_path):
        return {"status": "error", "evidence": f"grader produced no checks ({output.strip().splitlines()[-1:] or ['no output']})",
                "checks": []}
    with open(out_path) as handle:
        checks = json.load(handle).get("checks", [])
    scored = [c for c in checks if c.get("scored")]
    failed = [c["check"] for c in scored if c["status"] != "pass"]
    status = "pass" if scored and not failed else "fail"
    return {"status": status, "evidence": ", ".join(failed) if failed else f"{len(scored)} checks pass", "checks": checks}


def calibrate(kinds=("answer", "build"), only=None):
    """Answer: fixtures/pass score pass and fixtures/fail score fail. Build: references pass, known-bad fail their check."""
    problems, checked = [], 0
    for task in all_tasks().values():
        if task["kind"] not in kinds or (only and task["id"] not in only):
            continue
        if task["kind"] == "answer":
            for want in ("pass", "fail"):
                files = glob.glob(os.path.join(task["dir"], "fixtures", want, "*.md"))
                if not files:
                    problems.append(f"{task['id']}: no {want} fixture")
                for path in files:
                    checked += 1
                    got = score_answer(task, open(path).read())
                    if got["status"] != want:
                        problems.append(f"{task['id']}: {os.path.basename(path)} scored {got['status']}, want {want} ({got['evidence']})")
        elif task["kind"] == "build":
            cases = [(ref, None) for ref in task.get("references", ["reference"])]
            cases += [(f"known-bad/{name}", check) for name, check in task.get("known_bad", {}).items()]
            for rel, must_fail in cases:
                checked += 1
                with tempfile.TemporaryDirectory() as tmp:
                    project = os.path.join(tmp, "project")
                    shutil.copytree(os.path.join(task["dir"], rel), project)
                    out = os.path.join(tmp, "checks.json")
                    got = grade_build(task, project, dict(os.environ), out)
                    failed = [c["check"] for c in got["checks"] if c.get("scored") and c["status"] != "pass"]
                    if must_fail is None and got["status"] != "pass":
                        problems.append(f"{task['id']}: {rel} should pass, failed {failed}")
                    if must_fail is not None and must_fail not in failed:
                        problems.append(f"{task['id']}: {rel} should fail {must_fail}, failed {failed}")
    return checked, problems
