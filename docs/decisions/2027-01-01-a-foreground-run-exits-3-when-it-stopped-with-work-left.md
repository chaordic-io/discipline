---
title: A foreground run exits 3 when it stopped with work left
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'dag-runner#a66'       # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/dag-runner.md#a66: what exit code a foreground `discipline run` returns. Built: 0 for a
run that ran to its end whatever stopped it, 1 for a refusal, a failed run or a stop. The maintainer
ticked the other option on 2027-01-01: non-zero whenever the run stopped for anything other than
nothing left to do, so CI and scripts notice a budget or a failing gate.

## Decision

A foreground run (`discipline run build|review --foreground`, and `run resume --foreground`) exits:

- 0 when it ended with nothing left to do (no task ready or waiting for review, no stale unit left);
- 3 when it stopped for anything else: a budget, the task limit (`--max`), a failing gate after its
  repair, an incomplete review, a delivery that waits, a task waiting for a person's approval;
- 1, as before, for a refusal, a failed run or a stop (`run stop`, Ctrl-C).

3 is its own code so a script can tell "stopped, look at it" from "refused or broken". A detached start
keeps exiting 0 once the run is made. The spec's §6.9 states it; task dag-runner/16 builds it.

## Alternatives turned down

- 0 for any run that ran to its end, whatever stopped it (what was built): CI could not tell a run
  stopped by a failing gate from one that finished.
- 1 for every stop: would not let a script tell a refusal or a crash from a stop that needs a look.
