---
title: Parallel tests - this repository's gate runs its test modules in parallel processes
status: accepted             # proposal | accepted | building | built | dropped
date: 2027-01-01
accepted-by: [maintainer]    # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2027-01-01         # the date it was accepted
area: [gate]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer, 2027-01-01: "yes, write the parallel tests proposal", after the build loop's commit of
runner-benchmark/01 timed out. The workflow runs `discipline build commit` (the full gate, then the
commit) in a shell call capped at 10 minutes, and this repository's gate now takes about 9: the unit
tests alone run 479 s, one module after another. Tasks 01 and 02 of runner-benchmark were committed by
hand for that reason.

## Summary

- `make test` runs the test modules (the plugin's and `bench/`'s) in parallel processes instead of one
  `unittest discover` after another: measured on this machine (16 cores), 479 s → 101 s with 8 processes,
  every test passing.
- A small standard-library script, `.github/run_tests.py`, starts one `python -m unittest <module>` per
  module, the slowest first (their last durations), up to N at a time; prints each failing module's
  output in full and a summary; fails when any module fails or when fewer tests ran than it found.
- `.github/affected.py` uses it for the modules it chooses; `make test-serial` keeps the old way, for
  debugging an interaction between tests.
- This repository's gate only: nothing in the plugin or users' repositories changes.
- Effort: about 3.5 h, three steps, the gate's own files, so built alone.

## Assumptions

None beyond §Q: the questions are the number of processes, the order, and the serial target.

## Purpose fit

SPEC §0: agents working unattended for days. A gate near the workflow's 10-minute limit stops the build
loop at every commit (it did on 2026-12-31 and 2027-01-01), and a 9-minute gate at every commit tempts
skipping it. A fast full gate keeps "never commit broken code" cheap. E1 (few moving parts): one script,
standard library, no test framework added.

## 1. Current state

- `Makefile` `test`: `cd plugins/discipline && python3 -m unittest discover -s tests`, then the same in
  `bench/` (runner-benchmark/02). 1502 tests in 34 modules, 479 s serially.
- Slowest modules alone (serial, 2027-01-01): test_build 89 s, test_run_build 55 s, test_tasks 51 s,
  test_plugin 44 s, test_run_review 26 s, test_checks_from_base 23 s, test_review_context 23 s,
  test_run_cli 21 s; the other 26 under 20 s each.
- Isolation: every test that touches git works in its own temporary repository (`tests/test_team.py`
  `Repo`, CLAUDE.md: "a test that writes outside its temporary folder is a bug"); no test changes the
  working directory (`os.chdir`: none) or binds a port. Two modules read `Path.home()`-relative paths
  (test_prompt, test_runner_claude), patched per test.
- `.github/affected.py` runs `python -m unittest <chosen modules>` in one process, and `bench/`'s
  `discover` after it.
- CI (`.github/workflows/check.yml`) runs `make check` on GitHub's runners (4 vCPUs on public
  repositories **(verify)**).

## 2. Requirements and sources

