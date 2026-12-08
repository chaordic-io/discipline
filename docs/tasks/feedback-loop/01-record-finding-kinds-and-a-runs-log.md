---
title: Record finding kinds and a runs log
proposal: docs/proposals/feedback-loop.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/workflows/, plugins/discipline/agents/, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/init.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_team.py, plugins/discipline/tests/run_workflow.js, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_tasks.py, .gitattributes] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-08T16:23:19.694Z'
base: a7f44d98b8c087e28307205f3c58d8b0057dfd84
built: '2026-12-08T16:38:16.780Z'
units: [cli, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 1 of docs/proposals/feedback-loop.md (§3 Design, §5 Tests, §Q-a Answers).
- Findings gain `kind`, a short kebab-case slug chosen by the reviewer: add it to the finding schema in
  `workflows/review-loop.js`, carry it through `discipline review record` into `.claude/review/history.jsonl`,
  and add a few suggested kinds to each lens checklist in `agents/` (keep the checklists' numbering).
  Entries without `kind` read as `unknown`; old history stays valid.
- `.claude/review/runs.jsonl`: one line per loop run, fields `run`, `loop` (review|build), `started`,
  `finished`, `agents`, `units` or `tasks`, `repairs`, `flakes`. Written by `discipline review record`
  (review loop) and a new `discipline build record` (called by `workflows/build-loop.js` at the end of a
  run). `discipline init` adds `runs.jsonl` to the `merge=union` lines in `.gitattributes`.
- Tests: kind round trip and the `unknown` default; runs.jsonl written by both commands; a union merge of
  two branches' appends (real git, `test_team.Repo`); the workflow harness passes `kind` and calls
  `build record`.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- The finding schema already used `kind` for defect or question; that moved to `type`, and `kind` is the
  slug (docs/decisions/2026-12-08-a-finding-s-kind-is-a-slug-defect-or-question-moves-to-type.md).
  Old open questions (`kind: "question"`, no `type`) are still read as questions.
- What the runs log records is in docs/SPEC.md §6, "What the loops record". Conventions taken: `run` is
  the loop and its start to the millisecond; times are milliseconds like the history's `at`; `flakes` is
  a list of what flaked, not a count; build `tasks` are the tasks the run started; a review run that
  ends before Record isn't logged; `build plan` gained `now` for the run's start.
- Still needed outside this task's paths: `src/discipline/cli.py`'s help line must name `record` under
  `discipline build` (test_plugin `test_the_help_names_every_subcommand`); `tasks.py`'s
  `REVIEW_APPENDED` should allow `runs.jsonl` like the history; this repository's `.gitattributes`
  needs the new union line; the custom-lens template and CHANGELOG belong to step 6.
