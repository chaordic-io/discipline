---
title: A foreground build whose remaining tasks all wait exits 3
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'dag-runner#a94'       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/dag-runner.md#a94: a foreground build that stops with "nothing ready: every remaining
task waits" (on a dependency outside the run, or an open question). Built: exit 0, as nothing the run
could do is left. The maintainer ticked 3 on 2027-01-01.

## Decision

A foreground build exits 0 only when its last plan had nothing ready and nothing waiting; a remaining
task that waits, on anything, makes it exit 3 (docs/SPEC.md §6.9). Tasks not in the plan at all (drafts
of proposals not accepted) don't count. Task dag-runner/18 builds it.

## Alternatives turned down

- 0 when every remaining task waits on something outside the run (what was built): a script would read
  a build held back by an unbuilt dependency or an open question as finished.
