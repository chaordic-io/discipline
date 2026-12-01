---
title: Build-time verification in tasks built
proposal: docs/proposals/build-workflow.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/skills/bootstrap/templates/claude/review/project.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-01T20:31:27.074Z'
base: 5747ce408f11350952e5cd67353b932d7acc4bf2
built: '2026-12-01T20:34:05.415Z'
units: [method, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
