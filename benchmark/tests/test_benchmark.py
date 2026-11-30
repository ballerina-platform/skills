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
"""Unit tests that need no model and no Ballerina: scorers, statistics, scrubbing, config, traces, arms, runner."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lib import arms, config, report, runner, scrub, stats, tasks, trace  # noqa: E402


def read(path, errors=None):
    with open(path, errors=errors) as handle:
        return handle.read()


class Scorers(unittest.TestCase):
    def test_answer_fixtures_calibrate(self):
        checked, problems = tasks.calibrate(("answer",))
        self.assertGreater(checked, 30)
        self.assertEqual(problems, [])

    def test_every_task_has_metadata(self):
        for task in tasks.all_tasks().values():
            self.assertIn(task["kind"], ("answer", "build"))
            self.assertTrue(task["prompt"].strip())
            self.assertTrue(task.get("ballerina"))

    def test_suites_name_real_tasks(self):
        names = set(tasks.all_tasks())
        for suite in os.listdir(tasks.SUITES):
            self.assertLessEqual(set(tasks.suite(suite[:-5])), names, suite)


class Stats(unittest.TestCase):
    def test_wilson_bounds(self):
        lo, hi = stats.wilson(5, 5)
        self.assertAlmostEqual(lo, 0.566, places=2)
        self.assertEqual(hi, 1.0)
        self.assertEqual(stats.wilson(0, 0), (0.0, 0.0))

    def test_cmh_detects_a_consistent_difference_and_not_noise(self):
        strong = stats.cmh([(5, 0, 0, 5)] * 4)
        self.assertLess(strong[2], 0.001)
        same = stats.cmh([(3, 2, 3, 2)] * 4)
        self.assertGreater(same[2], 0.5)
        self.assertIsNone(stats.cmh([(5, 0, 5, 0)]))

    def test_bootstrap_interval_covers_the_difference(self):
        lo, hi = stats.bootstrap_median_diff([1, 1.1, 0.9, 1.2, 1.0], [2, 2.1, 1.9, 2.2, 2.0])
        self.assertTrue(lo <= -0.8 and hi >= -1.2 and hi < 0)


class Scrub(unittest.TestCase):
    def test_key_never_survives_in_stored_files(self):
        key = "sk-ant-test-" + "x" * 40
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "transcripts", "a"))
            for rel in ("events.jsonl", "transcripts/a/s.jsonl", "work/env.txt"):
                path = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").write(f'{{"out": "ANTHROPIC_API_KEY={key}"}}\n')
            self.assertEqual(scrub.scrub_tree(tmp, scrub.secrets({"ANTHROPIC_API_KEY": key})), 3)
            for folder, _, files in os.walk(tmp):
                for name in files:
                    self.assertNotIn(key, read(os.path.join(folder, name)))


class ScrubProxies(unittest.TestCase):
    def test_proxy_and_base_url_credentials_are_secrets(self):
        env = {"HTTPS_PROXY": "http://alice:s3cr3t-pass@proxy:3128", "ANTHROPIC_BASE_URL": "https://gw.example/v1",
               "ANTHROPIC_API_KEY": "sk-ant-" + "y" * 30}
        found = scrub.secrets(env)
        self.assertIn("s3cr3t-pass", found)
        self.assertIn("http://alice:s3cr3t-pass@proxy:3128", found)
        self.assertNotIn("https://gw.example/v1", found)


class FakeAgent(unittest.TestCase):
    """runner.execute and agent.run_claude against tests/fake_claude.py: no model calls."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        bin_dir = os.path.join(self.tmp, "bin"); os.makedirs(bin_dir)
        os.symlink(os.path.join(ROOT, "tests", "fake_claude.py"), os.path.join(bin_dir, "claude"))
        self.saved = dict(os.environ)
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ["PATH"]
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-fake-" + "z" * 30
        self.arm = os.path.join(self.tmp, "arm", "skills", "ballerina"); os.makedirs(self.arm)
        self.template = os.path.join(self.tmp, "home"); os.makedirs(self.template)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self.saved)
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def execute(self, mode, timeout=60):
        task = dict(tasks.all_tasks()["http-version-plain-http"], prompt=f"MODE:{mode}")
        entry = {"task": task, "model": {"id": "fake", "effort": None},
                 "arm": {"name": "a", "sha": "1", "discover": True}, "rep": 1}
        resolved = {"timeouts_s": {"answer": timeout, "build": timeout}, "run_budget_usd": {"answer": 1}}
        run_dir = os.path.join(self.tmp, "runs", mode)
        return run_dir, runner.execute(entry, run_dir, 1, os.path.join(self.tmp, "arm"), self.template, resolved,
                                       "fake-model", scrub.secrets(), "fake 1.0")

    def test_pass_run_is_scored_traced_and_scrubbed(self):
        run_dir, meta = self.execute("pass")
        self.assertEqual((meta["status"], meta["void"]), ("pass", False))
        key = os.environ["ANTHROPIC_API_KEY"]
        for folder, _, files in os.walk(run_dir):
            for name in files:
                self.assertNotIn(key, read(os.path.join(folder, name)))

    def test_a_service_the_agent_left_running_is_stopped(self):
        import re, time
        run_dir, _ = self.execute("background")
        pid = int(re.search(r"pid (\d+)", read(os.path.join(run_dir, "answer.md"))).group(1))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and subprocess.run(["ps", "-p", str(pid), "-o", "stat="],
                                                             capture_output=True, text=True).stdout.strip() not in ("", "Z"):
            time.sleep(0.2)
        self.assertIn(subprocess.run(["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True).stdout.strip(),
                      ("", "Z"))

    def test_void_when_the_skill_never_loads(self):
        _, meta = self.execute("void")
        self.assertTrue(meta["void"])

    def test_silent_agent_times_out(self):
        import time
        start = time.monotonic()
        _, meta = self.execute("silent", timeout=2)
        self.assertLess(time.monotonic() - start, 15)
        self.assertTrue(meta["timed_out"])

    def test_limits_and_outages_are_waited_out(self):
        for mode in ("ratelimit", "overloaded", "offline"):
            _, meta = self.execute(mode)
            self.assertEqual(meta["status"], "wait", mode)

    def test_subscription_stops_the_batch(self):
        with self.assertRaises(runner.agent.StopBatch):
            self.execute("subscription")


class WaitAndPause(unittest.TestCase):
    """runner.run_entry with a stubbed run, network check and wait: no model calls, no sleeping."""

    def setUp(self):
        self.batch = tempfile.mkdtemp()
        self.run_dir = os.path.join(self.batch, "runs", "t__a__m__r1")
        self.holds = []
        self.saved = (runner.online, runner.hold, runner.MAX_WAIT_S)
        runner.online = lambda: True
        runner.hold = lambda batch, why, seconds: self.holds.append((why, seconds))

    def tearDown(self):
        runner.online, runner.hold, runner.MAX_WAIT_S = self.saved
        shutil.rmtree(self.batch, ignore_errors=True)

    def runs(self, *statuses):
        queue = list(statuses)

        def run_once(attempt):
            os.makedirs(self.run_dir, exist_ok=True)
            status = queue.pop(0)
            return {"status": status, "void": False, "evidence": status, "cost_usd": 0.01, "attempt": attempt}
        return run_once

    def test_a_limit_is_waited_out_without_using_an_attempt(self):
        meta, cost = runner.run_entry(self.batch, self.run_dir, self.runs("wait", "wait", "pass"), 100)
        self.assertEqual((meta["status"], meta["attempt"]), ("pass", 1))
        self.assertEqual([seconds for _, seconds in self.holds], [60, 120])
        self.assertTrue(os.path.isdir(self.run_dir + ".void-wait2"))
        self.assertAlmostEqual(cost, 0.03)

    def test_after_a_wait_no_run_starts_until_the_network_is_back(self):
        states = [False, True]
        runner.online = lambda: states.pop(0)
        meta, _ = runner.run_entry(self.batch, self.run_dir, self.runs("wait", "pass"), 100)
        self.assertEqual(meta["status"], "pass")
        self.assertEqual(len(self.holds), 2)
        self.assertIn("can't be reached", self.holds[1][0])

    def test_errors_are_still_re_run_twice_at_most(self):
        meta, _ = runner.run_entry(self.batch, self.run_dir, self.runs("error", "error", "error"), 100)
        self.assertEqual((meta["status"], meta["attempt"]), ("error", 3))

    def test_a_limit_that_never_lifts_stops_the_batch(self):
        runner.MAX_WAIT_S = 100
        with self.assertRaises(runner.agent.StopBatch):
            runner.run_entry(self.batch, self.run_dir, self.runs(*["wait"] * 5), 100)

    def test_a_pause_request_stops_before_the_next_run_and_ends_a_wait(self):
        open(os.path.join(self.batch, runner.PAUSE), "w").close()
        with self.assertRaises(runner.Paused):
            runner.run_entry(self.batch, self.run_dir, self.runs(), 100)
        with self.assertRaises(runner.Paused):
            self.saved[1](self.batch, "a limit", 600)

    def test_a_run_without_a_cost_figure_is_charged_its_cap(self):
        def run_once(attempt):
            os.makedirs(self.run_dir, exist_ok=True)
            return {"status": "wait", "void": False, "evidence": "timed out", "cost_usd": None, "budget_charge": 3}
        with self.assertRaises(runner.agent.StopBatch):
            runner.run_entry(self.batch, self.run_dir, run_once, 2)
        self.assertEqual(len(self.holds), 1)

    def test_waits_stop_at_the_budget(self):
        with self.assertRaises(runner.agent.StopBatch):
            runner.run_entry(self.batch, self.run_dir, self.runs(*["wait"] * 5), 0.015)
        self.assertEqual(len(self.holds), 2)

    def test_a_second_process_cannot_run_the_same_batch(self):
        held = runner.lock(self.batch)
        with self.assertRaises(SystemExit):
            runner.lock(self.batch)
        held.close()
        runner.lock(self.batch).close()

    def test_set_aside_attempts_are_numbered_past_earlier_ones_and_waits_are_not_finished(self):
        for kind in ("void-wait", "void", "void"):
            os.makedirs(self.run_dir)
            runner.set_aside(self.run_dir, kind)
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.run_dir))),
                         ["t__a__m__r1.void-wait1", "t__a__m__r1.void1", "t__a__m__r1.void2"])
        os.makedirs(self.run_dir)
        json.dump({"status": "wait"}, open(os.path.join(self.run_dir, "meta.json"), "w"))
        self.assertFalse(runner.finished(self.run_dir))


