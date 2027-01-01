---
title: 'make test runs run_tests.py, make test-serial keeps the old way, affected.py passes its modules to it; CLAUDE.md and ENVIRONMENT.md'
proposal: docs/proposals/parallel-tests.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [Makefile, .github/affected.py, CLAUDE.md, .agents/ENVIRONMENT.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [parallel-tests/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
