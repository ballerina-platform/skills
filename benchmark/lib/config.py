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
"""Batch configuration: a JSON file, overridden by command-line flags, resolved and hashed for restarts."""
import hashlib, json, os, re, time

from lib import arms as arms_lib
from lib import tasks as tasks_lib

DEFAULTS = {
    "name": "batch",
    "repo": None,
    "suites": [],
    "tasks": [],
    "arms": [],
    "models": [{"id": "sonnet", "effort": None}],
    "reps": {"answer": 5, "build": 3},
    "budget_usd": 25.0,
    "run_budget_usd": {"answer": 1.0, "build": 3.0},
    "timeouts_s": {"answer": 600, "build": 1500},
    "discover_version": "0.1.0",
    "estimate_usd": {"answer": 0.06, "build": 0.18},
}


def parse_model(text):
    model_id, _, effort = text.partition(":")
    return {"id": model_id, "effort": effort or None}


def load(path, cli):
    config = json.loads(json.dumps(DEFAULTS))
    if path:
        config.update(json.load(open(path)))
    if cli.suite:
        config["suites"] = cli.suite
    if cli.task:
        config["tasks"] = cli.task
    if cli.arm:
        config["arms"] = [arms_lib.parse_cli_arm(a) for a in cli.arm]
    if cli.model:
        config["models"] = [parse_model(m) for m in cli.model]
    if cli.reps:
        config["reps"] = {"answer": cli.reps, "build": cli.reps}
    if cli.budget is not None:
        config["budget_usd"] = cli.budget
    if cli.name:
        config["name"] = cli.name
    config["models"] = [parse_model(m) if isinstance(m, str) else {"id": m["id"], "effort": m.get("effort")}
                        for m in config["models"]]
    config["arms"] = [{"name": a["name"], "ref": a["ref"], "discover": a.get("discover", True)} for a in config["arms"]]
    bad = [a["name"] for a in config["arms"] if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", a["name"])]
    if bad:
        raise SystemExit(f"arm names may use letters, digits, '.', '_' and '-' only: {', '.join(bad)}")
    if len({a["name"] for a in config["arms"]}) != len(config["arms"]) or not config["arms"]:
        raise SystemExit("give at least one arm, with unique names (--arm NAME=REF or \"arms\" in the batch file)")
    if not config["suites"] and not config["tasks"]:
        config["suites"] = ["quick"]
    config["repo"] = os.path.abspath(config["repo"] or os.path.dirname(tasks_lib.ROOT))
    return config


def resolve(config):
    """Pin arms to commits and tasks to the selected set; add the task-set version."""
    resolved = dict(config)
    resolved["arms"] = [arms_lib.resolve(config["repo"], a) for a in config["arms"]]
    selected = tasks_lib.select(config["suites"], config["tasks"])
    bare = [a["name"] for a in resolved["arms"] if a["source"] == "none"]
    if bare and any(t["kind"] == "answer" for t in selected):
        raise SystemExit(f"arm {bare[0]} runs without the skill, but answer task prompts ask for it: "
                         "use it with build tasks only (--suite build)")
    resolved["task_ids"] = [t["id"] for t in selected]
    resolved["task_set_version"] = tasks_lib.task_set_version()
    return resolved


def for_resume(config, budget=None):
    """A batch's recorded config, with git arms pinned to their commits, folder arms to their absolute paths and the
    tasks to the ones it started with (a suite may have gained tasks since)."""
    arms = [dict(a, ref={"git": a.get("sha"), "path": a.get("path")}.get(a["source"], a["ref"])) for a in config["arms"]]
    tasks = {"suites": [], "tasks": list(config["task_ids"])} if config.get("task_ids") else {}
    return dict(config, arms=arms, **tasks, **({"budget_usd": budget} if budget else {}))


def config_hash(resolved):
    """What must stay the same across a restart. Reps and budget may change."""
    keep = {k: resolved[k] for k in ("task_ids", "models", "discover_version", "task_set_version", "timeouts_s")}
    keep["arms"] = [{k: a[k] for k in ("name", "sha", "discover")} for a in resolved["arms"]]
    return hashlib.sha256(json.dumps(keep, sort_keys=True).encode()).hexdigest()[:16]


def batch_id(config):
    return f"{config['name']}-{time.strftime('%Y%m%d-%H%M%S')}"