class Classify(unittest.TestCase):
    def outcome(self, status, text):
        try:
            return runner.agent.classify({"is_error": True, "api_error_status": status, "result": text},
                                         {"apiKeySource": "ANTHROPIC_API_KEY"}, False)[0]
        except runner.agent.StopBatch:
            return "stop"

    def test_permanent_errors_are_not_waited_out(self):
        self.assertEqual(self.outcome(401, "quota exceeded for this key"), "stop")
        self.assertEqual(self.outcome(400, "connection pool exhausted, prompt is too long"), "infra")
        self.assertEqual(self.outcome(None, "the http:Client connection failed"), "infra")

    def test_limits_and_outages_are_waited_out(self):
        self.assertEqual(self.outcome(429, "rate limited"), "wait")
        self.assertEqual(self.outcome(None, "API error: can't reach the API server - check your internet"), "wait")


class Config(unittest.TestCase):
    def cli(self, **kw):
        base = dict(suite=None, task=None, arm=None, model=None, reps=None, budget=None, name=None)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_arm_names_must_be_safe_folder_names(self):
        for name in ("feat/x", "../up", ".hidden"):
            with self.assertRaises(SystemExit):
                config.load(None, self.cli(arm=[f"{name}=main"]))

    def test_cli_overrides_and_parsing(self):
        cfg = config.load(None, self.cli(arm=["a=main", "b=dev+no-discover"], model=["sonnet", "opus:high"], reps=2))
        self.assertEqual([a["discover"] for a in cfg["arms"]], [True, False])
        self.assertEqual(cfg["models"][1], {"id": "opus", "effort": "high"})
        self.assertEqual(cfg["reps"], {"answer": 2, "build": 2})
        self.assertEqual(cfg["suites"], ["quick"])

    def test_resume_pins_git_arms_to_commits_and_folder_arms_to_paths(self):
        recorded = {"arms": [{"name": "a", "ref": "main", "source": "git", "sha": "abc"},
                             {"name": "b", "ref": "./p", "source": "path", "path": "/abs/p", "sha": "def"}], "budget_usd": 5}
        cfg = config.for_resume(recorded, 9)
        self.assertEqual([a["ref"] for a in cfg["arms"]], ["abc", "/abs/p"])
        self.assertEqual((cfg["budget_usd"], config.for_resume(recorded)["budget_usd"]), (9, 5))

    def test_hash_ignores_reps_and_budget_but_not_arms(self):
        base = {"task_ids": ["x"], "models": [{"id": "sonnet", "effort": None}], "discover_version": "0.1.0",
                "task_set_version": "1", "timeouts_s": {}, "arms": [{"name": "a", "sha": "1", "discover": True}],
                "reps": {"answer": 5}, "budget_usd": 1}
        other = dict(base, reps={"answer": 9}, budget_usd=99)
        self.assertEqual(config.config_hash(base), config.config_hash(other))
        moved = dict(base, arms=[{"name": "a", "sha": "2", "discover": True}])
        self.assertNotEqual(config.config_hash(base), config.config_hash(moved))


