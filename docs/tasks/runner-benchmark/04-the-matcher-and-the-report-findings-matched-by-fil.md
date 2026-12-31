---
title: 'The matcher and the report: findings matched by file, line and kind; the paired bootstrap; per measure the difference, its 90% interval and width beside the attempts'' spread'
proposal: docs/proposals/runner-benchmark.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [bench/]               # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

docs/proposals/runner-benchmark.md §3.3 (matching) and §3.6 (the report), build step 4. Match a raised
finding to a case by file, a nearby line and kind, without a judge; ambiguous matches counted and shown.
Measures per arm: recall, known non-issues raised, all findings raised, cost, time. The paired bootstrap
over cases (seeded): per measure each arm's figure with its interval, the difference runner − workflow
with its 90% interval and width, beside the spread between attempts of one arm; flag an interval that
excludes 0 (which side) and one wider than the attempts' spread. No margin and no verdict: the
maintainer judges (§Q-a 1).

## Tests

Property tests over random paired samples (an interval contains its estimate; identical arms give a
difference interval around 0; widths shrink with more cases), golden cases worked by hand, and the
matcher's tricky inputs (line drift, two findings on one line, kind mismatch).

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
