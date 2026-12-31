---
title: 'run status with the ETA, stalls and cost; discipline report showing runs'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/eta.py, plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_eta.py, plugins/discipline/tests/test_runstatus.py, plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/report.py, plugins/discipline/tests/test_report.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/09]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.8]             # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_eta.py, plugins/discipline/tests/test_runstatus.py, plugins/discipline/tests/test_report.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T07:54:41.052Z'
base: 7f2fdddbca68b1b07c928ec508a867df2ce64533
built: '2026-12-31T08:10:19.138Z'
built-tree: 79b40efafda7f5331a22b3c3357e80238f6524e0
units: [feedback, records]
blocked-by:
---

## Brief

Build step 10 of docs/proposals/dag-runner.md (§3.8 "Progress and ETA"; §3.1 `run status`): what a person
sees of runs.

- **`src/discipline/runstatus.py`:** `discipline run status [RUN] [--watch] [--json]`, a subcommand in
  `run.py`'s dispatch (task 09). Without a run: every run of the repository (running, stopped, finished in
  the last day) with scope, progress (nodes done of those known), ETA, cost so far and why it stopped. With
  one: its nodes as done, running, waiting, blocked or stopped; elapsed time; the last activity of running
  nodes; stalls (task 02's idle rule); cost so far; a waiting delivery's "deliver with `discipline run
  deliver <run>`"; a stopped run's reason and what a person does next. `--watch` redraws when new events
  arrive (polling the events file; standard library only); `--json` for tools, with a stable shape.
- **`src/discipline/eta.py`:** a range (median to 90th percentile) per node kind from the `kind: step`
  lines of earlier runs (by role, runner and size: a task's changed lines, a unit's files), over the
  critical path of the remaining graph at the run's concurrency; nodes not added yet (repairs, fixes,
  delta passes) weighted by how often they appeared before. Early in a run (before its first batch closes)
  it is labelled a lower bound; with fewer than 5 earlier steps of a kind it says the history is thin (the
  proposal's convention).
- **`discipline report`** (`report.py`) shows the runs: each with its scope, duration, cost and outcome.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision
docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md and the boundary
in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every task of this
proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create the section
after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress); task 12 makes
the section whole. The JS workflows stay the default: change nothing in `workflows/`.

Done: the tests below pass and the fast gate is green.

## Tests

- `tests/test_eta.py` (acceptance): seeded histories give the expected median and p90; a thin history is
  labelled; the critical path at concurrency 1 and 3 over a hand-built graph; expected repairs from their
  past frequency; the lower-bound label early in a run.
- `tests/test_runstatus.py` (acceptance): the list and the one-run view from crafted run folders (running,
  stopped with a reason, a waiting delivery, a stall); the `--json` shape; `--watch` redraws on a new event
  (a short timeout, no long sleeps).
- `tests/test_report.py` (acceptance): runs appear in the report.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `run status` and `eta.py` as docs/SPEC.md §6.9 "Run status and the ETA" says; the decision
  docs/decisions/2026-12-31-run-status-reads-a-run-from-outside-it-stalls-by-two-cpu-sam.md.
- Assumed (listed by the loop in docs/assumptions/dag-runner.md): stalls from two CPU samples of the run's
  whole process tree; the concurrency the events show; the ETA over the graph known plus expected growth;
  `failed` shown as a node state of its own beside the five the brief names; the report's runs section last.
- Left for task 12 (paths this task doesn't own): `cli.py`'s help and a start's output don't name
  `run status` yet (`tests/test_run_cli.py` pins that a start doesn't).
