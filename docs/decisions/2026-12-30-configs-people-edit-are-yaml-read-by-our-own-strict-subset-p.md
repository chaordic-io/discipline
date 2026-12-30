---
title: 'Configs people edit are YAML, read by our own strict subset parser'
date: 2026-12-30
kind: technical              # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['5']                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_yamlconf.py, plugins/discipline/tests/test_config.py, plugins/discipline/tests/test_plugin.py]
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/configs-in-yaml.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Answering project-owned-lenses §Q 1 (2026-12-29), the maintainer said they would prefer YAML for
readability, for the other configs too, unless it had significant drawbacks. The drawbacks were listed
(no YAML parser in Python's standard library, YAML 1.1's implicit typing, keeping comments when the CLI
writes, strict indentation), and the maintainer accepted docs/proposals/configs-in-yaml.md on 2026-12-30
with every recommendation (Q1 to Q5).

## Decision

- **Which files (Q1 (a)):** the configs people edit are YAML: `.agents/profile.yaml`,
  `.claude/review/project.yaml`, `.claude/review/units.yaml` (and, when built, the project's lens file
  and the pipeline files). Machine state stays JSON or JSONL: the ledger, history, runs and trees logs,
  `run.json`, a task's `task.json`, every `--json` output, and the files Claude Code fixes
  (`plugin.json`, `settings.json`). The plugin's lens catalogue is `lenses.yaml`.
- **The subset (Q2 (a)):** read and written by `yamlconf.py`, standard library only: block mappings and
  lists, one-line flow lists of scalars, `|` and `>` blocks, comments, YAML 1.2 core typing (`no`, `on`,
  `NO` stay strings). Anchors, aliases, tags, merge keys, several documents, complex keys and nested flow
  collections are refused with the line number; every document accepted means the same under YAML 1.2.
- **Schemas:** one per file in `config.py`, values never coerced.
- **Writing (Q3 (a)):** a file a person wrote is edited in place by key path, keeping every other byte;
  where that can't be done the command refuses, naming the line.
- **One loader (E2):** `config.load(name)` is the only reader. Until 1.0 the older JSON file is read
  when the YAML one is missing, and `discipline check` warns (Q4 (a)); both present is an error.
  `discipline config migrate [--dry-run]` converts, and `/discipline:upgrade` runs it.
- **Order (Q5 (a)):** built before project-owned-lenses, in 0.9.0.

Spec: docs/SPEC.md §5 ("Config files").

## Alternatives turned down

- **Stay with JSON:** nothing to build, but no comments (one `_comment` key per file at most) and noisy
  to edit by hand; the maintainer prefers YAML.
- **TOML:** `tomllib` exists only from Python 3.11 (the CLI supports 3.10), the standard library has no
  TOML writer, and deep nesting (units, lens rules) reads poorly as tables.
- **Vendoring PyYAML:** large, YAML 1.1 (the Norway problem: `NO` read as false), and a dependency in all
  but name (E6).
- **JSON with comments (JSONC, JSON5):** a small parser would do, but it is still braces and quotes,
  tools disagree on the dialect, and it isn't what the maintainer asked for.
- **Full YAML 1.2 of our own:** a large surface (anchors, tags, complex keys) configs don't need, each a
  way for a file to mean something unexpected.
- **Generated parts in a split file** (the units' lens lists in `units.lenses.yaml`, Q3 (b)) so the CLI
  never writes a file a person edits: two files to read for one config; editing in place was chosen.
- **For Q1:** also converting the state files people sometimes read (`run.json`, `task.json`) (b), or
  only the new files (c). **For Q2:** a smaller subset without text blocks (b), or anchors and aliases
  too (c). **For Q3:** rewriting the whole file canonically, losing comments (c). **For Q4:** JSON read
  only in 0.9.0 (b) or not at all (c). **For Q5:** after project-owned-lenses (b).
