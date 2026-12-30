---
title: STATUS marks a phase done in the change that completes it
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a24' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a24: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

`.agents/STATUS.md` marks harness-independence phase 1 done in the task that completes it, before its review and commit: STATUS is a snapshot meant to be right once the change is committed (it was reviewed and committed in e9be865).

## Alternatives turned down

- Writing "in review" and leaving it for a later handover: STATUS would be wrong once the commit lands, until someone remembers.
