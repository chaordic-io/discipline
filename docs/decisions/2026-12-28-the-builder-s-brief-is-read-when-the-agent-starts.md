---
title: 'The builder''s brief is read when the agent starts'
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.6"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_build_loop.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a2' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a2: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

`discipline prompt builder` reads the task's brief when the agent starts, so its front matter shows the task as `building` (with `started` and `base`) rather than `ready`, as the plan's brief did. The task body, paths and overlay are unchanged.

## Alternatives turned down

- Snapshotting the brief at plan time and passing it in an input file: an extra file and step for a front-matter difference that changes nothing the builder does.
