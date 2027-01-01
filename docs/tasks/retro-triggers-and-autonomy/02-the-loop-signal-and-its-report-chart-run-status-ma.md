---
title: The loop signal and its report chart; run status marks slow nodes and runs over budget
proposal: docs/proposals/retro-triggers-and-autonomy.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/signals.py, plugins/discipline/tests/test_signals.py, plugins/discipline/src/discipline/report.py, plugins/discipline/tests/test_report.py, plugins/discipline/src/discipline/runstatus.py, plugins/discipline/tests/test_runstatus.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [retro-triggers-and-autonomy/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1, §6.9]           # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.3, §Q-a 6; SPEC §6.1, §6.9. A `loop` signal in signals.py from the runs log: per node
kind, the median and p90 of the earlier and later half of its steps and the change, growing when the
later median is at least 1.25x (as the `gates` signal does); per run, its minutes against its minute
budget where one was set; nudges, idle and ceiling endings and flakes per runner and model. Judged like
every signal (`status`, `minimum`), with a chart in `discipline report` (report.py). During a run,
`run status` (runstatus.py) marks a running node past its kind's p90 as `slow` (not stalled) and a run
whose ETA's upper end passes its minute budget as `over budget`: shown and recorded in the run's
events, never acted on (the idle, ceiling and budget limits act). Done: golden cases from recorded runs
logs for `loop`; `run status` `slow` and `over budget` from scripted events; the report's chart in
test_report.py.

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
