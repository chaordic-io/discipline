---
title: The maintainer confirms the dag-runner assumptions a95 to a100 as built
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/dag-runner.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer answered the six items the run 20270101-172039-9781 added to docs/assumptions/dag-runner.md
(A94 to A100, from tasks dag-runner/16 and /17), asked as multiple choice on 2027-01-01. A94 was changed
(its own decision, 2027-01-01-a-foreground-build-whose-remaining-tasks-all-wait-exits-3.md); the rest on
their recommended, built option.

## Decision

A95 to A100 are confirmed as built: a build reporting failures, and a review whose gate or record fails
or that leaves partial units, exit 3 (A95, A96); the widening of dag-runner/16 by run_build.py stands
(A97); a bad `build.deliveryWait` is a `discipline check` warning, as the reader falls back to 30 minutes
(A98); the delivery reads the setting from the primary worktree's project settings (A99); any positive
number of minutes, fractions included (A100).

## Alternatives turned down

- Every option not ticked in A95 to A100, as each item names it.
