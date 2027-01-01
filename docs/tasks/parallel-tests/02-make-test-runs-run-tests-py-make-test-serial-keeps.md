---
title: 'make test runs run_tests.py, make test-serial keeps the old way, affected.py passes its modules to it; CLAUDE.md and ENVIRONMENT.md'
proposal: docs/proposals/parallel-tests.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [Makefile, .github/affected.py, CLAUDE.md, .agents/ENVIRONMENT.md, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [parallel-tests/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T15:49:45.928Z'
base: 183d886573728b8c59cf0c0cce9091ea9de6fcea
built: '2027-01-01T15:58:18.894Z'
built-tree: b5f4f443bf603ae09222c2a945d38052c0fcd90b
units: [cli, packaging]
blocked-by:
widened: [plugins/discipline/tests/test_plugin.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

docs/proposals/parallel-tests.md §3.2. `make test` runs `python3 .github/run_tests.py`; `make
test-serial` keeps today's two `unittest discover` commands; `.github/affected.py` passes its chosen
modules (and bench/'s when `bench_affected`) to run_tests.py instead of one unittest process. CLAUDE.md's
Commands and .agents/ENVIRONMENT.md name both targets.

## Tests

`make check` passes with the new target and its wall time is recorded in the task's Built section;
affected.py's change covered by a test in test_run_tests.py or test_plugin.py where it selects modules.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `make test` is `python3 .github/run_tests.py` (its default `-j`, min(cores, 8)); `make test-serial` the
  two `unittest discover` commands, outside `make check`.
- `.github/affected.py`: `command(chosen, bench)` gives one `run_tests.py` run with the chosen plugin
  modules as paths and `bench/tests` when bench/ is affected; `run_tests.py` added to the gate's own
  definition (`FULL`). Decision docs/decisions/2027-01-01-the-affected-gate-runs-its-chosen-tests-through-run-tests-py.md.
- CLAUDE.md Commands and .agents/ENVIRONMENT.md (Test infrastructure) name both targets.
- Wall time: the full gate (`make check`, through `discipline gate --affected`, which ran it since the
  Makefile changed) passed in 104 s on this 8-core sandbox (391 s user CPU); the last serial full gate, at parallel-tests/01's commit,
  took 494 s (.claude/review/runs.jsonl).
- Tests (after the widening): `AffectedGateScriptTest.test_the_chosen_tests_run_through_run_tests_py_in_one_run`
  in `plugins/discipline/tests/test_plugin.py` pins `command` (the plugin modules as paths in order, `bench/tests`
  when bench/ is affected, one `run_tests.py` run); `.github/run_tests.py` added to the full-gate files in
  `test_the_gates_definition_and_the_entry_points_run_the_full_gate`.

- Paths widened by the build loop: plugins/discipline/tests/test_plugin.py (plugins/discipline/tests/test_plugin.py: The task's Tests section asks for a test of affected.py's change. affected.py's existing tests are AffectedGateScriptTest in this file: it needs a test that command() gives one run_tests.py command (plugin module paths, plus bench/tests when bench is true), and `.github/run_tests.py` added to the full-gate files in test_the_gates_definition_and_the_entry_points_run_the_full_gate.); listed as docs/assumptions/parallel-tests.md#a7.
