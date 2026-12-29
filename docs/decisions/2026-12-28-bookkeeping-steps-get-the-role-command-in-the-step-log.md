---
title: Bookkeeping steps get the role command in the step log
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build review]         # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a7' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a7: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

Bookkeeping steps (plan, prepare, integrate, commit, input writers, quota) are logged with the role `command`, after the proposal's §3.2 node type.

## Alternatives turned down

- A role per command (plan, prepare, commit, …): more role names in the retro and the report for steps that only run a command.
- Leaving them out of the steps: their time and cost would go unaccounted.
