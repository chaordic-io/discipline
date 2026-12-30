---
title: 'Escaped defects have their own window, retro.escapedDays, 90 days by default'
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a15' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a15: the maintainer ticked "A setting of its own (e.g. `retro.escapedDays`) with a longer default such as 90 days" instead of the built option (the rework window), in commit 763285d on 2026-12-30.

## Decision

Escaped defects (both kinds of event in SPEC §6.1, the fixes of reviewed lines and the findings in code a lens passed) are limited by their own window, `retro.escapedDays` in `.claude/review/project.json`, a whole number of days of at least 1, 90 by default; `retro.reworkDays` (14) keeps limiting rework only. `discipline retro --json` reports the window beside `reworkDays`, and `discipline report` names it. A task builds the change (changed from what was built).

## Alternatives turned down

- The rework window, `retro.reworkDays` (14 days), as built: a defect found a month after the review would not count.
- No window at all: a fix years later would count against a review of code that has changed hands many times.
