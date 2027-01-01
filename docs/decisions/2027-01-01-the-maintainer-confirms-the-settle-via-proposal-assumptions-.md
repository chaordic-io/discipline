---
title: The maintainer confirms the settle-via-proposal assumptions as built
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['§6.5']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/settle-via-proposal.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer answered the open items of docs/assumptions/settle-via-proposal.md in a session on 2027-01-01, asked as
multiple choice. They answered A3 and A4 (--via-proposal is refused while the held-back task is draft or ready; the answers skill says to set it aside first) themselves, each on its recommended, built option, and chose to
confirm every other open item as built, as recommended: those were internal choices (parser edge cases,
event-log fields, exit codes of usage errors, names, test layout, widenings that already stood).

## Decision

Every open item of docs/assumptions/settle-via-proposal.md answered on 2027-01-01 (A1, A2, A3, A4) is confirmed as built: the
recommended option each item names stands, and the spec and code comments state it as settled (their
"assumed, not confirmed" markers removed).

## Alternatives turned down

- Every option not ticked in those items, as each item names it; the maintainer chose the recommended,
  built option for all of them.
