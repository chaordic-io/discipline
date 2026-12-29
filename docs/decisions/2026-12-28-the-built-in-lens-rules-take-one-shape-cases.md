---
title: 'The built-in lens rules take one shape, cases'
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.7"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_lenses.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a11' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a11: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

Every built-in lens in the plugin's internal `lenses.json` uses one shape, `cases: [{when, on, why}]`: the first case that holds decides, and the last is `always`. Users write `{when, why}` in their profile either way.

## Alternatives turned down

- Two shapes, a `when` with on and off reasons plus `firstMatching` cases for localisation: two shapes for one thing.
