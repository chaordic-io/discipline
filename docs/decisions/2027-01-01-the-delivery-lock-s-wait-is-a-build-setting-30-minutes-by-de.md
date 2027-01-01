---
title: 'The delivery lock''s wait is a build setting, 30 minutes by default'
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'dag-runner#a46'       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/dag-runner.md#a46: how long a run's delivery waits for the delivery lock while another
run delivers. Built: a fixed 30 minutes (`worktrees.LOCK_TIMEOUT`), then the delivery waits for a later
`discipline run deliver`. The maintainer ticked "A run setting" on 2027-01-01.

## Decision

The wait is the project setting `build.deliveryWait` in `.claude/review/project.yaml`, in minutes, a
positive number; unset, it is 30 minutes, as built. After it the delivery waits, recorded, as before.
The settings schema knows the key, the template's project.yaml names it in a comment, and the build
pipeline passes it to the delivery. The spec's §6.9 states it; task dag-runner/17 builds it.

## Alternatives turned down

- A fixed 30 minutes (what was built): a project whose gate takes longer than that could not wait for
  another run's delivery.
- Waiting indefinitely: a stuck holder would hold every other run's delivery with no end.
