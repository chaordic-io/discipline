---
title: 'The shift-left ladder: ladder in retro --json, the shift-left line, a recurring kind proposed for the next rung'
proposal: docs/proposals/retro-triggers-and-autonomy.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/tests/test_signals.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [retro-triggers-and-autonomy/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.4, §Q-a 5; SPEC §6.1. The shift-left ladder in signals.py: rungs (1) a gate check, (2)
the builder's brief (a `builder` overlay) or a project principle in `.agents/ENGINEERING.md`, (3) the
overlay of the lens that should catch it. Candidates are the kinds in `kinds.repeated` and the events
of `escaped`. `retro --json` gets a `ladder` entry per kind a retro acted on: the rung applied (read
from the proposal that applied it, by a `shift-left: <kind>` line in its design), when, and the findings
of that kind since; a kind that comes back twice after its rung is marked for the next rung up. Upstream
lessons stay drafts for the plugin's maintainers, flagged, never applied. Done: tests with a kind acted
on, the rung read from the proposal, recurrence counted, the next rung proposed after two recurrences
and not after one.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
