---
title: The maintainer confirms the gate-speed assumptions as built
date: 2026-12-14
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['§3', '§6']                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/gate-speed.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer answered in a session on 2026-12-14: "a88: rather rework than left undone. Otherwise, take all your recommendation." The open items were docs/assumptions/gate-speed.md A1 to A91, all built on the recommended option while gate-speed (docs/proposals/gate-speed.md) was built and reviewed.

## Decision

Every open item in docs/assumptions/gate-speed.md (A1 to A91) is confirmed as built: the recommended
option each item names stands, and the spec states it as settled.

A88 (a set-aside file changed after an interrupted commit): read as "keep going; work that has to be
redone is better than work left blocked". That is the built option: the person's later version is kept,
the other set-aside files are put back, and the kept files are named with the git command that brings
the set-aside version back (`build.restore_aside`), rather than refusing to put anything back until
someone resolves it.

## Alternatives turned down

- Every option not ticked in the items listed above, as each item names it; the maintainer chose the recommended, built option for all of them.
- A88: refusing to put anything back until the conflict is resolved, turned down by the maintainer ("rather rework than left undone").
