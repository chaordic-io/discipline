---
title: The maintainer confirms the accept-to-build assumptions as built
date: 2026-12-29
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['§6.5']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/accept-to-build.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer ticked every item in docs/assumptions/accept-to-build.md (A1 to A24) on its recommended,
built option, committed in b74dcbf ("Answers: accept-to-build assumptions ..."). The items were built
while accept-to-build (docs/proposals/accept-to-build.md) was built and reviewed.

## Decision

Every item in docs/assumptions/accept-to-build.md (A1 to A24) is confirmed as built: the recommended
option each item names stands, and docs/SPEC.md §6.5 (and the README for A22) states it as settled.

## Alternatives turned down

- Every option not ticked in A1 to A24, as each item names it; the maintainer chose the recommended,
  built option for all of them.
