---
title: The build-loop workflow
proposal: docs/proposals/build-workflow.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/run_workflow.js, plugins/discipline/tests/test_build_loop.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-01T20:42:17.517Z'
base: 1f44c95c861e93d32da5e961e071241f59f94854
built: '2026-12-01T20:44:35.949Z'
units: [review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
