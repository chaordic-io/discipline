---
title: The Fixes trailer and the escaped-defect signal in retro and report
proposal: docs/proposals/harness-independence.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/trace.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/signals.py, plugins/discipline/src/discipline/report.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/skills/, plugins/discipline/tests/test_trace.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_report.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_plugin.py, README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_signals.py, plugins/discipline/tests/test_trace.py, plugins/discipline/tests/test_report.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-29T12:39:10.911Z'
base: 57d8b07e80bc900e1b4837b31da5c213c0db10dc
built: '2026-12-29T13:06:59.503Z'
built-tree: dfd7e8a7d6afa41f0071cdecbc7ec270e460a14a
units: [cli, feedback, method, records]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 4 of docs/proposals/harness-independence.md (§3.12 "New signals", escaped defects;
docs/SPEC.md §6.1, `discipline retro` and `discipline report`). Today rework is measured by blame
(`signals.rework_events`, `plugins/discipline/src/discipline/signals.py`): commits without a `Task:`
trailer that change lines a task's commit wrote. Nothing marks a commit as a fix, or counts defects
that got past review.
- **The trailer:** `Fixes: <commit | task id>` (one or more, comma-separated like `Task:`). Read by
  `trace.log` beside `Task:`, `Proposal:` and `Verified:` (the one reading of trailers), and shown by
  `discipline trace` per commit. Parsing tolerates case and spaces; a value that is neither a commit
  (abbreviated or full, resolving in the repository) nor a task id is kept but flagged as unresolved.
- **Who writes it:** `discipline build commit` adds it for a fix task: a task created from an answered
  assumption or review question that asks for a change (`from:` in its front matter), or one whose
  front matter names what it fixes (a `fixes:` field, optional; add it to the task format in
  `tasks.py` if you need it, backward compatible). The working skill
  (`plugins/discipline/skills/working/SKILL.md`) tells agents and people to add it to a fix they commit
  by hand; the bootstrap templates follow where they describe trailers. Say which tasks count as fix
  tasks in Built, as an assumption if the spec doesn't settle it.
- **The signal:** `discipline retro` gets `escaped`: (a) a fix (a commit with `Fixes:`, or a fix task's
  commit) whose changed lines blame to commits that were reviewed (a commit carrying `Verified:` naming
  `review`, or a task commit whose units the ledger shows reviewed), and (b) a review finding in code
  the same lens passed before (from `.claude/review/history.jsonl` and the ledger: the unit and lens
  had been marked reviewed on a tree that already held the lines the finding points at; use what the
  records hold and say where they can't tell). Each event names the fix, the commit it escaped from,
  the lens where known, and the days between. Judged like the other signals (`judged`, `MINIMUM`), with
  `--json`; `discipline report` draws it.
- Update docs/SPEC.md §6.1 (the trailer, the signal) in this change.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
- `tests/test_trace.py`: parsing the trailer (case, spaces, several values, a commit, a task id, an
  unresolved value, none) and `discipline trace` showing it, against a real temporary git repository
  (`tests/test_team.py` `Repo`), never this one.
- `tests/test_build.py`: `build commit` writes `Fixes:` for a fix task and not for another, in a real
  temporary repository; `tests/test_build_loop.py` if the workflow passes anything new.
- `tests/test_signals.py`: escaped events over real temporary repositories with seeded history: a fix
  of reviewed lines counts, a fix of unreviewed lines doesn't, a fix of lines from outside the window
  doesn't, a finding in code the lens passed before counts and one in newly changed code doesn't; too
  little history says so. `tests/test_report.py`: the report shows the signal and renders without it.
- `tests/test_plugin.py` if a skill now names the trailer (claims pinned to the code).

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
