# Ballerina skill benchmark

Measures how well coding agents write Ballerina with the `ballerina` skill, so a change to the skill can be compared
with the version before it. It runs a fixed set of tasks against two or more skill versions ("arms"), one or more
models, and several repetitions, then writes a report with pass rates, cost, time, tokens and a full trace of every
run.

It drives [Claude Code](https://docs.anthropic.com/en/docs/claude-code) and bills **your own Anthropic API key**.

## What it measures

| Kind | What the agent does | How it is judged |
|---|---|---|
| **answer** (26 tasks) | Reads the skill and answers with the files it would write. It can't run commands. | A scorer in the task folder checks the code (for example: does the client set `httpVersion = http:HTTP_1_1`?). |
| **build** (6 tasks) | Writes, builds and runs a program or service in an empty folder, with a full shell. | A grader builds it and runs it against local test servers, then checks what the servers received and what the program printed or answered. |

The answer tasks are a **regression suite**: each one targets a mistake agents made with an earlier skill version
(for example, binding PostgreSQL `json` values that break on quotes). Their pass rates show whether those mistakes
come back, not how good the skill is overall. The build tasks are end-to-end integration programs. Two of them are
integration services that use several connectors against local mocks: `alert-router` (PagerDuty, Twilio, SMTP email
and an audit API with retries) and `checkout` (HubSpot contacts and PayPal orders with OAuth2, with data mapped between
them). The mocks keep the real APIs' paths, auth, request and response shapes and validation errors, and simplify their
business rules (PayPal captures an order without buyer approval).

`python3 benchmark/bench.py list` prints every task and suite. Suites: `quick` (8 tasks), `gaps` (all answer tasks),
`build`, `integration` (the two integration services), `all`.

## Requirements

- Python 3.9 or later (standard library only).
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code/setup) (`claude` on `PATH`).
- Ballerina 2201.14.0 (`bal` on `PATH`). Tasks say which version they expect; another version gives a warning.
- Network access to Ballerina Central and the Anthropic API.
- `ANTHROPIC_API_KEY` set. The benchmark refuses to run on a subscription login: each run checks that Claude Code
  billed the key.
