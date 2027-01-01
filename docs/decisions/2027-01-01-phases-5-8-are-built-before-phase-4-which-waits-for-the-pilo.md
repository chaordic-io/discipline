---
title: 'Phases 5-8 are built before phase 4, which waits for the pilot and the Copilot and Pi logins'
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build, method]        # one or two of the spec's areas, e.g. invoicing
spec: ['§6.8']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/harness-independence.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

2027-01-01, before an unattended night: phase 4 (docs/proposals/copilot-and-pi-runners.md) waits for
phase 3's pilot (its §Q-a 5) and for the maintainer's Copilot CLI and Pi logins, and phases 5-8 were
chained after it (harness-independence §Q-a 2: the phases in §7's order). Asked whether phases 5-8 may
be built ahead of phase 4, the maintainer chose "Yes, 5→8 now"; asked for a spending cap for the night's
builds, they answered "no budget other than what is on the subscription".

## Decision

- Phases 5, 6, 7 and 8 are built in that order before phase 4; phase 4 follows once the pilot is done and
  the logins are there. Phase 5's first task no longer depends on copilot-and-pi-runners/06.
- Phases 6 and 8 wait for phase 5's docs task (node-worktrees-and-delivery/08), not its live run (09),
  which waits for the throwaway GitHub and GitLab repositories the maintainer names.
- The night's build runs have no USD budget; the subscription's own limits bound them.
- Phase 8's removal of the workflows still waits for the 0.9.0 tag (start-on-acceptance §Q-a 5).

## Alternatives turned down

- Keeping §7's order: nothing but the pilot would run overnight.
- A USD cap on the night's builds ($75, $150 or $300 list price).
