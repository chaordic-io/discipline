---
title: 'overrides.rules replaces a built-in lens''s rule'
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.7"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_lenses.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a8' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a8: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

A project replaces a built-in lens's on/off rule with `overrides.rules: {lens: {when, why}}` in `.agents/profile.json`. Under `overrides`, the §6.3 checks that read lens settings from before a change already cover it.

## Alternatives turned down

- A new top-level key `lensRules`: outside the profile lens settings the §6.3 checks read.
- Allowing `when` on entries under `overrides.add` and `overrides.remove`: mixes forcing a lens with conditioning it.
