---
title: Gate timing and first-time-quality signals
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/report.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_signals.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 2 of docs/proposals/gate-speed.md (§3.1 Gate timing, §5, §Q-a).
- `tasks.run_gate` records each run: `{kind: "gate", started, seconds, passed, scope: "full" |
  "affected", tree}`, in the current loop run's `runs.jsonl` line or as its own line outside a loop
  (keep runs.jsonl append-only and union-merge safe).
- `discipline retro` gains two signals: gate time (median and trend of full-gate seconds) and
  first-time quality per batch size (tasks verified without a repair, confirmed findings per task, batch
  gates passing first time, rework), with "too few to say" thresholds as the existing signals have.
  Each names when to act. `discipline report` draws gate time as a trend and first-time quality by
  batch size.
- Tests over fixture histories in `tests/test_signals.py` and `tests/test_report.py`; the recording in
  `tests/test_tasks.py`.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
