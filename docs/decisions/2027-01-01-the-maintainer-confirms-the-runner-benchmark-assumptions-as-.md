---
title: The maintainer confirms the runner-benchmark assumptions as built
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ['§6.9']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/runner-benchmark.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer answered the open items of docs/assumptions/runner-benchmark.md in a session on 2027-01-01, asked as
multiple choice. They answered A15 (each harness's default model), A18 (±5 lines), A19 (a different kind is `near`), A25 (3 attempts in the review half's full run), A30 (the first `attempts` lines, the rest refused as extraAttempt), A21 (the range of the larger arm), A4 and A6 (billing `unknown` rather than a possibly wrong `subscription`), A13 (the ledger scopes the workflow arm), A29 (the pilot runs against the draft pre-registration) themselves, each on its recommended, built option, and chose to
confirm every other open item as built, as recommended: those were internal choices (parser edge cases,
event-log fields, exit codes of usage errors, names, test layout, widenings that already stood).

## Decision

Every open item of docs/assumptions/runner-benchmark.md answered on 2027-01-01 (A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11, A12, A13, A14, A15, A16, A17, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30) is confirmed as built: the
recommended option each item names stands, and the spec and code comments state it as settled (their
"assumed, not confirmed" markers removed).

## Alternatives turned down

- Every option not ticked in those items, as each item names it; the maintainer chose the recommended,
  built option for all of them.
