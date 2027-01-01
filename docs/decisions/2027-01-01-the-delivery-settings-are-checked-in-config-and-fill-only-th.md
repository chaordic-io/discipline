---
title: 'The delivery settings are checked in config, and fill only the keys a project gives into the deliver stage'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_config.py, plugins/discipline/tests/test_pipelines.py]
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/01 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/01 adds the `delivery:` settings (proposal §3.1): where their schema,
their combination checks and their reader live, and how the build pipeline's `deliver` stage takes them
without changing phase 2's pipeline.

## Decision

- The schema is `config.PROJECT`'s `delivery` field (values in `config.DELIVERY_VALUES`, defaults in
  `config.DELIVERY_DEFAULTS`); the combinations that can't work, and the unit/granularity warning, are
  `config.delivery_issues`, which `config.report` adds to the project's issues, so `discipline check` shows
  them in its `delivery` section with no change to `check.py`. The remote check runs `git remote` in the
  project root.
- `config.delivery_settings(settings)` is the one reader of the delivery in effect, each malformed key
  falling back on phase 2's value, for the later delivery tasks.
- `pipelines._fills` puts into the `deliver` stage only the keys the settings give (valid ones); the default
  `build.yaml` has none, so a project without the block gets phase 2's pipeline and hash exactly. `_fills`
  now names the setting behind each edit, so the drift warning names `delivery.<key>` as it names
  `build.<key>`.

## Alternatives turned down

- Writing every delivery key, with its default, into the default `deliver` stage: the pipeline's hash and
  every existing copy's `pipelines diff` would change for projects that set nothing.
- Checking the combinations in `check.py`: not this task's path, and `config.report` already carries
  settings issues with their lines and sections.
- Refusing unknown values as ERROR (the load fails): every reader of the project settings would stop on a
  typo in `delivery:`; PROBLEM fails `discipline check` while the readers fall back, as `runners` does.
</content>
</invoke>
