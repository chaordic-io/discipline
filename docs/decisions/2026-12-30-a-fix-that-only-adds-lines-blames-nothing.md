---
title: A fix that only adds lines blames nothing
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_signals.py]                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a18' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a18: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

Escaped defects blame only the lines a fix changes or deletes. A fix that only adds lines (a missing check, say) counts against no commit, even the one its `Fixes:` names.

## Alternatives turned down

- Counting a reviewed commit its `Fixes:` names even when no changed line blames to it: the signal would rest on a trailer alone instead of on the lines, and a wrong or broad trailer would count.
