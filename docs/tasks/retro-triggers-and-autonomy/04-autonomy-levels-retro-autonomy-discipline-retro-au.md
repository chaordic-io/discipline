---
title: 'Autonomy levels: retro.autonomy, discipline retro autonomy with its decision, the check, autonomy-accepted proposals, loosens, retro changes'
proposal: docs/proposals/retro-triggers-and-autonomy.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/tests/test_signals.py, plugins/discipline/src/discipline/autonomy.py, plugins/discipline/tests/test_autonomy.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py, plugins/discipline/src/discipline/check.py, plugins/discipline/tests/test_check.py, plugins/discipline/src/discipline/proposals.py, plugins/discipline/tests/test_proposals.py, plugins/discipline/src/discipline/cli.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [retro-triggers-and-autonomy/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.5, §Q-a 1-3; SPEC §6.1. Kinds of change (`overlays`, `principles`, `gate`, `settings`,
`pipelines`, `lenses`), levels `suggest` (default) or `auto` in `retro.autonomy` (config.py's schema).
`discipline retro autonomy <kind> auto|suggest --by <person> --reason …` (new module autonomy.py, wired
in cli.py) writes the setting and a decision by people; `discipline check` (check.py) fails a kind at
`auto` without a decision by people naming that kind and level. A retro proposal's items of `auto`
kinds are accepted by the level (`accepted-by: autonomy (<kind>, docs/decisions/<file>)`, proposals.py)
and sliced like any accepted proposal; the rest waits for a person. `auto` never removes or loosens a
check, touches the fixed rules or the plugin, or changes a level: an item marked `loosens: true`, or of
such a kind, fails `discipline check` in an autonomy-accepted proposal. `discipline retro changes
[--kind K] [--json]` lists every method change from proposals, decisions and git (proposed, accepted by
whom or which level, built commits, reverted); setting a kind back to `suggest` is the revoke and lists
that kind's auto-applied changes, undoing none. The `retro` role is refused `retro autonomy` (the guard's
command list and the runner's command nodes; widen to the hook's file if needed). Promotion: after 5
accepted changes of a kind by people, none reverted, over at least two retros, the retro asks in its
questions. Done: tests for the check (auto without a decision fails), the split, a `loosens` item
failing, `retro changes` and the revoke listing against real repositories, the role refused.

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
