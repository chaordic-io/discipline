---
title: 'Build loop: review-pending tasks first'
proposal: docs/proposals/gate-speed.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/run_workflow.js] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/07]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 8 of docs/proposals/gate-speed.md (§3.7, first bullet). A follow-up from building
0.7.0 (.agents/STATUS.md): the build loop stopped at once when tasks were built but waiting for review.
- At the start of a round, when `build plan` lists `reviewPending` tasks, the loop runs the review loop
  over their recorded units (`tasks built --json` / the task's `units`), then commits them with
  `build commit <ids> --reviewed` when agents commit (and pushes per task 07), before building anything
  new. If the review doesn't complete, it stops as today, saying why.
- Tests in `tests/test_build_loop.py` (the workflow run harness): review-pending tasks reviewed and
  committed first; a failed review stops the loop without building.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
