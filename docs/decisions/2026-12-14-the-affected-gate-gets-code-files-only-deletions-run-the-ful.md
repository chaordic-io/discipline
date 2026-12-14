---
title: The affected gate gets code files only; deletions run the full gate
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_gate_cache.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/04          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building task gate-speed/04 (docs/proposals/gate-speed.md §3.3): `affectedGate` gets "the changed files",
but the proposal doesn't say which changes count (records, deleted files), what happens with none, how
the cache keys an affected pass, nor where `discipline gate` lives in the code.

## Decision

- The files given are the code files changed between the base and the working tree snapshot: paths
  under `docs/`, `.agents/`, `.claude/review/` and `.claude/build/` (`tasks.CODE_RECORDS`) are left out,
  as from the gate cache's code tree. Starting a task changes its task file and proposal, every gate run
  appends to the runs log, and the snapshot can carry its own index lock: none of that is code.
- Deleted files are not given (a checker handed a path that no longer exists usually fails on it).
  When the only changes are deletions, the full gate runs instead and says so, since nothing would tell
  the affected tool what depended on them.
- No changed code files: nothing runs, the command passes and says "nothing to check", and nothing is
  logged in `runs.jsonl` (as for a skipped cached gate).
- A cache row carries `scope`; a row without one is the full gate's. An affected pass is keyed by the
  command after `{files}` is substituted, or by the command plus the list given on standard input, so a
  different set of files is a different run even on the same code.
- With `{files}`, standard input is closed; the full gate keeps the caller's standard input as before.
- `discipline gate` is `tasks.gate_main` (the gate code already lives in `tasks.py`), dispatched from
  `cli.COMMANDS`; `tasks.gate_run` returns a `GateRun` (passed, tail, reused, scope, command, note,
  files), and `run_gate` stays as the tuple-returning wrapper `build commit` uses.

## Alternatives turned down

- Giving every changed file, records included: the task file, proposal and runs log are in every list,
  so `{files}` commands written for code (`ruff {files}`, `go vet`) would need to filter them, and the
  runs log a gate run appends to would change the list, defeating the cache.
- Giving deleted files too: tools such as linters and test runners fail on paths that don't exist; a
  project that needs them can compute them from git itself.
- With no changed files, running the command with an empty list: `pytest {files}` would then run every
  test (a full gate under another name) and `eslint {files}` would fail.
- A separate `gate.py` module: `tasks.py` already holds the gate, its timing and its cache; another
  module would import most of it back.