class Trace(unittest.TestCase):
    def test_tool_calls_get_durations_and_turn_tokens(self):
        events = [
            {"t": 0.1, "e": {"type": "system", "subtype": "init", "apiKeySource": "ANTHROPIC_API_KEY"}},
            {"t": 1.0, "e": {"type": "assistant", "message": {"usage": {"input_tokens": 5, "output_tokens": 7},
                             "content": [{"type": "tool_use", "id": "u1", "name": "Bash",
                                          "input": {"command": "bal discover package ballerinax/kafka"}}]}}},
            {"t": 2.5, "e": {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "u1",
                             "content": "error: compilation contains errors"}]}}},
        ]
        built = trace.build(events)
        self.assertEqual(built["tool_calls"][0]["duration"], 1.5)
        self.assertTrue(built["tool_calls"][0]["failed_build"])
        self.assertEqual(built["turns"][0]["output_tokens"], 7)
        facts = trace.facts(built)
        self.assertEqual((facts["discover_calls"], facts["failed_builds"]), (1, 1))


class Arms(unittest.TestCase):
    def test_export_holds_only_plugin_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            for rel in ("skills/ballerina/SKILL.md", "hooks/hooks.json", "benchmark/tasks/secret.md", "README.md"):
                path = os.path.join(repo, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                open(path, "w").write("x")
            subprocess.run(["git", "init", "-q", repo], check=True)
            subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
            subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"], check=True)
            arm = arms.resolve(repo, {"name": "a", "ref": "HEAD", "discover": True})
            out = arms.export(repo, arm, os.path.join(tmp, "arm"))
            self.assertTrue(os.path.exists(os.path.join(out, "skills", "ballerina", "SKILL.md")))
            self.assertFalse(os.path.exists(os.path.join(out, "benchmark")))
            self.assertFalse(os.path.exists(os.path.join(out, "README.md")))


class Runner(unittest.TestCase):
    def test_matrix_alternates_arms_and_respects_reps(self):
        resolved = {"reps": {"answer": 2, "build": 1}, "models": [{"id": "m", "effort": None}],
                    "arms": [{"name": "a"}, {"name": "b"}]}
        task_list = [{"id": "x", "kind": "answer"}, {"id": "y", "kind": "build"}]
        names = [runner.run_name(e) for e in runner.matrix(resolved, task_list)]
        self.assertEqual(names, ["x__a__m__r1", "x__b__m__r1", "y__b__m__r1", "y__a__m__r1", "x__b__m__r2", "x__a__m__r2"])

    def test_report_on_a_fake_batch(self):
        with tempfile.TemporaryDirectory() as batch:
            json.dump({"batch_id": "t", "config_hash": "h", "task_set_version": "1", "started": "now",
                       "versions": {}, "resolved_models": {}, "config": {"arms": [{"name": "a", "ref": "r", "discover": True},
                                                                                  {"name": "b", "ref": "s", "discover": True}]}},
                      open(os.path.join(batch, "manifest.json"), "w"))
            for arm, status in (("a", "n/a"), ("b", "pass")):
                d = os.path.join(batch, "runs", f"x__{arm}__m__r1")
                os.makedirs(d)
                json.dump({"task": "x", "kind": "answer", "arm": arm, "model": "m", "effort": None, "rep": 1, "void": False,
                           "status": status, "evidence": "e", "cost_usd": 0.1, "wall_s": 10, "turns": 3,
                           "tokens": {"input_tokens": 1}, "facts": {"failed_builds": 0, "discover_calls": 0,
                           "library_agent_calls": 0, "bal_tool_writes": 0}, "plugins": ["ballerina"], "extra_plugins": [],
                           "api_key_source": "ANTHROPIC_API_KEY", "timed_out": False}, open(os.path.join(d, "meta.json"), "w"))
            wait = os.path.join(batch, "runs", "x__a__m__r1.void-wait1")
            os.makedirs(wait)
            json.dump({"status": "wait", "cost_usd": 0.05}, open(os.path.join(wait, "meta.json"), "w"))
            text = open(report.build(batch)).read()
            self.assertIn("Read by hand", text)
            self.assertIn("0 void attempts re-run, 1 attempts re-run after a limit, outage or sleep; cost $0.20 for kept "
                          "runs, $0.25 in total", text)
            self.assertIn("| x | a | 0/1, 1 n/a", text)
            self.assertIn("(n/a, counted as not passed: 0 vs 1)", text)
            self.assertTrue(os.path.exists(os.path.join(batch, "runs", "x__a__m__r1", "README.md")))
            json.loads(read(os.path.join(batch, "summary.json")), parse_constant=lambda c: self.fail(f"{c} in summary.json"))

    def test_odds_ratio_is_none_when_one_arm_never_fails(self):
        self.assertIsNone(stats.cmh([(5, 0, 3, 2)] * 3)[0])


class Publishable(unittest.TestCase):
    def test_no_host_paths(self):
        bad = []
        for folder, _, files in os.walk(ROOT):
            if "results" in folder.split(os.sep) or "__pycache__" in folder:
                continue
            for name in files:
                path = os.path.join(folder, name)
                if name.endswith(".pyc") or name == "test_benchmark.py":
                    continue
                text = read(path, errors="ignore")
                for word in ("/Users/", "/home/"):
                    if word in text:
                        bad.append(f"{os.path.relpath(path, ROOT)}: {word}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
