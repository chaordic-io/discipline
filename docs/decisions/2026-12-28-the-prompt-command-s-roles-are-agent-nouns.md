---
title: 'The prompt command''s roles are agent nouns'
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build review]         # one or two of the spec's areas, e.g. invoicing
spec: ["6.6"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_plugin.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a3' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a3: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

The roles of `discipline prompt` are agent nouns: builder, repairer, batch-repairer, slicer, reviewer, skeptic, second-verifier, fixer, delta-reviewer. They show in the CLI and in phase 2's DAG nodes, and can be renamed later.

## Alternatives turned down

- The workflows' step labels (build, repair, batch-repair, slice, review, verify, verify2, fix, delta): those name steps, not the agents that run them.
