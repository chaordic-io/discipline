---
title: 'Fix: a run''s start prints discipline run status with its id, as the proposal says'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/run.py, plugins/discipline/tests/test_run_cli.py, docs/SPEC.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.9]                  # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_cli.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
fixes: [dag-runner/09]       # the commits or tasks it fixes: its commit's `Fixes:` trailer
started: '2026-12-31T11:22:28.148Z'
base: c9dbaf608a03eabe28b1195e44877c18f5efe44a
built: '2026-12-31T11:25:27.354Z'
built-tree: 7c8c8a89c8bf594a3ded4d0b184a1d0fb6016392
units: [records]
blocked-by:
---

## Brief

docs/proposals/dag-runner.md §3.1 says a start "detaches and prints the run id and `discipline run status
<id>`". `run.detach` (run.py, the lines after "started") prints the run id, its output file and `discipline
run stop <id>`, but no `run status`: task 09 was built before `run status` existed (task 10), and task 12
could only describe the gap in docs/SPEC.md §6.9 ("a start's output names `run stop`, not `run status`").
Print `follow it with \`discipline run status <id>\`` as well, keep the stop line, and correct that
sentence in §6.9 to say what a start prints.

## Tests

In test_run_cli.py, `test_a_detached_run_runs_in_its_own_session_...` asserts `run status` is NOT in a
start's output ("never a command that doesn't work yet"): that expectation was right before task 10 and is
wrong now, by the proposal §3.1; change it to assert the start names `discipline run status <run id>`,
citing §3.1 in the test. It fails before the fix.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
