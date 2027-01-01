---
title: 'Every reader and writer through paths, the suites run in both layouts'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/, plugins/discipline/tests/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: yes               # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5, §6.9]             # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.1, §6 step 2. Every module that reads or writes a location (review, build, gate, tasks,
signals, run, runs, run_build, run_review, runstatus, work, handover, prompt, proposals, check,
trace, report, worktrees) gets it from `paths`: `review.STATE`, `run.PROMPTS`, `build.LOOP_STATE`,
`gate.CODE_RECORDS` and the record-folder lists built from the table, no literal `.claude/review` or
`.claude/build` left in `src/` outside `paths.py` (a test greps for them). Exclusive: it touches paths
across the code. The suites that write records run in both layouts (a parameter or a mixin over the
layout), so the old layout keeps working through 0.9.x (§3.5: readers fall back, `discipline check`
warns once "this repository uses the pre-0.9 layout: run `discipline migrate`"). Done: the whole suite
passes in both layouts; the warning tested.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
