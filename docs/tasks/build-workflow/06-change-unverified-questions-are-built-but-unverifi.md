---
title: 'Change: Unverified questions are built, but unverified defects are not → Other: Defects should be fixed, always, if we b'
proposal: docs/proposals/build-workflow.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/workflows/review-loop.js, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
from: 'docs/assumptions/general.md#a1' # the answered assumption it builds (docs/assumptions/…#aN): the answer approves it
started: '2026-12-01T20:44:39.166Z'
base: f26c0582326a15b8a215c1b288f16bf74ddaa745
built: '2026-12-01T20:47:22.562Z'
units: [cli, review-loop]
blocked-by:
---

## Brief

Unverified questions are built, but unverified defects are not Answer: Other: Defects should be fixed, always, if we believe it is a defect. Flakes need to be investigated until they are not flakey. (maintainer, 2026-12-01; docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md; was docs/assumptions/general.md#a1). Where: — built (plugins/discipline/workflows/review-loop.js:217). Review (behaviour): `questions` includes findings with `real === null`, where the verifier gave no verdict. Non-blocking ones go to `toAssume`, and the fixer changes code for them. Unverified defects with the same null verdict are recorded `open` and not fixed (line 243). So a question nobody has checked against the spec and decisions can lead to code changes, while a defect in the same state can't. The spec does not say which rule should apply.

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
