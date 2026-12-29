---
title: Agent steps in Claude Code workflows stay untimed until the phase 2 runner
date: 2026-12-28
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build review]         # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build_loop.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a12' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a12: the maintainer confirmed the option built (the recommended one), answered in a session on 2026-12-28.

## Decision

Claude Code's workflow runtime gives scripts no clock (`Date.now()` throws), so the workflows' agent steps are logged untimed: `started` is the run's start and `seconds` is null (unknown, never estimated), until the phase 2 runner times its own nodes.

## Alternatives turned down

- Each agent stamping its own start and end with a shell command and returning them: agent-reported times, extra work in every prompt, for a gap phase 2 closes.
- Reading the times from the runtime's journal after the workflow returns, in a later command: depends on an internal format of one harness.
