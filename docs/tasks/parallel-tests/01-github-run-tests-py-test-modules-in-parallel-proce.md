---
title: '.github/run_tests.py: test modules in parallel processes, slowest first, failures in full, a summary, fewer tests than discovered fails'
proposal: docs/proposals/parallel-tests.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [.github/run_tests.py, plugins/discipline/tests/test_run_tests.py, .gitignore] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_run_tests.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
