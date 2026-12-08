---
title: Signals and discipline retro
proposal: docs/proposals/feedback-loop.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_signals.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [feedback-loop/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_signals.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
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