- `python -m unittest <module>` exits non-zero when a test fails or errors, and prints `Ran N tests` on
  standard error (Python's unittest documentation, **(verify)** for 3.10, the oldest Python supported).
- `os.cpu_count()` and `concurrent.futures` in the standard library (3.10+).

## 3. Design

### 3.1 `.github/run_tests.py`

- **Finds** the modules: `test_*.py` in `plugins/discipline/tests/` and `bench/tests/`, each run from its
  own folder (`cwd` as `make test` does today) *(convention)*.
- **Runs** `python -m unittest <module>` per module in a subprocess, at most `-j N` at once (§Q 1), each
  with the gate's environment; a thread pool only waits on the processes *(convention)*.
- **Order:** the slowest first, from the durations of the last run (a git-ignored
  `.github/.test-durations.json`, rewritten after each run), unknown modules first; the longest module
  then starts at once and bounds the wall time *(convention)*.
- **Output:** one line per failing module and its full output (stdout and stderr) after all finish; a
  summary (`1502 tests in 35 modules, 8 processes, 101 s`); passing modules print nothing *(convention)*.
- **Exit:** non-zero when any module exits non-zero, or when the tests run are fewer than a serial
  `unittest discover` would collect (counted once, by loading the suite without running it), so a module
  that fails to import or a discovery difference can never pass silently *(convention)*.
- **No partial runs:** every module runs even after a failure, so one run reports every failing module.

### 3.2 Where it is used

- `make test`: `python3 .github/run_tests.py` (with `-j` from §Q 1).
- `make test-serial`: the current two `unittest discover` commands, kept for debugging an interaction
  (§Q 3).
- `.github/affected.py`: passes its chosen modules to `run_tests.py` instead of one `unittest` process.
- CLAUDE.md's Commands section and `.agents/ENVIRONMENT.md` name both targets.

### 3.3 Interference between tests

Running modules at once can show tests that share something: a fixed path, an environment variable
written to `os.environ` without restoring it (per process, so harmless across modules), a file in the
repository, the git common directory's gate cache. Step 3 runs the parallel suite ten times and the
serial suite once, and compares: any test that fails only in parallel is a bug in that test (it writes
outside its temporary folder, CLAUDE.md), fixed with a regression test, never by running it serially.

## 4. Options considered

- **Split by test class** (measured: 93 s with 12 processes against 101 s by module): finding the
  classes needs parsing or loading every suite, and base classes are picked up by mistake; not worth
  8 s. Revisit when one module alone bounds the gate (test_build, 89 s).
- **A third-party runner (pytest-xdist):** the plugin has no dependencies and its tests use unittest;
  adding a test framework for speed is a dependency (E6). Turned down.
- **Raising the workflow's shell timeout:** 10 minutes is the shell tool's maximum; the workflow can't
  raise it. The runner (`discipline run build`) has no such cap and builds today; this proposal makes
  the gate fast for both.
- **Only the affected tests at commit:** the commit's full gate is the guarantee ("never commit broken
  code", docs/proposals/gate-speed.md); turned down.
- **Making the plugin run users' tests in parallel:** a project's gate is its own (`gate` in the project
  settings); out of scope. A note in the working skill could follow if this works well here.

## 5. Tests and verification

- `run_tests.py`'s own tests (`tests/test_run_tests.py`, against a temporary folder of small test
  modules): a failing module fails the run and its output is printed; every module runs after a failure;
  an import error fails it; fewer tests than discovered fails it; the order follows recorded durations;
  `-j 1` gives the serial result.
- Ten parallel runs and one serial of the whole suite: the same tests, all passing (§3.3); the wall
  times recorded in the task.
- The gate itself: `make check` passing with the new `test` target; CI passing.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `.github/run_tests.py` and its tests (§3.1) | 2 h |
| 2 | `make test`, `make test-serial`, `.github/affected.py`, CLAUDE.md and ENVIRONMENT.md (§3.2) | 30 min |
| 3 | Ten parallel runs against one serial; any test that fails only in parallel fixed with a regression test (§3.3) | 1 h |

All three change the gate's own definition: one task each, committed alone.

## Q. Questions for the user

1. **How many processes.** Options: (a) `min(cores, 8)` *(recommended: 8 measured 101 s here; more
   gains little while test_build bounds it, and it leaves cores for the agents running beside the gate)*;
   (b) every core; (c) a fixed 4 (what CI has).
2. **Order.** Options: (a) the slowest first, from the last run's durations in a git-ignored file
   *(recommended)*; (b) alphabetical, no state.
3. **The serial target.** Options: (a) keep `make test-serial` for debugging *(recommended)*; (b) `-j 1`
   on the new script only.

## Q-a. Answers

The maintainer, 2027-01-01: every recommendation: (1) `min(cores, 8)` processes; (2) the slowest first,
from the last run's durations in a git-ignored file; (3) `make test-serial` kept.
- Accepted by maintainer, 2027-01-01. Recommendations accepted.

## Built
