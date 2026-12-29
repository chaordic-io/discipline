---
title: The record step is left out of the recorded steps
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build review]         # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a4' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a4: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

The record step, which writes the step lines to `.claude/review/runs.jsonl`, is not itself one of the recorded steps: its result and time aren't known when it writes them. `agents` still counts it, so steps = agents - 1.

## Alternatives turned down

- Recording it with its result and time unknown (null seconds): a line that never carries information.
- Logging it in a second step after the record: one more agent per run for that line.
