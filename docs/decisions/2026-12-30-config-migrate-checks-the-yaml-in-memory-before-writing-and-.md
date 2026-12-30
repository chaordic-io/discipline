---
title: 'config migrate checks the YAML in memory before writing, and reads template comments from yamlconf''s parser'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [config]               # one or two of the spec's areas, e.g. invoicing
spec: ['5']                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_config.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: configs-in-yaml/04     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `discipline config migrate` (task configs-in-yaml/04, docs/proposals/configs-in-yaml.md §3.5):
how to check that the YAML holds the JSON's value without ever leaving both files (two sources of truth),
and how to read the per-key comments of the plugin's YAML templates.

## Decision

- The JSON file is checked against its schema first (so a schema error names the JSON file the person
  has), then the YAML text is built and loaded in memory, schema included, and compared with the JSON's
  value without its `_comment` keys. Only then is the YAML file written; it is read back from disk and
  compared again (removed if it differs), and only then is the JSON file deleted. A config that fails any
  step keeps its JSON file and nothing is written for it.
- "git still has it" is said only when HEAD has the JSON file byte for byte; otherwise the line says git
  doesn't have it.
- The templates' per-key comments are read with `yamlconf`'s parser (`_Parser.keys`, the position of each
  key): the comment lines directly above a key, at its indentation, with no blank line between. Keys
  inside lists are left out (a project's list items are not the template's).
- The output is laid out as the templates are: a blank line after the comment at the top, and between
  top-level keys when any has a comment. A top-level `_comment` string is wrapped to 100 columns.

## Alternatives turned down

- Write the YAML file first, then load it with `config.load`: `load` refuses while the JSON file is still
  there (both files), and a failure would leave two files behind.
- A public "comments by key" function in `yamlconf.py`: cleaner, but outside this task's paths; the
  private access is in one function (`config.template_comments`) and tested.
- Scanning the template's lines with `loads_with_lines`: its line for a nested mapping is the first line
  of the nested block, not the key's, so comments before mapping keys would be missed.
- Carrying the templates' top-of-file comment into migrated files: the brief gives that place to the
  file's own `_comment`.
