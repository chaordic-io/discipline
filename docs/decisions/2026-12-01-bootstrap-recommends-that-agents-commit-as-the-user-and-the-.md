---
title: 'Bootstrap recommends that agents commit as the user, and the user pushes'
date: 2026-12-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
---

## Trigger

The first self-review run raised it (docs/assumptions/general.md A2): bootstrap's batch-3 recommendation
for every repository changed from "the user commits" with no plugin-level decision. The maintainer
confirmed the built option on 2026-12-01.

## Decision

Bootstrap offers three commit policies and recommends **agents commit as the user (the configured git
identity, no Co-Authored-By trailer), and the user pushes**: every gated change is saved as it is made,
and nothing leaves the machine without the user. Under every policy, nothing is committed unless the gate
passes. Recorded in `plugins/discipline/skills/bootstrap/SKILL.md`, batch 3, question 1.

## Alternatives turned down

- **The user commits** (the earlier recommendation): work stays uncommitted for long autonomous runs, and
  a crash or a bad edit risks more of it.
- **Agents commit and push:** nothing would leave the machine with the user's say-so; offered, not
  recommended.
- **Agents commit with agent attribution (Co-Authored-By):** turned down by the maintainer.
