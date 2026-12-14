---
title: Gate cache keyed by the code tree
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/init.py, plugins/discipline/src/discipline/cli.py, .gitignore, plugins/discipline/tests/test_gate_cache.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_team.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/02]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_gate_cache.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 3 of docs/proposals/gate-speed.md (§3.2 Gate cache, §5, §Q-a).
- A passing gate is recorded in `.claude/review/gate.jsonl` (local: `discipline init` and this repo's
  .gitignore ignore it) as `{tree, command, at}`; `tree` is the working tree snapshot with the records
  left out (`docs/`, `.agents/`, `.claude/review/`, `.claude/build/`). `run_gate` skips the run when the
  same command passed on the same tree and says so ("the gate passed on this code at <time>"); only
  passes are cached; `--no-cache` on `tasks built` and `build commit` forces a run. `build commit`
  therefore reuses `tasks built`'s pass when the review changed no code.
- Tests in `tests/test_gate_cache.py` with real git repos (`tests/test_team.py` `Repo`): reused on the
  same code, not after a code change, reused after a records-only change, not for another command,
  `--no-cache`, a missing or corrupt gate.jsonl means a run.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
