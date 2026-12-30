---
title: The harness-independence subsection is appended as SPEC section 6.8
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.8"]                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a21' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a21: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

The SPEC subsection for harness independence (the harness boundary, the evidence per step, the lens registry's place, escaped defects' records) is appended as §6.8, so §6.6 and §6.7 keep their numbers.

## Alternatives turned down

- Inserting it before §6.6 and renumbering: decisions and tests cite §6.6 and §6.7 by number.
