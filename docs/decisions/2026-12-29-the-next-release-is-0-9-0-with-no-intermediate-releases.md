---
title: 'The next release is 0.9.0, with no intermediate releases'
date: 2026-12-29
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/project-owned-lenses.md
---

## Trigger

project-owned-lenses §Q 4 asked whether that proposal ships with harness-independence phase 1 or in a
later release.

## Decision

The work after 0.8.1 (harness-independence phase 1, project-owned lenses, commit-stops, batch-checks and
what follows) goes into one release, 0.9.0, cut when the maintainer is happy with it, with no
intermediate releases. 0.9.0 carries a migration path from earlier plugin versions. A feature built and
then replaced before 0.9.0 (such as `overrides.rules`) never ships and needs no migration of its own.

## Alternatives turned down

- Release 0.9.0 with harness-independence phase 1 alone and migrate `overrides.rules` in 0.10.0: the
  maintainer isn't concerned with the size of the next release.
