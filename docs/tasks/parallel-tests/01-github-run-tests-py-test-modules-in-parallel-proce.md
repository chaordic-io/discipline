---
title: '.github/run_tests.py: test modules in parallel processes, slowest first, failures in full, a summary, fewer tests than discovered fails'
proposal: docs/proposals/parallel-tests.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [.github/run_tests.py, plugins/discipline/tests/test_run_tests.py, .gitignore] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_tests.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T15:25:27.191Z'
base: 80dfeb75d2e98017e351f608c8b1a9c138e3eaed
built: '2027-01-01T15:35:20.383Z'
built-tree: f8ec23ba2fd0d198646965946be5be059d85d781
units: [packaging, records]
blocked-by:
---

## Brief

docs/proposals/parallel-tests.md §3.1. A standard-library script (Python 3.10+): finds `test_*.py` in
plugins/discipline/tests/ and bench/tests/, runs `python -m unittest <module>` per module from its folder,
at most `-j N` at once (default min(os.cpu_count(), 8)); slowest first from the last run's durations in
the git-ignored `.github/.test-durations.json` (unknown modules first), rewritten after each run; prints
each failing module's full output after all finish and a summary line; exits non-zero when any module
fails or when fewer tests ran than loading the suites collects. Every module runs even after a failure.
Add the durations file to .gitignore.

## Tests

plugins/discipline/tests/test_run_tests.py against a temporary folder of small test modules: a failing
module fails the run and its output is printed; every module runs after a failure; an import error fails
it; fewer tests than discovered fails it; the order follows recorded durations; `-j 1` gives the serial
result. Never run against this repository's own suite from a test.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Each module runs as a one-module `unittest discover -s <folder> -p <module>.py` from the folder's
  parent (the same cwd, `sys.path` and module name as `make test`'s discover); the expected counts come
  from one loading process per folder. Decision:
  docs/decisions/2027-01-01-the-parallel-test-runner-runs-each-module-as-a-one-module-di.md.
- Conventions: positional paths (folders or test files) default to the two test folders, for
  `.github/affected.py` in step 2; `--durations FILE` overrides the durations file (the tests use a
  temporary one); a partial run keeps the other modules' durations and drops those whose file is gone;
  an unreadable durations file is ignored; a module with no tests passes (Python 3.12+ exits 5 there).
- Measured once on 2027-01-01 (16 cores, the whole suite, 8 processes): 1612 tests in 39 modules, 100 s,
  all passing.

- `plugins/discipline/tests/test_run_tests.py` added to review unit records as `plugins/discipline/tests/test_run_tests.py` (21 of 36 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
