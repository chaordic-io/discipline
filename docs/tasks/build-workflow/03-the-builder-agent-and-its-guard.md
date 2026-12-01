---
title: The builder agent and its guard
proposal: docs/proposals/build-workflow.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/agents/builder.md, plugins/discipline/hooks/readonly_guard.py, plugins/discipline/tests/test_guard.py, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_guard.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-01T20:36:54.818Z'
base: ade923a6537fdf8361a884964d2c69c1e7cfb928
built: '2026-12-01T20:39:30.026Z'
units: [cli, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
