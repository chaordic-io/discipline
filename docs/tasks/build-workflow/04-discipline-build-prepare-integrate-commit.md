---
title: 'discipline build: prepare, integrate, commit'
proposal: docs/proposals/build-workflow.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/assumptions.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/init.py, plugins/discipline/tests/test_build.py, .gitignore] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-01T20:39:49.558Z'
base: d116ff8043b6dc256ae0e7e3c541a6286cb9100f
built: '2026-12-01T20:41:53.532Z'
units: [cli, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
