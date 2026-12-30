---
title: 'SPEC section 0''s users line stays as it is until after harness-independence phase 2'
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["0"]                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a20' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a20: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30. The maintainer also asked to revisit it after phase 2 (.agents/STATUS.md).

## Decision

SPEC §0's users line, "teams (and solo developers) using Claude Code", stays unchanged: it still reads true while Claude Code is the only harness, and the README says so plainly. It is revisited after harness-independence phase 2 (the runner and the adapters); .agents/STATUS.md lists that.

## Alternatives turned down

- Widening it to any agent CLI now: nothing but Claude Code runs the loops yet, so it would claim more than is built.
