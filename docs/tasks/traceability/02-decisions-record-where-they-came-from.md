---
title: Decisions record where they came from
proposal: docs/proposals/traceability.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/decisions.py, plugins/discipline/src/discipline/assumptions.py, plugins/discipline/tests/test_decisions.py, plugins/discipline/skills/bootstrap/templates/docs/decisions/README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_decisions.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-01T20:50:29.510Z'
base: 3eed9a2b10c4ddac91239bb13863ed586e231bc8
built: '2026-12-01T20:51:45.933Z'
units: [method, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
