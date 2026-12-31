---
title: 'run build --proposal: a build run scoped to some proposals'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/build.py, plugins/discipline/tests/test_build.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/src/discipline/run.py, plugins/discipline/tests/test_run_cli.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/07, dag-runner/09, dag-runner/10, dag-runner/11] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.9]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_cli.py, plugins/discipline/tests/test_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T09:38:07.566Z'
base: 44197a04d9ca8fc1a8e48ea46bc3fb268b5e1089
built: '2026-12-31T09:53:53.006Z'
built-tree: b1ccb7d307f50c1b5a32851fae2fe4cbe0db33d2
units: [records]
blocked-by:
---

## Brief

docs/proposals/dag-runner.md §3.1: `discipline run build --proposal P ...` limits a build run to the
tasks of those proposals. Task 09 left it refused ("not built yet", run.py) because scoping needs
`build plan` to take the proposals (build.py `plan`, and `discipline build plan --proposal P ...`) and the
build program to pass them on (run_build.py). Build both: `build plan --proposal` plans only those
proposals' tasks (and slices only those proposals); the run's `run.json` records the scope; `run status`
shows it; without `--proposal` nothing changes. Remove the refusal in run.py.

## Tests

Real temporary repositories with two accepted proposals' tasks: `build plan --proposal A` plans only
A's; `run build --proposal A --foreground` with the fake runner builds only A's tasks; the scope is in
run.json; the old refusal is gone (the test that pinned it changes, citing this task).

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- How the plan is scoped (other proposals' ready tasks held back as not ready, every task kept for claims
  and dependencies): decision docs/decisions/2026-12-31-a-scoped-build-plan-holds-other-proposals-ready-tasks-back-k.md.
- Assumed: a scoped run leaves other proposals' built tasks pending review (or approval) to an unscoped
  run; a `--proposal` name is checked against the target branch at start, by existence only (a proposal
  that isn't accepted is not refused: its tasks wait "not accepted").
