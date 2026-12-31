---
title: 'A new file goes to the unit with most files in its nearest folder, and tasks cover their files, widen their paths and are ordered'
date: 2026-12-31
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1, 6.5]             # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_plugin.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/tasks-cover-their-files.md # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

On 2026-12-30 the build loop stopped twice (runs wf_e821512e-7cf and wf_fe326a16-3d0) because tasks
configs-in-yaml/01 and /02 added files that no review unit covered. The guard kept the builders out of
the units file, so only a person could add them. The same build had two other stops that needed a person:
configs-in-yaml/03 and /04 owned one file with no order between them, and configs-in-yaml/05 broke tests
in modules it didn't own. The maintainer asked for docs/proposals/tasks-cover-their-files.md and answered
its questions on 2026-12-30: Q1 (a), and Q2 (b), which widened the proposal to the two other gaps. They
accepted it the same day.

## Decision

- **Which unit gets a new file (Q1 (a)):** the unit that covers most of the covered files in the
  file's nearest folder that has any, up to its `roots` entry. The CLI asks only on a tie, or when no
  unit is found (`discipline review cover <file> --unit <id>`). `discipline review cover` applies the
  rule, and `discipline tasks built` runs it for the files a task added, before its checks and the gate.
  Builders and repairers may run the command; editing the units file still needs the task to own it.
- **Scope (Q2 (b)):** the proposal also covers the two other gaps:
  - **Widening:** a builder or repairer that can't finish inside the task's paths names the files
    (`needsPaths`). The loop runs `discipline build widen` once per task, under its refusals, and
    builds the task again. Each widening is listed as an assumption for a person to confirm.
  - **Ordering:** two unfinished tasks of one proposal that own the same path must be ordered by
    `depends-on`. `discipline check` reports each unordered pair, and the build loop refuses a
    slicing that leaves one.
- Where it is in the spec: docs/SPEC.md §6.1, "New files and units.yaml", "Which unit covers a new
  file", "Tasks that share a path are ordered" and "Widening a task's paths"; §6.5 for the slicing's
  refusal.

## Alternatives turned down

- **Q1 (b), always ask, with the rule's pick as the suggestion:** the loop would stop whenever a task
  adds a file to a folder with more than one unit.
- **Q1 (c), as (a) plus a unit per folder in units.yaml (`defaults: {folder: unit}`):** one more setting
  to keep up for a choice the rule already gets right in most cases, and a wrong pick is one path to
  move later.
- **Q2 (a), a separate proposal for the slicing gaps:** the maintainer chose to settle all three stops
  of the same build in one proposal.
- **The guard allows any edit of the units file that only adds paths:** the hook would have to work out
  what the file would hold after each edit, and hooks must stay fast and simple. Every builder would
  also need to know the unit layout.
- **The slicer adds the new files' units to each task:** the slicer doesn't know every file a builder
  will make, and tasks that each own the units file would conflict.
- **Always a person:** the behaviour before, which stops the loop for a change the spec already accepts.
- **Widen without asking afterwards:** a task that grows into other tasks' files is a scope change
  people should see, and the assumption costs only a tick.
- **Test impact at slicing (the tests that import each owned module):** it needs an import graph per
  language, which is project-specific, and it still misses docs and links. Widening on request catches
  every kind. Turned down for now.
- **One catch-all unit for new files (`unassigned`):** files would be reviewed under the wrong lenses
  until someone moved them, and a task can't make that move.
