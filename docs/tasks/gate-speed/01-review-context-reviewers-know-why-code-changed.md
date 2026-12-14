---
title: 'Review context: reviewers know why code changed'
proposal: docs/proposals/gate-speed.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/trace.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/review-loop.js, plugins/discipline/agents/, plugins/discipline/tests/test_review_context.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/run_workflow.js, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_review_context.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-14T12:00:53.706Z'
base: b8666892526b70f37b02af1d60c321791018fa41
built: '2026-12-14T12:12:52.725Z'
built-tree: 204aa89e8018756ff021632d0b1f2984828b44a6
units: [cli, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 1 of docs/proposals/gate-speed.md (§3.5 Review context, §5 Tests, §Q-a), decision
docs/decisions/2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md. Reviewers must
always know why the code they review changed.
- `discipline review context <unit> [--json]`: for the changes since the unit's last review (its
  last marked tree in trees.jsonl / ledger time): (1) the tasks whose recorded `units` include it and
  that were built since then: id, title, brief, acceptance, proposal (title, path), the assumptions
  listed for that task in docs/assumptions/; (2) for changed files no such task covers: the commits that
  touched the unit's files since it was last marked (message, and the tasks/proposals their `Task:` and
  `Proposal:` trailers name), and uncommitted changes said to be uncommitted with no reason recorded;
  (3) a never-reviewed unit: the proposals whose tasks own its paths. Bounded: 10 most recent tasks or
  commits, briefs cut at 60 lines. Empty output when nothing is known, never an error.
- `workflows/review-loop.js`: the reviewer, skeptic and delta-review prompts include it under "Why this
  changed" (the plan step gathers it per unit); reviewers judge the change against that intent (does
  what the task asked, nothing more) as well as the lenses; don't re-raise listed assumptions; a
  behaviour change no record explains is worth a finding.
- Tests (`tests/test_review_context.py`, real git repos in temp folders via `tests/test_team.py`
  `Repo`): tasks found per unit since last review; a task spanning two units listed in both; commits
  with and without trailers; uncommitted changes; never-reviewed unit; the bounds; the prompt text in the
  workflow (parse test).

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

`discipline review context <unit> [--json]` (`trace.review_context` / `context_markdown`, the command in
`review.py`); `review plan` adds it per selected unit as `why`; `workflows/review-loop.js` puts it under
"Why this changed" in the reviewer, skeptic (and second-opinion) and delta prompts. SPEC §6.2. Technical
decision: docs/decisions/2026-12-14-review-context-is-computed-from-the-records-and-carried-by-t.md.
Tests: plugins/discipline/tests/test_review_context.py (real git repos; the workflow prompts through
tests/run_workflow.js).

Assumptions, reported to the build loop for docs/assumptions/gate-speed.md: a never-reviewed unit also
lists the tasks built into it; a unit's first review doesn't tell reviewers that an unexplained change is
a finding (there is no change to explain).

Left for step 6 (outside this task's paths): README.md's command table must name `context` in the
`discipline review` row (tests.test_plugin `test_the_command_table_names_every_command_and_subcommand`).
