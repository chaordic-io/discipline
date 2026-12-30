---
title: 'review cover appends to a unit''s include by a text insert, not by rewriting the list'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review, build]        # one or two of the spec's areas, e.g. invoicing
spec: [6.1, 6.3]             # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_config.py, plugins/discipline/tests/test_review.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: tasks-cover-their-files/01 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

`discipline review cover` (docs/proposals/tasks-cover-their-files.md §3.2, §3.3) appends paths to a
unit's `include` in units.yaml or the older units.json, keeping every other byte of a file a person
edits (docs/proposals/configs-in-yaml.md §3.4).

## Decision

`config.append_in_place(name, edits)` appends items to lists of a config file:
- **YAML, a block list:** one `- <item>` line per item after the list's last line, at its items'
  indentation (positions from yamlconf's parser); the existing items, their quoting and the comments
  among them stay as written. Any other form of list (a flow list, `[]`) goes through `yamlconf.set`,
  which rewrites that value's lines only.
- **JSON:** a small scanner finds each value's span; each item goes after the array's last element,
  separated by the whitespace its elements are separated by (a space for a one-line array).
- Both: the result is read back and must equal the old value with exactly those items appended, else
  ConfigError and nothing is written (docs/decisions/2026-12-30-config-edits-in-place-are-checked-by-reading-the-result-back.md).
  All of one command's edits are written at once.

The command exits 0 when everything was covered, 1 when a file is left without a unit, 2 when it
refuses (nothing written).

## Alternatives turned down

- **`yamlconf.set` with the whole new list:** it writes the list in its canonical form, so a person's
  quoting (`"src/a.py"`) would change, and it refuses a list with a comment among its items; an append
  needs neither.
- **Re-dumping the JSON (`json.dumps`):** it loses the person's layout.
- **A JSON edit by regular expressions:** a string holding `[` or `]` (a `_comment`) would mislead it.

## Conventions taken during the build

- The scanner relies on `json.JSONDecoder.raw_decode` for scalars, after the whole text parsed as JSON.
- yamlconf's parser (`_Parser`) is used from config.py for positions: yamlconf has no public reader of
  them and was outside the task's paths.
