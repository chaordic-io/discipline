---
title: 'A Fixes: value of the form proposal/NN is a task id, whether or not the task file exists'
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_trace.py]                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a17' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a17: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

A `Fixes:` trailer value is a task id when it has the form `<proposal>/<NN>`, whether or not the task file still exists; a value that resolves to a commit is a commit; anything else is kept and shown as unresolved.

## Alternatives turned down

- Only when a task file with that id exists: a task dropped or renamed later would turn an old commit's trailer unresolved.
