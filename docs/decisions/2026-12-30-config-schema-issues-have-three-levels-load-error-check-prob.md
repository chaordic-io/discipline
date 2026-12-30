---
title: 'Config schema issues have three levels: load error, check problem, check warning'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['5', '6.3']           # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_config.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: configs-in-yaml/02     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `config.py` (configs-in-yaml step 2) put one schema per config file in code, checked on load
and by `discipline check` (docs/proposals/configs-in-yaml.md §3.3). Checking on load must not make
existing projects fail where their readers have always fallen back on a malformed value, and the
checks that already existed (`affectedGate`, `smoke`, `commits.*`, a unit's `human`) had to move into
the schema without changing what fails.

## Decision

- **One loader, `discipline.config`:** a table of the configs by name (`profile`, `project`, `units`),
  `load`, `load_at` (a git tree: YAML there, else JSON there), `path`/`rel` (the file in use), `exists`
  (a file test, for the session hooks), `alike` (a config's two names, owned alike by a task) and
  `old_format`. No other module names the paths or parses the files.
- **The schema is data:** a small `Field` tree per file (kinds, items, known keys, free-key values,
  required keys, allowed values, a minimum), with a custom check where a setting's rule is more than a
  type (`smoke`, `affectedGate`, `human`).
- **Three levels:** ERROR (the code can't use the value: `load` raises ConfigError, naming the file,
  line, key and, from YAML, what to write); PROBLEM (the reader falls back and `discipline check` has
  always failed on it: the same messages, with the line for YAML); WARNING (the reader falls back, and
  keys the schema doesn't know; `_`-keys are comments).
- **The units are read on first use** (`review.units_config()`, and `review.UNITS` through a module
  `__getattr__`, so the modules and tests that use the attribute keep working), cached once per
  process as the import-time read was.
- **The checks from before the change** read configs at a tree without the schema (`review.value_at`):
  they compare values, and an earlier file the schema would refuse still says what the checks were.

## Alternatives turned down

- **Every schema issue a load error:** a project with a stray `commits.by` value or an unknown key
  would see every command fail after upgrading, where today only `discipline check` complains.
- **Unknown keys refused:** keys of a newer discipline, or a project's own, would break older readers;
  a warning names a misspelt key without stopping anything.
- **A third-party schema library (JSON Schema):** a dependency (E6), and its messages can't name a YAML
  line or say what to write.
- **`UNITS` replaced by a function everywhere:** `prompt.py`, `handover.py`, `trace.py` and `overlays.py`
  (outside the task) and many tests read `review.UNITS`; the module attribute keeps them working.
