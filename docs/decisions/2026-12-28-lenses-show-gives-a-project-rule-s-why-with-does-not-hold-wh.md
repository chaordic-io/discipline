---
title: 'lenses show gives a project rule''s why, with ''does not hold'' when off'
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.7"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_lenses.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a9' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a9: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

`discipline lenses show` prints, for a custom lens off by its `when`, `custom: <why> (its rule does not hold)`; for a built-in lens under `overrides.rules`, `project rule: <why>` when on and the same text plus ` (its rule does not hold)` when off.

## Alternatives turned down

- Separate reasons for on and off (`whyOn`/`whyOff`) in the profile: more for projects to write.
- Printing the rule itself as the reason: JSON is not a reason a person reads.
