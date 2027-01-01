---
title: 'The review benchmark matches by file, line window and kind, and reports a percentile paired bootstrap'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [bench/tests/test_report.py]
superseded-by:               # set later: the file of the decision that replaced it
from: runner-benchmark/04    # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task runner-benchmark/04 (docs/proposals/runner-benchmark.md §3.3 matching, §3.6 the report): match the findings
each arm raised to the harvested cases "by file, nearby line and kind, without a judge", and report per measure
the paired difference with its 90% bootstrap interval beside the spread between attempts. How near is nearby,
what counts as ambiguous, which bootstrap interval and what "spread between attempts" is were open.

## Decision

- **Targets of a review:** its case, the other cases and the known non-issues harvested on the same tree and
  unit. A target fits a finding when the files are the same (`./` and `\` normalised) and the lines are at most
  `--window` apart (default 5).
- **Outcomes:** exactly one fitting target of the finding's kind (`review.slug`, as the plugin records kinds):
  matched. Several of its kind, or none of its kind but one of unknown kind, or an unknown kind on the finding,
  or no line with the right file and kind: ambiguous, counted and listed with the candidates, never counted as
  found. Only fits of another kind: near (shown, not a match). A case is found once however many findings
  match it; known non-issues are counted distinct.
- **Per case and arm**, a measure is the mean over that arm's successful reviews (attempts) of the case;
  failed reviews are left out and counted per arm. Each arm's figure is the mean over cases.
- **The bootstrap** is the percentile paired bootstrap over cases (cases resampled with replacement,
  `random.Random(seed)`, 2000 resamples by default), its interval the 5th and 95th percentiles of the resampled
  means (linear interpolation, Hyndman-Fan type 7), for each arm and for the differences `A − B`.
- **Spread between attempts:** per arm, the range of the figure computed per attempt (attempt k is the k-th
  successful review of a case by the arm, in the results file's order), over the paired cases; `tooWide` when
  the difference's interval is wider than the larger arm's spread, unknown with fewer than two attempts.
- The matcher and the statistics live in `bench/report.py`, the command is `bench/bench.py report`.

## Alternatives turned down

- **A model judging ambiguous matches** (docs/proposals/evals.md's later step): a second source of variance and
  cost; the brief asks for no judge, so ambiguous matches are shown for the maintainer to read.
- **Kind mismatches counted as matches** (file and line alone): kinds are the one check that the finding is
  about the same defect; they are shown as `near` instead, so a reader can see how many a looser rule would add.
- **BCa or studentised intervals:** better coverage on skewed data, but more code to get right with no library;
  the percentile interval is the plainest to check by hand (the golden cases in the tests). Whether it matches the
  interval darkbench's paired bootstrap (its R-3.4.26) reports is to be checked when its D3 step is built.
- **Spread as the mean per-case disagreement between attempts:** on a different scale from the aggregate
  difference (a case-level quantity against a mean over cases), so the `tooWide` flag would compare unlike
  things; the proposal's own margin option (§Q 1a) reads spread as the headline figure's movement between
  attempts.
- **Failed reviews scored as finding nothing:** would mix "the arm broke" into recall; they are counted beside
  the figures instead.
