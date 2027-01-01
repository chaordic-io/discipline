---
title: 'The affected gate runs its chosen tests through run_tests.py in one run, and run_tests.py counts as the gate''s definition'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [gate]                 # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: parallel-tests/02       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task parallel-tests/02 (docs/proposals/parallel-tests.md §3.2): `.github/affected.py` passes its chosen
modules to `.github/run_tests.py` instead of one `unittest` process.

## Decision

- `affected.py`'s `command(chosen, bench)` builds one `run_tests.py` command from the repository root: the
  chosen plugin modules as file paths (`plugins/discipline/tests/test_x.py`), then `bench/tests` when
  bench/'s tests are affected. Both suites run in the same parallel run, and a failure in one no longer
  skips the other; `select` still returns `tests.test_x` names.
- `.github/run_tests.py` joins the gate's own definition in `affected.py`'s `FULL`: a change to it runs
  the full gate, as a change to the Makefile does, since `make test` now is that script.

## Alternatives turned down

- Two `run_tests.py` runs, the plugin's then bench/'s, as the two `unittest` processes were: slower
  (the second waits for the first) and stops at the first failure, which run_tests.py's own rule (every
  module runs) exists to avoid.
- `select` returning file paths: changes every existing test of it and its meaning for no gain.
- Leaving `run_tests.py` out of `FULL`: a change to it would run only `test_plugin` (the claims) and
  never the suite through the changed runner.
