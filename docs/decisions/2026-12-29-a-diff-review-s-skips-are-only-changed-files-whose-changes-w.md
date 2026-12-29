---
title: 'A diff review''s skips are only changed files whose changes weren''t all read'
date: 2026-12-29
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.6"]               # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_prompt.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a13' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a13: the maintainer confirmed the option built (the recommended
one), committed in 61126dc on 2026-12-29. The question arose because reviewers of large changed files read
only the diff and listed those files as skipped, so the units stayed unmarked and the batch commit failed
(build loop run 2026-12-28).

## Decision

A first review reads every file of the unit in full, and any file it did not is in `skipped`. A diff
review reads every change in its diff and enough around it to judge it; `skipped` lists only changed files
whose changes it did not all read. The unchanged parts of a changed file are not skips. A unit with a skip
stays unmarked, to be reviewed again (SPEC §6.6, "What a reviewer skips"; the reviewer prompt of
`discipline prompt reviewer`, `plugins/discipline/src/discipline/prompt.py`).

## Alternatives turned down

- Any changed file not read in full counts as skipped: diff reviews of large files would then have to read
  them whole, which costs a review loop's diff economy for no check the diff misses.
- Nothing in a diff review counts as skipped: a reviewer that didn't read a change could then mark its unit
  as reviewed.
