---
title: The CHANGELOG says in one line that overrides.rules may be replaced before 0.9.0
date: 2026-12-30
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a23' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a23: the maintainer confirmed the option built (the recommended one), ticked in commit 763285d on 2026-12-30.

## Decision

The CHANGELOG's Unreleased entry for the lens registry says in one line that `overrides.rules` may still be replaced before this release by docs/proposals/project-owned-lenses.md, a proposal not yet accepted (decision 2026-12-29-the-next-release-is-0-9-0-with-no-intermediate-releases: a feature replaced before 0.9.0 never ships). The line changes when that proposal is built.

## Alternatives turned down

- Leaving it out: a reader of the Unreleased notes would plan around a key that may never ship.
