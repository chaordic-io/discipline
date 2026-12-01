---
title: discipline trace
proposal: docs/proposals/traceability.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/trace.py, plugins/discipline/tests/test_trace.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/assumptions.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_trace.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-01T20:51:55.746Z'
base: 6dcd2426d5d46e8c7f7a1385986a114e2c6650ff
built: '2026-12-01T20:54:47.688Z'
units: [cli, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
