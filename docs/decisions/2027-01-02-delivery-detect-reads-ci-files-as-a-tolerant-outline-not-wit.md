---
title: 'delivery detect reads CI files as a tolerant outline, not with the strict config YAML reader'
date: 2027-01-02
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_delivery.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/07 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/07 builds `discipline delivery detect`, which has to read GitHub Actions
workflows and `.gitlab-ci.yml` files written by other people, in YAML the plugin doesn't control.

## Decision

`delivery.py` reads CI files with its own tolerant outline: mappings, lists and scalars by indentation, each
with its line number; block scalars (`run: |`) kept as text, flow lists (also over several lines) split, and
whatever it doesn't understand (flow mappings, anchors, tabs, stray lines) skipped, never an error. It reads
only what detection needs (triggers, jobs, environments, steps, rules) and is never used for discipline's own
files. Detection then reports what it found with file and line, and errs to "can't tell" (which makes the
skills ask) rather than guessing; a wrong "releases on tags" is the unsafe side, so a CI file it doesn't read
turns that into "can't tell".

## Alternatives turned down

- **The strict config reader (`yamlconf`):** it refuses, on purpose, much of what CI files use (flow mappings,
  anchors, multi-line strings), so most real workflows would be unreadable.
- **A YAML library (PyYAML, ruamel):** the plugin is standard library only (E6).
- **Regular expressions over the raw text:** no notion of which key a line belongs to (a `branches:` under
  `pull_request` would read as a push filter).
- **Calling the forges' APIs** (GitHub environments, deployments): needs credentials and a network, and a
  bootstrap before any remote exists has neither.

## Conventions taken during the build

- What counts as deploying is a list (environments, known actions and commands, names with deploy, release,
  publish or ship); a push-triggered workflow deploying nothing it recognises is listed as `ci`, not counted.
