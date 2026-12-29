---
title: The per-step figures go inside the cost signal of retro --json
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a6' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a6: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

The per-step figures (time and cost per role) go in `discipline retro --json` as `signals.cost.steps`, a judged block inside the cost signal; the report draws them beside it.

## Alternatives turned down

- A top-level `steps` signal of its own: needs new rows in the README's signal table and the retro skill for what is a breakdown of cost; easy to move later if wanted.
