---
title: 'discipline retro due: the trigger, the next threshold in the retro proposal''s front matter, self-sizing'
proposal: docs/proposals/retro-triggers-and-autonomy.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/tests/test_signals.py, plugins/discipline/src/discipline/cli.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [agents-md-and-discipline-home/06] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.1 (the `retro due` part), §3.2, §Q-a 4 (and 7 for the trigger's role); SPEC §6.1. Add
`discipline retro due [--json]` (in signals.py, the `retro` command's module, with its help line in
cli.py): since the last retro (the newest `docs/proposals/retro-*.md`, by its commit; `/discipline:retro`
by hand counts), count the tasks built and the changed lines of code, with records (`docs/`,
`.agents/`, the review records) left out as the `rework` signal does, against the threshold; print `due`
or `not due` with the numbers, exit 0 either way; at most once a day, never twice on the same records.
The threshold is read from the last retro proposal's front matter, `next-retro: {tasks, lines}`, else
the start values 10 tasks / 2,000 lines. Self-sizing (a function the retro uses when it writes its
proposal): thin data (half or more of the signals `little` or `none`) doubles it, half or more of the
previous retro's changes accepted halves it, otherwise it stays; bounded 5 tasks / 1,000 lines to 80
tasks / 16,000 lines. Done: `retro due` against real temporary git repositories (`tests/test_team.py`
`Repo`): the threshold read back, tasks and lines counted since the last retro's commit, records aside,
the once-a-day rule; property tests of the sizing rule (doubling and halving stay within the bounds,
thin data never shrinks it).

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
