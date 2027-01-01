---
title: 'Ten parallel runs against one serial: a test that fails only in parallel fixed with a regression test'
proposal: docs/proposals/parallel-tests.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/tests/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [parallel-tests/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T16:01:18.430Z'
base: 067a790d2af0d19e0c80738e93b68f89339c68cd
built: '2027-01-01T16:27:10.652Z'
built-tree: 974c4cecf86fa383343e962519b65254699d6e3c
units: []
blocked-by:
---

## Brief

docs/proposals/parallel-tests.md §3.3. Run the full suite ten times in parallel (`make test`) and once
serially (`make test-serial`); compare the tests run and their results. Any test that fails only in
parallel is a bug in that test (it writes outside its temporary folder or shares state): fix the test's
isolation with a regression test that shows it, never by running it serially. Record the ten wall times
in the Built section.

## Tests

The ten runs' results and times in the Built section; a regression test per fix. Without findings, the
task changes no test files and says so.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

Measured on 2027-01-01, on a 16-core Linux machine (so `-j` is 8), at base 067a790:

- **Ten parallel runs** (`python3 .github/run_tests.py`, what `make test` runs), one after another:
  all ten passed, each `1614 tests in 39 modules, 8 processes`. Wall times: 102, 102, 102, 102,
  103, 102, 102, 102, 102, 102 s.
- **One serial run** (`make test-serial`): passed; 1521 tests in the plugin's suite (483 s) and 93 in
  bench/'s (7 s), 1614 in all, 490 s of wall time: the same number of tests as every parallel run.
- No run printed a failure, an error, a warning or a skip, and no run left a file changed or
  untracked in the repository (`git status` clean apart from this file).
- **No test failed only in parallel**, so this task changes no test files and adds no regression test.
