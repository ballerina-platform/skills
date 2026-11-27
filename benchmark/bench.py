#!/usr/bin/env python3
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
"""Benchmark the ballerina skill: run task suites against skill versions and models, then report.

  python3 benchmark/bench.py run --arm main=main --arm new=my-branch --suite quick
  python3 benchmark/bench.py run --config benchmark/examples/batch.json --dry-run
  python3 benchmark/bench.py pause benchmark/results/<batch-id>
python3 benchmark/bench.py resume benchmark/results/<batch-id>
python3 benchmark/bench.py report benchmark/results/<batch-id>
  python3 benchmark/bench.py calibrate
  python3 benchmark/bench.py list
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lib import config as config_lib, report, runner, tasks as tasks_lib  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def main():
    parser = argparse.ArgumentParser(prog="bench.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a batch")
    run.add_argument("--config", help="batch JSON file (flags below override it)")
    run.add_argument("--arm", action="append", help="NAME=REF or NAME=REF+no-discover; REF is a git ref or a folder")
    run.add_argument("--model", action="append", help="model id, optionally MODEL:EFFORT; repeat for several")
    run.add_argument("--suite", action="append", help="suite name from benchmark/suites/")
    run.add_argument("--task", action="append", help="task id; repeat for several")
    run.add_argument("--reps", type=int, help="repetitions for every task kind")
    run.add_argument("--budget", type=float, help="stop once the batch has spent this many USD")
    run.add_argument("--name", help="batch name (prefix of the batch id)")
    run.add_argument("--batch-id", help="restart this batch; finished runs are kept")
    run.add_argument("--results", default=RESULTS, help="results folder (default benchmark/results)")
    run.add_argument("--dry-run", action="store_true", help="print the run matrix and a cost estimate, run nothing")
    run.add_argument("--unsafe-host", action="store_true", help="allow build tasks outside a container")
    pause = sub.add_parser("pause", help="stop a running batch after its current run")
    pause.add_argument("batch")
    resume = sub.add_parser("resume", help="continue a paused or stopped batch with its recorded configuration")
    resume.add_argument("batch")
    resume.add_argument("--unsafe-host", action="store_true", help="allow build tasks outside a container")
    rep = sub.add_parser("report", help="write report.md, summary.json and run pages for a batch")
    rep.add_argument("batch")
    cal = sub.add_parser("calibrate", help="check scorers on fixtures and graders on references (no model calls)")
    cal.add_argument("--kind", action="append", choices=["answer", "build"])
    cal.add_argument("--task", action="append")
    sub.add_parser("list", help="list tasks and suites")
    args = parser.parse_args()

    if args.command == "run":
        config = config_lib.load(args.config, args)
        batch = runner.run_batch(config, args.results, args.batch_id, args.dry_run, args.unsafe_host)
        if batch:
            print(report.build(batch))
    elif args.command in ("pause", "resume"):
        batch = os.path.abspath(args.batch)
        manifest_path = os.path.join(batch, "manifest.json")
        if not os.path.exists(manifest_path):
            sys.exit(f"{batch} is not a batch folder (no manifest.json)")
        pause_file = os.path.join(batch, runner.PAUSE)
        if args.command == "pause":
            open(pause_file, "w").close()
            print(f"the batch stops after its current run; continue with: bench.py resume {batch}")
            return
        if os.path.exists(pause_file):
            os.remove(pause_file)
        config = json.load(open(manifest_path))["config"]
        # Pin git arms to the commits the batch started with, so a moved branch doesn't block the resume.
        config["arms"] = [dict(a, ref=a["sha"]) if a["source"] == "git" else a for a in config["arms"]]
        if runner.run_batch(config, os.path.dirname(batch), os.path.basename(batch), unsafe_host=args.unsafe_host):
            print(report.build(batch))
    elif args.command == "report":
        print(report.build(args.batch))
    elif args.command == "calibrate":
        checked, problems = tasks_lib.calibrate(tuple(args.kind or ("answer", "build")), args.task)
        for problem in problems:
            print("FAIL", problem)
        print(f"{checked} calibration case(s), {len(problems)} problem(s)")
        sys.exit(1 if problems else 0)
    elif args.command == "list":
        for task in tasks_lib.all_tasks().values():
            print(f"{task['kind']:7s} {task['id']:28s} {task['title']}")
        for name in sorted(os.listdir(tasks_lib.SUITES)):
            print(f"suite   {name[:-5]:28s} {', '.join(tasks_lib.suite(name[:-5]))}")


if __name__ == "__main__":
    main()
