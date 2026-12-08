---
title: Signals and discipline retro
proposal: docs/proposals/feedback-loop.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_signals.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [feedback-loop/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_signals.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-08T16:55:47.505Z'
base: 21214ef7332d285c2bdd1707d17c456044853f72
built: '2026-12-08T17:07:38.603Z'
built-tree: 06662457fce4daf6cf1a0187fd3a1cedfa277968
units: [cli, feedback]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 2 of docs/proposals/feedback-loop.md (§3 Design, §5 Tests, §Q-a Answers).
- `src/discipline/signals.py`: pure functions over parsed records computing every signal in the §3 table:
  findings funnel per lens, repeated kinds, assumptions confirmed vs changed per area and time to answer,
  tasks failing `tasks built` and repairs, verifier flakes per lens, rework (lines changed by a commit
  without a `Task:` trailer within N days of a task's commit; N = `retro.reworkDays` in
  `.claude/review/project.json`, default 14), flow times, coverage, cost per run / fixed finding / built
  task. Each signal over weekly buckets where it is a trend. A signal without enough data says so.
- `discipline retro [--since DATE] [--json]` in `cli.py`: Markdown for people, JSON for the skill and the
  report (stable keys; document them in the module docstring).
- Tests: fixtures per signal incl. empty records, one run, history without `kind`, several weeks; rework
  against a real temporary git repository with agent (`Task:` trailer) and human commits.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `discipline retro [--since] [--json]` is `src/discipline/signals.py` (the JSON keys are in its docstring),
  described in docs/SPEC.md §6, "What the records show".
- Conventions taken (listed as assumptions): rework leaves out docs/, .agents/ and .claude/review/; a
  rejection whose reason starts `fixer:` is the fixer's, any other is a verifier's refutation; a task is
  accepted when its file was first committed; cost per fixed finding and per built task counts only work
  since that loop's first logged run; a task "failing" verification is one a build run started that is
  still building or blocked (repairs are counted per run, not per task); minimum data points per signal.
- Still needed outside this task's paths: `.claude/review/units.json` must cover the new files
  (`signals.py` and `tests/test_signals.py`, e.g. in the `records` unit), or `discipline check` fails on
  uncovered files.
