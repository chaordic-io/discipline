---
title: 'The matcher and the report: findings matched by file, line and kind; the paired bootstrap; per measure the difference, its 90% interval and width beside the attempts'' spread'
proposal: docs/proposals/runner-benchmark.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [bench/]               # the paths this task changes; nobody else edits them meanwhile
depends-on: [runner-benchmark/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [bench/tests/]   # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-01T13:05:40.570Z'
base: 4b2b484317ae919039b61d7d5840120ab8be603a
built: '2027-01-01T13:10:39.046Z'
built-tree: 8711095ae6046049d561c072465072cfa5c7bfc3
units: [bench]
blocked-by:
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

- `bench/report.py` (the matcher, the paired bootstrap, the report) and `bench/bench.py report`; tests in
  `bench/tests/test_report.py`. The choices are in
  docs/decisions/2027-01-01-the-review-benchmark-matches-by-file-line-window-and-kind-an.md.
- Assumed (reported to the loop for docs/assumptions/runner-benchmark.md): a line window of ±5; a kind
  mismatch on the right file and line is `near`, not a match; failed reviews are left out and counted; the
  spread between attempts is the range of the per-attempt figures, and `tooWide` compares with the larger
  arm's spread.
