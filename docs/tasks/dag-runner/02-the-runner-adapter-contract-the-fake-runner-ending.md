---
title: 'The runner adapter contract, the fake runner, ending classification, nudges and liveness'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/runners.py, plugins/discipline/tests/test_runners.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/01]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.8]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_runners.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T01:08:09.397Z'
base: e04ce541423261a5383e1d0323d8c7180f4bd509
built: '2026-12-31T01:24:05.188Z'
built-tree: 679858551e75fdd2a853e8fe3bd4e15672404359
units: [records]
blocked-by:
---

## Brief

Build step 2 of docs/proposals/dag-runner.md (§3.3 "The adapter contract", "Endings", "Liveness"; §5
"Runners"): the runner layer that agent nodes call, with a fake runner for tests. No real harness yet
(task 03).

**`src/discipline/runners.py`:**
- **The contract:** a runner is called as `run(role, prompt, schema, cwd, model, limits)` and returns
  `{result, usage, events}`: `result` the parsed, schema-valid answer or none; `usage` `{seconds, tokens
  (input, output, cache), costUsd, model, billing}`, unknown values `None`, never estimated; `events` what
  happened (started, output seen, nudged, ended). Each runner declares its capabilities (schema
  enforcement, read-only tools, resume, token and cost reporting) as data; a registry maps runner names to
  their classes.
- **Endings** (one classification, used by every adapter): a schema-valid result (`ok`); a limit (`idle`,
  `ceiling`, `budget`); an `error`; a `permission-denied` (the tool and input named, no nudge); or no
  valid result (often a question in prose, or a parse error), which gets up to two nudges in the same
  session when the runner can resume: "no one can answer: build your recommendation and report it as an
  assumption" for prose, or the parse error; after them the node fails as a flake (`flake`). Results are
  validated against the role's JSON schema by a small validator for the subset the loops' schemas use
  (type, required, properties, items, enum). The exit code never decides; the checks after the node do.
- **Liveness:** a node is stalled when its idle limit passes with no new output and no CPU time gained by
  its process tree (read with `ps -o pid=,ppid=,time=` over the tree; a four-minute gate run is activity).
  The ceiling is a multiple of the node kind's 90th-percentile duration from earlier `kind: step` lines in
  `runs.jsonl` (`review.RUNS`), with a fixed fallback while there are fewer than five. Defaults: idle 10
  minutes, ceiling 3 x p90, fallback 60 minutes (the proposal's convention); arguments here, the settings
  that override them come in task 04. A stalled or over-ceiling node's process group is ended (TERM, then
  KILL after a grace period).
- **The fake runner** (`fake`): plays a script per role (a JSON list of steps: answer this result, print
  prose, go silent past the idle limit, be denied a tool, fail, edit these files in `cwd`), so the loops'
  scenarios run without a harness; refused, with one line saying why, unless `DISCIPLINE_FAKE_RUNNER=1`
  is set, which only tests set.

Verify, and record under Built (proposal §2, **(verify)**): whether process-tree CPU time is enough for
liveness or adapters need streamed output (`--output-format stream-json`); build the process-tree check
and say which.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_runners.py` (acceptance): the fake runner's scripts (each step kind), and its refusal
  without `DISCIPLINE_FAKE_RUNNER`; every ending classified, with the two nudges and the flake after them,
  and no nudge after a permission denial; the schema validator over valid and invalid answers (a missing
  required key, a wrong type, an enum, nested items); **liveness with real child processes**: one silent
  but busy (a CPU loop) is not stalled, one silent and idle (`sleep`) is stalled after a short idle limit
  and its process group ended; the ceiling from seeded step histories (3 x p90) and the fallback with a
  thin history.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- **(verify) Process-tree CPU or streamed output:** built the process-tree check (`runners.supervise`,
  `Liveness`); it is enough, and adapters don't need `--output-format stream-json` for liveness. Checked
  with real children: a silent busy loop (also as a grandchild under `sh`) is not stalled, a silent
  `sleep` is stalled after the idle limit and its whole group ended, a child ignoring TERM is KILLed. Linux
  `ps` counts CPU time in whole seconds, so gains are compared with the last activity rather than the last
  sample, and slow work adds up over the idle window. Not yet checked against a live Claude Code session
  waiting on a long model turn: task 03's live suite should time one; if a harness shows less than a second
  of CPU in 10 minutes while working, its adapter can add stream-json, whose lines count as output with no
  change here.
- **Conventions taken:** the contract's return also carries `ending` and `reason`; the classification
  order is limit, denial, valid answer, reported failure, no valid result (so a valid answer wins over a
  harness's failure flag, and the exit code is never read); a runner that can't resume flakes at once on no
  valid result; no nudge once the step's cost reached `Limits.budget_usd` (ending `budget`); the ceiling's
  node kind is the step line's `role`, p90 by nearest rank over steps with a positive duration; CPU gains are
  measured per process against the last activity, a new process counting all its time; the fake runner's
  `silent` is simulated (ends `idle` at once), its scripts come in code or from `DISCIPLINE_FAKE_SCRIPT`, and
  its `edit` paths must stay inside the node's directory; the validator also checks `pattern` (one loop
  schema uses it). Each is listed for the assumptions file by the loop.

- `plugins/discipline/src/discipline/runners.py` added to review unit records as `plugins/discipline/src/discipline/runners.py` (13 of 30 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_runners.py` added to review unit records as `plugins/discipline/tests/test_runners.py` (12 of 26 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
