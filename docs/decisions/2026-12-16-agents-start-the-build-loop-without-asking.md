---
title: Agents start the build loop without asking
date: 2026-12-16
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from:                        # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer, starting the accept-to-build build run on 2026-12-16, removed the rule that a build
run waits for their go-ahead: they are working towards bounded autonomy for agents in this repository.

## Decision

CLAUDE.md "Build loop": agents start `/discipline:build-loop` on their own whenever tasks of accepted
proposals are ready. The bounds stay: only accepted proposals are built (accepting is a person's
decision), agents commit and the maintainer pushes (`commits.push: user`), and the loop's stops wait for
a person.

## Alternatives turned down

- Keeping the go-ahead per run: the acceptance already approves the build; asking again only delays it.
