---
title: 'proposals accept edits the front matter line by line, keeping comments and every other byte'
date: 2026-12-16
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.5]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_proposals.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: accept-to-build/01     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task accept-to-build/01: `discipline proposals accept` must change `status`, `accepted-by`, `accepted`
and `returned` and keep the rest of the proposal byte for byte (docs/proposals/accept-to-build.md §3.1).
`frontmatter.update_fields` rewrites the whole block through `frontmatter.dump`, which drops the
comments of every field it isn't given, and proposals carry comments (`status: proposal  # proposal |
accepted | ...`, a person's own notes).

## Decision

`proposals.edit_front_matter` edits the block line by line: a changed field's line gets the new value
(written as `frontmatter.dump` writes it, so quoting is the same) with its trailing comment kept at the
same column, the block-list items under a changed or removed field go with it, a new field goes after
a named anchor (`accepted-by` and `accepted` after `date`), and every other line and the body are kept.
Where the comment starts is found by reading the line back through `frontmatter`'s own parser, so
quoting follows it exactly.

## Alternatives turned down

- `frontmatter.update_fields` with a comments map: keeps only the comments the command knows, and
  reorders nothing but rewrites every line; a person's comment would be lost.
- A general comment-preserving writer in `frontmatter.py`: outside this task's paths, and only
  `proposals accept` needs it now; it can move there when a second user appears.
