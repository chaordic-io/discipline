---
title: Records quote the user only where the words add something
date: 2026-12-16
kind: product                # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method, records]      # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_plugin.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from:                        # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer found that the plugin over-records the exact words used in a session: accepting every
recommendation with "go with that" should tick the items as accepted, not record the phrase.

## Decision

A record says what was decided, who decided and when. A person is quoted only where their exact words
carry what a summary would lose: a condition, a limit, an answer outside the options offered. A plain
acceptance ("go with that", "take your recommendations") is recorded as accepted: the ticks,
`--by people`, the date. This is in `/discipline:working` step 7 and `/discipline:answers`, and in the
templates: the decision's Trigger, a proposal's Q-a answers, the roadmap in `.agents/STATUS.md` and
the work file's goal. Shipped in 0.7.2; existing records are left as they are.

## Alternatives turned down

- Never quoting: an answer with a condition or outside the options loses meaning when paraphrased, and
  the records are where a later reader checks what exactly was agreed.
- Rewriting existing records: they are history, and the maintainer asked for less going forward.
