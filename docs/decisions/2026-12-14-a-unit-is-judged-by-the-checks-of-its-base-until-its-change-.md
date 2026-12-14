---
title: A unit is judged by the checks of its base until its change is reviewed under them
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review, build]        # one or two of the spec's areas, e.g. invoicing
spec: [6.3]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_checks_from_base.py]
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/10          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 10 of docs/proposals/gate-speed.md (§3.8): "If a change can modify the check that judges it,
the check is broken" (Osmani, 2026). The review configuration and gate commands that judge a task are to
be read from its base; outside a task from the tree the unit was last reviewed at; for a never-reviewed
unit from HEAD. Taken literally, a unit whose checks changed but whose code didn't would never be
reviewed again: its base's lenses are all current, so nothing is planned, nothing is marked, and the
base never moves (a lens a person adds to units.json would never run).

## Decision

- A unit's checks base is the base of the unfinished task (building, or built and not reviewed) that
  started first among those covering it; else its latest tree in `trees.jsonl`; else HEAD.
- The base applies while the unit has a (unit, lens) pair not yet reviewed under the base's lenses and
  lens context; once all are, the working tree's checks apply. A lens a change adds is then due ("never")
  and reviewed in full; a lens it drops was still applied to its own change.
- `review plan` saves each unit's base, lenses and lens context in `run.json`; `mark`, `diff`,
  `touched`, `checklist --unit` and `specifics --unit` use the saved ones while the run is in progress,
  so a fixer's change between plan and mark can't switch a unit's checks mid-run.
- `tasks built` reads the gate commands of the task's base through `tasks.checks_from(tree)`, a context
  manager over `tasks.project()`, which `gate.py` already calls for `gate` and `affectedGate`: the gate
  runner is unchanged.
- `discipline review specifics` prints `.agents/review-context.md` from the base, because reviewers
  can't be told to read a file from an older tree reliably.

## Alternatives turned down

- The base always, without the switch to the working tree once reviewed: deadlocks a unit whose only
  change is to its checks, and a task that adds a lens would never be done.
- Requiring every lens of the working tree's units.json for a task to be done, with the base's: same
  deadlock.
- Passing the gate command into `gate.gate_run` as a parameter: cleaner, but `gate.py` was outside the
  task's paths; the context manager keeps the override in one place and can be replaced by a parameter
  later without changing behaviour.
- Telling reviewers to `git show <tree>:.agents/review-context.md`: a raw tree id in prompts, and nothing
  a test could pin; a command is.
- Reading the base in `build commit` too (the earliest task's base): turned down for now, as the brief
  names verification and review only and the commit's gate is the gate the committed tree carries; listed
  as an assumption (docs/assumptions/gate-speed.md).

## Conventions taken during the build

- Configuration files absent at the base (units.json, the profile, project.json) mean the working
  tree's; a `gate` absent at the base too; `affectedGate` and `smoke` absent there are absent. Overlays,
  the review context and project checklists absent at the base add nothing.
- `checksEdited` for a unit counts only its own entry in units.json and the checklists and overlays of
  its lenses; paths only added to units.json for coverage are no edit.
