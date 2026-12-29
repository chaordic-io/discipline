---
title: 'Evidence per agent step in runs.jsonl, cost and time per step in retro and report'
proposal: docs/proposals/harness-independence.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/workflows/build-loop.js, plugins/discipline/workflows/review-loop.js, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/report.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py, plugins/discipline/tests/run_workflow.js] # the paths this task changes; nobody else edits them meanwhile
depends-on: [harness-independence/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py, plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-28T14:48:58.899Z'
base: b7bc8d27646904247833d6b9c33b6bdfb3bf4b89
built: '2026-12-28T15:10:06.856Z'
built-tree: 19740bfb2ea3d6a7e905512c13881eb38dfc7872
units: [feedback, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 2 of docs/proposals/harness-independence.md (§3.9 "Evidence and cost", §3.8 events;
docs/SPEC.md §6.1 "What the loops record"). The baseline the phase-2 benchmark and the ETA need: what
each agent step was given, what ran it, what it returned and how long it took.
- Both workflows (`workflows/build-loop.js`, `workflows/review-loop.js`) record one entry per agent
  step they spawn (their `spawn` helpers already count every agent and the flakes): `role` (the
  role names of harness-independence/01's `discipline prompt`), `label` (the workflow's step label,
  e.g. `build:<task>`, `review:<unit>`), `model` (the model asked for, e.g. `reviewModel`, else
  `default`), `promptHash` (from `discipline prompt … --json`, harness-independence/01), `inputs`
  (references, not contents: the task id, the unit, the tree, the finding indexes), `result` (`ok`,
  `failed` for no result, or the step's own outcome where its schema has one), `started` and
  `seconds`. Tokens and cost only where the runtime reports them: check whether Claude Code's workflow
  `agent()` exposes usage (**verify**, the proposal's §2); where it doesn't, record `tokens: null`,
  `cost: null`, `billing: "unknown"` ("cost unknown", §3.9), never an estimate.
- The steps go to `.claude/review/runs.jsonl` through the existing record commands (`discipline build
  record`, `discipline review record`), as a `steps` list on the run's line or as lines of their own
  (`kind: step`, like `kind: gate`) carrying their run's id: choose, and record it as a technical
  decision (alternatives turned down). Whatever the shape, `review.runs()` and `review.gates()`, and so
  every existing signal, must read the log exactly as before, and a log written before this change
  (no steps) must read without errors. A malformed step is refused by the record command with a
  message, as a malformed run is today (`run_row`).
- `discipline retro` gets a per-step signal: per role, the number of steps, median and 90th-percentile
  seconds, failures (flakes), and tokens and cost where recorded (with how many steps had none), judged
  like the other signals (`judged`, `MINIMUM`: too little history says so); `--json` carries it.
  `discipline report` draws it beside the existing cost signal (`signals.cost`), which keeps its
  meaning.
- Update docs/SPEC.md §6.1 ("What the loops record", the retro and report paragraphs) with the new
  record and signal.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
- `tests/test_build_loop.py`, `tests/test_review.py` (scripted agents through `tests/run_workflow.js`):
  a run records one step per spawned agent with its role, label, model, hash, inputs and result; a
  step whose agent returned nothing is recorded `failed` and still counted as a flake.
- `tests/test_build.py` / `tests/test_review.py`: the record commands write the steps, refuse a
  malformed step (each field's wrong type), recording twice stays safe; a runs log from before (no
  steps) and one mixing gate, run and step lines read back with `runs()` and `gates()` unchanged
  (round trip).
- `tests/test_signals.py`: the per-step signal over seeded logs (medians and percentiles with numbers
  worked out, steps without tokens or cost counted apart, too little history); `tests/test_report.py`:
  the report shows it and still renders with no steps logged.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Shape: a line per step, `kind: step`, with its run's id, written in the same append as the run's line
  (decision docs/decisions/2026-12-28-agent-steps-get-their-own-lines-in-the-runs-log.md). `runs()`
  and `gates()` skip step lines; `steps()` reads them.
- Usage: Claude Code's workflow `agent()` reports no usage (its API reference in the installed runtime,
  2.1.358), so every step has `tokens: null`, `cost: null`, `billing: "unknown"`.
- Assumptions (docs/assumptions/harness-independence.md): the record step is not among the steps (#a4);
  the agent returns its prompt's hash, from `discipline prompt … --json | grep -o …` (#a5); the per-step
  figures are `cost.steps` in `retro --json`, not a signal of their own (#a6); bookkeeping steps have
  the role `command` (#a7).
- Conventions: `result` is one kebab-case word (`ok`, `failed`, `finished`, `unfinished`, `blocking`,
  `tasks`, `returned`, `no-prompt`, `no-verdicts`, `gate-failing`, `not-ok`); seconds to a tenth; the
  90th percentile by nearest rank; median and percentile from 5 steps of a role (`MINIMUM["steps"]`);
  `review record` adds the run's tree to each step's inputs.
