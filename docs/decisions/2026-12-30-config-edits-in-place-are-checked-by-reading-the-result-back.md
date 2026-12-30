---
title: 'Config edits in place are checked by reading the result back, and refuse a value with a comment inside'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['5']                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_yamlconf.py, plugins/discipline/tests/test_lenses.py]
superseded-by:               # set later: the file of the decision that replaced it
from: configs-in-yaml/03     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task configs-in-yaml/03 built `yamlconf.set`, the edit by path that docs/proposals/configs-in-yaml.md §3.4
and Q3 (a) ask for. How it finds a value's lines, and how it makes sure an edit never changes what the
rest of the file means, needed deciding.

## Decision

- **The parser records where things are.** `yamlconf._Parser` notes each key's (or list item's) line and
  columns, the last content line of each value, the lines that hold a comment and the column of the `#`,
  and the text-block lines that start with `#`. `set` uses these. It does not scan the text a second time
  with its own rules. A second reader of the same syntax could disagree with the parser, for example
  about a `#` inside a plain scalar or a quote in `it's`.
- **Read back before returning.** `set` loads its own result and compares it with the old value, with
  only the path changed. The comparison is strict: types match, so `true` is not `1`, and mapping order
  matters. Any difference raises `YamlError` and nothing is written. A rendering bug can then never write
  a file that means something else. A test replaces the renderer with a broken one to prove this.
- **A comment inside the value is refused.** Rewriting the value would drop that comment, so `set`
  refuses and names the comment's line. A text-block line starting with `#` is refused too: it is text,
  but a person may think it is a comment. Setting the value a file already has returns the text
  unchanged, so these forms are refused only when something has to change.
- **Callers that make several edits** (`lenses apply`) first try each edit against the file as it is.
  A refusal then names the line in the person's file, not in a text that an earlier edit has shifted.
  The edits are then applied one after another.
- **Line endings** are kept. CRLF stays CRLF. A file that mixes line endings is refused. The commands
  read and write with `newline=""`.

## Alternatives turned down

- Keeping the comments inside a replaced value, by matching old items to new ones: more code. It also
  guesses which item a comment belongs to, and a wrong guess moves the comment silently.
- Re-dumping the whole file with the comments carried over (`dumps(value, comments)`): the proposal
  rules out rewriting the whole file, and blank lines, quoting styles and trailing comments would be
  lost.
- A separate line scanner in `set` to find comments and value ends: it would be a second implementation
  of the syntax, and it can drift from the parser.

## Conventions taken during the build

- A value is replaced from its key's line to its last content line. Blank lines inside that range go
  with the old value. Blank lines and comments after it stay.
- `set` adds a missing key after the last content line of its mapping, so comments that follow the
  mapping stay below the new key.
- `set` never deletes a key. `lenses apply` sets a unit's `context` that no longer has any lens to `{}`,
  which means the same as having no `context` key.
