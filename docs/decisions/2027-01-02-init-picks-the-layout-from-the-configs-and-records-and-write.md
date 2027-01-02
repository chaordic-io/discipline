---
title: 'init picks the layout from the configs and records, and writes the old one from the new templates'
date: 2027-01-02
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method, build]        # one or two of the spec's areas, e.g. invoicing
spec: [§5]                   # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_init.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: agents-md-and-discipline-home/03 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task agents-md-and-discipline-home/03: `discipline init` writes the 0.9 layout in a new repository and keeps
writing the pre-0.9 one in a repository already on it (docs/proposals/agents-md-and-discipline-home.md
§3.2, §3.3; never a migration as a side effect). That needs a rule for which layout a repository is on, and
one set of templates for both.

## Decision

- **Which layout:** `init.layout(target)` is the old one when any of the configs `project` or `units`, or
  the review records, is read from its old place (`paths.rel`: `.claude/review/`); otherwise the new one.
  The instruction file doesn't count: a `CLAUDE.md` alone may be a person's own from before discipline.
  `init.install(..., layout_=...)` takes the layout explicitly too (the test repositories of the old
  layout ask for it).
- **One set of templates, named for the new layout:** `AGENTS.template.md` (the rules),
  `CLAUDE.template.md` (the import and the Claude Code section), `discipline-folder/` (the configs). On
  the old layout each text template is written through `init.render`, which rewrites the new places it
  names (`.discipline/project.yaml`, `.discipline/units.yaml`, `.discipline/review/`, `.discipline/build/`)
  to the old ones, and `CLAUDE.md` is the rules followed by the Claude Code section (without the import
  and the paragraph naming `AGENTS.md`). The new layout's files are byte copies of the templates.
- **The ignore and attributes lines:** `GITIGNORE` and `GITATTRIBUTES` stay the old layout's lines, as
  init wrote them before 0.9; `GITIGNORE_NEW` and `GITATTRIBUTES_NEW` are the same lines with the review
  records and the build scratch at their new places, under the same headings.
- **The handover budget:** `handover.budgets(units, root)` gives `CLAUDE.md` 20 lines where `AGENTS.md`
  exists, 200 otherwise; `AGENTS.md` 200.

## Alternatives turned down

- **Old layout whenever a `CLAUDE.md` exists without an `AGENTS.md`:** a person's own `CLAUDE.md` in a
  repository never set up with discipline would put a new setup on the pre-0.9 layout.
- **A second set of templates for the old layout:** two copies of the rules to keep in step (E2).
- **On the old layout, `AGENTS.md` and the importing `CLAUDE.md` anyway** (the instruction file is its own
  location): the repository would be half on each layout, and the old layout's `CLAUDE.md` has always been
  the rules.
- **Writing both layouts' ignore lines in every repository:** harmless to git, but noise in a new
  repository's `.gitignore`, and lines `discipline migrate` would have to recognise twice.
