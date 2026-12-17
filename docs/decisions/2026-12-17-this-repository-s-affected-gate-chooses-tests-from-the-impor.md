---
title: 'This repository''s affected gate chooses tests from the import graph'
date: 2026-12-17
kind: technical              # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [gate]                 # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_plugin.py]  # AffectedGateScriptTest
superseded-by:               # set later: the file of the decision that replaced it
from:                        # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Batches of 3 (`build.batch`, gate-speed §Q-a 3) had no effect here because the repository had no
`affectedGate`, so every task paid for the full gate (about four minutes) whatever its size. The
maintainer accepted setting one up while discussing a size threshold for checks inside a batch.

## Decision

`affectedGate` is `python3 .github/affected.py {files}`. The script always runs `make lint` and
`discipline check`, then the unit test modules for the changed files: for a module of the CLI, the tests
that import it or any module importing it (transitively, read from the `from discipline import` and
relative import lines), plus `test_<module>`; for a test module, itself; for any other file, the tests
whose source names it (its file name, or `skills/<name>` for a skill), else `test_plugin` (the claims).
The gate's own definition (Makefile, the script, the CI workflows, pyproject) and the CLI's entry
points (`cli`, `__main__`, `__init__`, `bin/`), which nearly every test runs through the command line,
run the full gate. Every commit still passes the full gate (§3.4): the affected gate only catches a
breakage early inside a batch.

## Alternatives turned down

- **Computing the affected set in the plugin** (gate-speed §4): still turned down. This is the
  project's own script, for its own stack, not the plugin's.
- **A hand-kept map from modules to test modules** (gate-speed §4: it can pass broken code): the map is
  derived from the imports on every run, so it can't go stale; what it misses (a module reached only
  through the command line) is caught by the full gate at the batch's commit.
- **`pytest --testmon`:** a third-party tool, for a repository whose plugin has no dependencies.
- **Only a faster full gate (test modules in parallel):** still worth doing, but it doesn't make a
  one-module change cheap; `test_build` alone takes about a minute.
