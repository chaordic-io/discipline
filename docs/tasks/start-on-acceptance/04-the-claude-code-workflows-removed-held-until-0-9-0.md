---
title: 'The Claude Code workflows removed, held until 0.9.0 is tagged: the JS, its harness and tests, workflow-only code, docs, the migration note and /discipline:upgrade'
proposal: docs/proposals/start-on-acceptance.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/workflows/, plugins/discipline/tests/run_workflow.js, plugins/discipline/tests/parse_workflow.js, plugins/discipline/tests/test_build_loop.py, Makefile, plugins/discipline/skills/upgrade/] # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/08, start-on-acceptance/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1, §6.6]           # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.3, §Q-a 5. **Draft: not to be built before 0.9.0 is tagged** (the workflows ship
deprecated in 0.9.0 through runner-benchmark/08, and are removed in the release after), and only after
runner-benchmark/08 is done; a person sets it ready after the tag. Delete `plugins/discipline/workflows/`,
`tests/run_workflow.js`, `tests/parse_workflow.js`, `tests/test_build_loop.py` and the workflow cases in
other tests, the `make lint` step that parses the scripts, and code only the workflows use (found by
removing them and letting the gate say; candidates: the usage snapshot behind `review quota`, `build
prepare`'s workflow-only flags; anything the runner's command nodes use stays). The `build-loop` and
`review-loop` skills keep their names and start the runner (08 made them so). README, the plugin README,
SPEC §6.1 and §6.6 lose the workflow descriptions; `/discipline:upgrade` (skills/upgrade) and CHANGELOG
get the migration note: "the JS workflows are gone; `/discipline:build-loop` and `/discipline:review-loop`
start `discipline run`; a `/loop … /discipline:build-loop` keeps working; a project that called the
workflow by name calls the skill or `discipline run build`". Widen to the docs and tests it needs.
Done: the full gate passes with the workflows gone; a test that no skill, doc or template names a
workflow file any more.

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
