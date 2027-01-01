---
title: 'discipline run watch: the watcher loop, optional budgets with a warning, one run per branch, --stop, state, run status listing watchers, the guard refusing it'
proposal: docs/proposals/start-on-acceptance.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/watch.py, plugins/discipline/src/discipline/run.py, plugins/discipline/src/discipline/runstatus.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/hooks/readonly_guard.py, plugins/discipline/tests/test_watch.py, plugins/discipline/tests/test_run_cli.py, plugins/discipline/tests/test_runstatus.py, plugins/discipline/tests/test_guard.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [retro-triggers-and-autonomy/06, node-worktrees-and-delivery/08] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.1, §Q-a 1, 2 and 6. A new `watch.py` and `discipline run watch [--target B] [--every
MINUTES] [--fetch] [--proposal P …] [--budget steps=,minutes=,usd=] [--daily usd=X] [--stop-at PCT]`: a
foreground loop a person starts; it never daemonises itself and nothing installs it. Every `--every`
minutes (default 5) it reads the target's head (after `git fetch` with `--fetch`); on a new head it runs
the build plan at that commit, and when the plan has work (`toSlice`, ready tasks, tasks pending review
or approval, answered assumptions; §Q-a 1: any commit after which the plan has work) and no live build
run targets the branch, it starts `discipline run build` detached with its budget, `--target` and
`--proposal`, and logs the run id. One run per branch. A run that ended with exit 3 (work left) is not
restarted on the same head; a run that failed (exit 1) stops the watcher with the reason.
**Budgets are optional (§Q-a 2):** the per-run `--budget usd=` and `--daily usd=` may be left out; when
neither is given, `run watch` prints a warning at start (it spends unattended, bounded only by the
subscription's limits) and runs. `--daily` stops the watcher once the runs it started that day have
spent X (from the run records). State in `.discipline/watch/<branch>.json` (pid, started, runs, spent
today): a second watcher on the same branch is refused, `run watch --stop [B]` ends it (TERM; the run it
started goes on), Ctrl-C the same. `run status` lists live watchers. The read-only guard
(`hooks/readonly_guard.py`, which already refuses `discipline run build|review|…` to guarded roles)
refuses `run watch` too. SPEC §6.9 gets the command. No CI job (§Q-a 3).
Done: tests against real git repositories in temporary folders (`test_watch.py`) with the fake runner:
starts a run on a new commit with work, not without work, not twice on one head after exit 3, stops on
exit 1, the daily cap, the warning with no budget and none with one, a second watcher refused, `--stop`;
`run status` listing a watcher; the guard refusing `run watch`.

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
