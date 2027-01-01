---
title: The parallel test runner runs each module as a one-module discover and counts in a separate process
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [gate]                 # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_run_tests.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: parallel-tests/01      # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `.github/run_tests.py` (docs/proposals/parallel-tests.md §3.1, task parallel-tests/01): how each
module is started, and how "fewer tests than loading the suites collects" is counted, when this
repository has two test folders with modules of the same name (`test_report.py`, `test_review.py` in
both `plugins/discipline/tests/` and `bench/tests/`).

## Decision

- Each module runs as `python -m unittest discover -s <folder> -p <module>.py` from the folder's parent:
  the same working directory, `sys.path` and module name as the whole-folder `unittest discover` of
  `make test` (so a module that imports a neighbour by name behaves the same), one module per process.
- The expected count comes from one process per folder, started alongside the modules, that loads each
  module with `TestLoader.discover(folder, pattern=<module>.py)` and counts without running; a module that
  exits 0 having run fewer tests than it loads (no `Ran N tests` line counts as 0) fails the run.
- Python 3.12+ exits 5 from a module with no tests ("NO TESTS RAN"); a module that loads none and runs
  none passes, as it does under a whole-folder discover.

## Alternatives turned down

- `python -m unittest <module>` run from the tests folder: a different working directory from `make test`
  today, so a module relying on it would pass serially and fail here (or the other way round).
- `python -m unittest tests.test_x` from the plugin folder (what `.github/affected.py` does): a different
  module name from discover's, and `bench/tests` would need the same treatment.
- Counting in the runner's own process: it would import every test module into the runner, and the two
  folders' same-named modules would collide in `sys.modules`.
- One counting process for both folders: the same collision.
