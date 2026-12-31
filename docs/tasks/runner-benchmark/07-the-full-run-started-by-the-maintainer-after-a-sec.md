---
title: 'The full run, started by the maintainer after a second go-ahead with the pilot''s cost; the report; the maintainer''s verdict as a decision'
proposal: docs/proposals/runner-benchmark.md
status: draft                # draft | ready | building | built | blocked | dropped
owns: [bench/, docs/SPEC.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §3.5-3.6 and build step 7. Waits for the maintainer's second go-ahead
with the pilot's measured cost. The full run (and the third arm if the pilot showed a difference), the
report, and the maintainer's verdict recorded as a decision (`--kind product --by people`) that SPEC §6.9
cites.

## Tests

The report and the decision committed.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