- For build tasks: Docker (recommended, see [Safety](#safety)).

## Quickstart

```bash
export ANTHROPIC_API_KEY=...          # your key; never written to results
python3 benchmark/bench.py run --arm main=main --arm new=my-branch --suite quick --dry-run   # matrix and cost estimate
python3 benchmark/bench.py run --arm main=main --arm new=my-branch --suite quick --unsafe-host
```

The report is written to `benchmark/results/<batch-id>/report.md`. Run `bench.py report <batch-dir>` to rebuild it.

## Arms, models and batches

- **Arm:** `--arm NAME=REF`, where `REF` is a git ref of this repository, or a folder written as a path (`./x`,
  `/x`, `~/x`). Add `+no-discover` to run that arm with a Ballerina home that doesn't have the `bal discover` tool,
  so `bal discover` answers "unknown command" (the skill's fallback path). Each arm is exported as **plugin files
  only** (`skills`, `hooks`, the manifests, and `agents`/`mcp` for old versions) and copied into the run's temp folder,
  so nothing in the plugin path points at this folder's tasks, references or scorers.
- **No skill:** `--arm bare=none` runs Claude Code without the skill (no plugin at all): the baseline that shows
  whether the skill helps. Use it with build tasks only, since the answer task prompts ask for the skill. The run's
  Ballerina home still has `bal discover` unless you add `+no-discover`. A no-skill run that loads a Ballerina skill
  anyway (an organisation-managed plugin) counts as void.
- **Model:** `--model sonnet`, `--model opus:high` (`MODEL:EFFORT`), or any id Claude Code accepts. Repeat the flag
  to compare models; arms are compared within each model.
- **Batch file:** everything can go in a JSON file (see [`examples/batch.json`](examples/batch.json)); flags override
  it:

  ```json
  {
    "name": "compare-discover",
    "suites": ["all"],
    "arms": [{"name": "main", "ref": "main"}, {"name": "new", "ref": "my-branch"},
             {"name": "new-no-discover", "ref": "my-branch", "discover": false}],
    "models": [{"id": "sonnet"}, {"id": "opus", "effort": "high"}],
    "reps": {"answer": 5, "build": 3},
    "budget_usd": 40,
    "run_budget_usd": {"answer": 1, "build": 3}
  }
  ```

  Other keys: `tasks` (task ids), `timeouts_s`, `discover_version` (the `bal discover` tool version pulled into each
  run's Ballerina home), `estimate_usd` (per-run cost used by `--dry-run`).

## How a run works

1. Before the batch: each model and effort is checked with one cheap call, which also confirms that the API key pays.
   The resolved model id is recorded.
2. Each run gets a fresh temp folder outside your home directory, used as the run's `HOME`: its own Claude Code
   config folder (no user settings, memory or `CLAUDE.md` reach it; plugins your organisation manages for every Claude
   Code session still load, and the report names them), and a cold `~/.ballerina` holding only
   the `bal discover` tool (or nothing, for `+no-discover`). The environment holds only the variables it needs; other
   secrets on your machine are not passed.
3. Claude Code runs with the arm as its only plugin: `--tools Read,Glob,Grep,Skill` for answer tasks,
   `--permission-mode bypassPermissions` for build tasks, and `--max-budget-usd` per run.
4. The answer is scored, or the project is graded. A run where the skill never loaded from the arm counts as void,
   and a run that ended in an API or grader failure counts as an infrastructure error; both are re-run, at most twice,
   and neither counts toward pass rates. A run that hits its time limit is stopped. When a run ends, processes still
   naming its temp folder are killed, and the grader's programs are killed with their process group.
5. Everything is kept in `runs/<task>__<arm>__<model>__r<N>/`. The API key, `ANTHROPIC_AUTH_TOKEN`, and credentials
   inside proxy or `ANTHROPIC_BASE_URL` values are removed from every stored file, also when a run fails.

Every arm runs each task and repetition, and which arm goes first rotates, so slow periods, model drift or a budget
stop hit every arm alike.

A batch waits instead of failing when the API answers with a rate, usage or credit limit or is overloaded, when the
Anthropic API or Ballerina Central can't be reached, and when the machine slept during a run (a run's wall time and
its monotonic time differ). It sets that attempt aside, waits 1 minute, then twice as long each time up to 15 minutes,
and runs it again; these attempts don't count toward the two re-runs. A batch stops on an authentication error, when
a run bills anything other than the API key, at the budget (also between re-runs of one run), and after 12 hours of
waiting for one run. The report counts set-aside attempts and gives the cost with and without them.

## Pausing and resuming

```bash
python3 benchmark/bench.py pause benchmark/results/<batch-id>    # stops after the current run, or during a wait
python3 benchmark/bench.py resume benchmark/results/<batch-id>   # --budget USD to raise the budget; --unsafe-host for
                                                                 # build tasks outside a container
```

`resume` continues a paused or stopped batch with the configuration and arm commits it started with, even if the
branches have moved since; finished runs are kept. Only one process can run a batch: a resume started while the paused
process is still finishing its run is refused, so wait for it to end. Ctrl-C stops at once, and the interrupted run is
run again on resume. A resume with a different Claude Code, Ballerina or resolved model version is refused: start a new batch.

## Results

```
results/<batch-id>/
  manifest.json      configuration, arm commits, resolved models, versions, task-set version
  report.md          the report
  summary.json       the same numbers as data
  arms/<name>/       the exported plugin files of each arm
  runs/<run>/
    README.md        the run page: metadata, verdict, checks, tool-call trace, tokens per turn, files
    meta.json        task, arm, model, status, evidence, cost, time, tokens, credential source, plugins
    events.jsonl     every stream event with the time it arrived
    trace.json       turns with tokens (from the transcripts) and tool calls with timing (from the stream)
    transcripts/     the full Claude Code transcripts, including subagents
    answer.md / score.json        (answer tasks)
    work/ / checks.json / grader.log   (build tasks: the project without target/, the checks, the grader output)
```

The report has, per model and task kind:

- for each pair of arms: pooled pass rates with a Cochran-Mantel-Haenszel test across tasks, and the median cost and
  time with a bootstrap 95% interval of the difference;
- per task and arm: passes with a Wilson 95% interval, median cost, time, tokens and turns, failed builds,
  `bal discover` and `library` agent calls, `bal tool` writes and voids, with a link to each run page;
- a **Read by hand** list of every run that did not pass. Scores are automatic: read those runs before quoting a
  number.

Three to five repetitions separate only large differences. The per-task intervals are descriptions, not tests, and
the CMH p-value is an approximation that is rough with few runs.

Transcripts contain the prompts, the files the agent read and wrote, and paths on your machine. Don't commit
`results/` (it is git-ignored).

## Safety

Build tasks let an AI agent run any shell command as your user, and the grader then builds and runs the code it
wrote. Run them in a container:

```bash
docker build -t ballerina-skill-bench benchmark
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -e ANTHROPIC_API_KEY -v "$PWD:/repo:ro" \
  -v "$PWD/benchmark/results:/repo/benchmark/results" -w /repo \
  ballerina-skill-bench python3 benchmark/bench.py run --arm main=main --arm new=my-branch --suite build
```

The repository is mounted read-only, so the agent can't change the graders, the tasks or `.git`; only `results/` is
writable. Run it from a normal clone: a git worktree keeps its `.git` outside the mount.

Outside a container, build tasks need `--unsafe-host`. Answer tasks give the agent read-only tools, limited to the
arm's plugin folder.

A build agent has a shell, so it could look through the file system and find this folder's reference projects. The
plugin path no longer points there, and the trace counts every tool call whose input names `benchmark/tasks`,
`benchmark/lib`, the grader or the fixtures; the report warns about such runs. Don't trust a run it flags.

## Cost

Rough Sonnet figures: an answer run costs about $0.06, a build run about $0.18. The `quick` suite for two arms with the
default repetitions is 72 runs and about $5; `all` is 296 runs and about $25. `--dry-run` prints the estimate for
your batch. Haiku costs about a tenth of that on answer runs and a quarter on build runs; Opus costs more.

## Checking the tasks themselves

```bash
python3 benchmark/bench.py calibrate                 # every scorer and grader, no model calls
python3 -m unittest discover -s benchmark/tests      # unit tests
```

Calibration checks that each answer scorer passes its `fixtures/pass/` answers and fails its `fixtures/fail/` ones,
and that each build grader passes the task's `reference/` projects and fails each `known-bad/` project on the check
it was written to fail. CI runs the unit tests and the answer calibration; build calibration needs Ballerina.

## Adding a task

- **Answer task:** `tasks/answer/<id>/` with `task.json` (`id`, `kind: "answer"`, `title`, `ballerina`), `prompt.md`,
  `score.py` (a `score(answer)` function returning `(status, evidence)`, status `pass`, `fail` or `n/a`; helpers in
  `lib/scoring.py`), and at least one answer in `fixtures/pass/` and one in `fixtures/fail/`.
- **Build task:** `tasks/build/<id>/` with `task.json` (adds `grader`, `references`, `known_bad` mapping each
  known-bad folder to the check it must fail), `prompt.md`, the reference projects and `known-bad/` projects. Graders
  live in `lib/grade_ho.py`; test servers in `lib/servers/` (`int_server.py` mocks the third-party APIs of the
  integration services).
- Add the task to a suite in `suites/`, run `bench.py calibrate`, and bump `tasks/VERSION` when a change would make
  old results incomparable (a restart refuses a batch started with another task-set version).

Write prompts from scratch, in your own words.

## Not covered yet

Other agents (GitHub Copilot CLI, Codex), Windows, tasks that need Docker services (Kafka, PostgreSQL), and the
skill's activation (loading on a Ballerina prompt and staying out of others).

## License

Apache License 2.0, like the rest of this repository. The task prompts, fixtures and reference projects are covered
by the same license.
