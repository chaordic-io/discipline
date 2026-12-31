---
title: 'The role mapping''s names and capabilities are checked by runners.py, its types by the config schema'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ['6.9']                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_runners.py, plugins/discipline/tests/test_config.py, plugins/discipline/tests/test_check.py]
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/04          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/04 adds `runners:` and `run:` to the project settings and asks `discipline check` to report
an unknown runner, an unknown role and a role its runner can't meet. Where each of those checks lives had to
be chosen.

## Decision

- `config.PROJECT` holds the types only: `runners` (`default`, `roles` with a free role key each, and a free
  runner key each for `{billing}`) and `run` (positive numbers), at the PROBLEM level, unknown keys inside an
  entry a warning, as for every setting.
- Which runners and roles exist, and whether a runner meets a role (its declared `Capabilities`), are
  `runners.problems` (for `discipline check`) and `runners.plan` (the plan-time refusal), one function behind
  both so the check and the run can't disagree.
- The adapter registry is filled on first use (`runners.known()` imports `runner_claude`, which registers
  `claude-code` and imports `runners` itself), so `runners` never imports an adapter at module level.
- The fake runner declares every capability; a test that needs a weaker runner declares a subclass.

## Alternatives turned down

- Runner and role names as `allowed` values in the schema: `config` would import the runner registry and the
  prompt roles (a cycle through `runner_claude`, which reads the settings through `config`), and the
  capability check can't be a schema rule anyway, so the names would be checked in two places.
- Failing the load (ERROR level) on a malformed mapping: every command reading the project settings would
  stop for a setting only the DAG runner reads.
- Importing `runner_claude` at the bottom of `runners.py`: a circular import at load time, fragile under
  `python -m` and partial imports.
