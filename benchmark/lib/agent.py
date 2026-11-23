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
"""Run one task with Claude Code: isolated config dir, filtered environment, timestamped stream events."""
import json, os, shutil, signal, subprocess, time

ANSWER_TOOLS = "Read,Glob,Grep,Skill"
ENV_ALLOW = ("PATH", "HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "TMPDIR", "TERM", "SHELL", "JAVA_HOME",
             "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY",
             "http_proxy", "https_proxy", "no_proxy")


class StopBatch(Exception):
    """A condition that makes every later run meaningless (usage limit, auth failure)."""


def run_env(extra, path_prefix=None):
    env = {k: v for k, v in os.environ.items() if k in ENV_ALLOW}
    env.update(extra)
    if path_prefix:
        env["PATH"] = path_prefix + os.pathsep + env.get("PATH", "")
    return env


def run_claude(prompt, arm_dir, model, effort, kind, workdir, config_dir, env, out_dir, timeout_s, max_budget):
    """Returns (result_event or None, events) and writes events.jsonl and transcripts/ under out_dir."""
    cmd = ["claude", "-p", prompt, "--plugin-dir", arm_dir, "--model", model, "--setting-sources", "project",
           "--output-format", "stream-json", "--verbose"]
    if effort:
        cmd += ["--effort", effort]
    if max_budget:
        cmd += ["--max-budget-usd", str(max_budget)]
    cmd += ["--tools", ANSWER_TOOLS, "--add-dir", arm_dir] if kind == "answer" else ["--permission-mode", "bypassPermissions"]
    env = dict(env, CLAUDE_CONFIG_DIR=config_dir)
    events, result = [], None
    start = time.monotonic()
    with open(os.path.join(out_dir, "events.jsonl"), "w") as log, \
            open(os.path.join(out_dir, "stderr.txt"), "w") as err:
        proc = subprocess.Popen(cmd, cwd=workdir, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=err, text=True, start_new_session=True)
        deadline = start + timeout_s
        try:
            for line in proc.stdout:
                now = round(time.monotonic() - start, 3)
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                events.append({"t": now, "e": event})
                log.write(json.dumps({"t": now, "e": event}) + "\n")
                if event.get("type") == "result":
                    result = event
                if time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(cmd, timeout_s)
            proc.wait(timeout=max(1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            events.append({"t": round(time.monotonic() - start, 3), "e": {"type": "bench_timeout"}})
    projects = os.path.join(config_dir, "projects")
    if os.path.isdir(projects):
        shutil.copytree(projects, os.path.join(out_dir, "transcripts"), dirs_exist_ok=True)
    return result, events


def init_event(events):
    return next((x["e"] for x in events if x["e"].get("type") == "system" and x["e"].get("subtype") == "init"), {})


def check_stop(result):
    """Raise StopBatch on errors that would void every later run."""
    if not result or not result.get("is_error"):
        return
    status = result.get("api_error_status")
    text = str(result.get("result") or "")
    if status == 429 or "limit" in text.lower() and "usage" in text.lower():
        raise StopBatch(f"usage limit (429): {text[:200]}")
    if status in (401, 403) or "api key" in text.lower() or "authentication" in text.lower():
        raise StopBatch(f"authentication failed: {text[:200]}")


def skill_loaded_from(events, arm_dir):
    """True when the ballerina skill was loaded from this arm's folder."""
    want = os.path.realpath(os.path.join(arm_dir, "skills", "ballerina"))
    for item in events:
        text = json.dumps(item["e"])
        marker = "Base directory for this skill: "
        index = text.find(marker)
        while index != -1:
            path = text[index + len(marker):].split("\\n")[0].split('"')[0].strip()
            if os.path.realpath(path) == want:
                return True
            index = text.find(marker, index + 1)
    return False


def preflight(model, effort, config_dir, env, workdir):
    """One cheap call: the model and effort work, and the run bills an API key. Returns (resolved model, source)."""
    cmd = ["claude", "-p", "Reply with the single word ok.", "--model", model, "--setting-sources", "project",
           "--output-format", "stream-json", "--verbose", "--tools", "", "--max-budget-usd", "0.2"]
    if effort:
        cmd += ["--effort", effort]
    proc = subprocess.run(cmd, cwd=workdir, env=dict(env, CLAUDE_CONFIG_DIR=config_dir), capture_output=True,
                          text=True, timeout=300, stdin=subprocess.DEVNULL)
    init, result = {}, {}
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            init = event
        if event.get("type") == "result":
            result = event
    if not result or result.get("is_error"):
        raise StopBatch(f"model {model} (effort {effort}) failed: {str(result.get('result') or proc.stderr)[:300]}")
    resolved = next(iter((result.get("modelUsage") or {}).keys()), init.get("model"))
    return resolved, init.get("apiKeySource")
