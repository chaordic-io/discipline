---
title: Each agent returns the hash of its own prompt
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build review]         # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a5' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a5: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

Each agent returns `promptHash`, taken from `discipline prompt … --json` right after it has read the brief the plain command printed, before it changes any file; the workflow logs it with the agent's step. The hash is taken when the brief is read, not after the work: a builder's brief holds its task file in full, and the builder then fills that file's Built section, so a hash taken at the end would be of a prompt it was never given (found by the review loop, review-loop#1, 2026-12-28).

## Alternatives turned down

- Making the pointer itself `discipline prompt … --json`, so the agent reads its brief inside JSON: breaks the tests that follow the plain command, and the brief is harder to read.
- Having the record command recompute the hash later: the hash would not be of the prompt the agent got.
