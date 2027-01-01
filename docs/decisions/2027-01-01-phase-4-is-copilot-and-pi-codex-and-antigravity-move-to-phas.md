---
title: Phase 4 is Copilot and Pi; Codex and Antigravity move to phase 9; 0.9.0 after phase 8
date: 2027-01-01
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [Wille Faler]        # who decided (names or roles); empty when an agent decided alone
area: [method, build]        # one or two of the spec's areas, e.g. invoicing
spec: ['§6.8']               # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/harness-independence.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer, 2027-01-01, on the size of phases 4-8: "Why don't we reduce phase 4 to copilot and pi
(we have copilot license, pi is independent of AI provider). Codex and Antigravity can be phase 9, and I
think after phase 8, we can cut 0.9.0".

## Decision

- Phase 4 (harness-independence §7) builds the Copilot and Pi adapters only, with roles mapped to them
  and their cost and billing per step.
- The Codex and Antigravity adapters move to a new phase 9, after phase 8.
- 0.9.0 is released once phase 8 is done, with phases 1-8 in it; it stays the next release, with no
  intermediate ones (decision 2026-12-29-the-next-release-is-0-9-0-with-no-intermediate-releases).
  Phase 9 comes after it.

## Alternatives turned down

- All four adapters in phase 4 (the plan since 2026-12-30): Codex and Antigravity have no account here
  to try them on yet, and phase 4 was the least predictable phase.
- Releasing 0.9.0 after phase 3 or after phase 4: the maintainer chose after phase 8.
