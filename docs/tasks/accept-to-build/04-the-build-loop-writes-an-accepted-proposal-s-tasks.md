---
title: 'The build loop writes an accepted proposal''s tasks'
proposal: docs/proposals/accept-to-build.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/workflows/build-loop.js, plugins/discipline/tests/run_workflow.js, plugins/discipline/src/discipline/build.py, plugins/discipline/hooks/, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_guard.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [accept-to-build/02, accept-to-build/03] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6]                   # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-16T20:56:06.694Z'
base: 9a28bccdf6ffc30cef5c7cc0741bb316a962386c
built: '2026-12-16T21:22:05.103Z'
built-tree: 3623180ca1f6e9fb17bda3d242e48b3fb68ad92d
units: [records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 4 of docs/proposals/accept-to-build.md (§3.3, §3.5; Q-a Q3, Q5, Q6; decision docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md).
- workflows/build-loop.js, phase Plan, after the answers step: when the plan has `toSlice`, for each
  proposal in order run one agent `slice:<proposal>` that follows `discipline doc tasks`. Confine its
  edits to docs/tasks/<name>/ and the proposal's file, as builders are confined (`discipline build
  prepare` writes .claude/build/task.json; add a slice mode, e.g. `build prepare --slice <name>`, with
  those paths, and have the hook honour it).
- After it: tasks written → commit them on their own when agents commit ("Tasks for <name>",
  `Proposal:` trailer, `Verified: none (records only)`; add a `discipline build` subcommand or option
  for a records-only commit rather than raw git in the prompt). Returned (status back to `proposal`,
  `returned` set) → commit the return ("Return <name>: <n> questions", `Proposal:` trailer), log the
  reasons, go on. Neither, or the agent failed → stop the loop with the reason; build nothing of it.
- Then `discipline build plan` again before building. `skipped` proposals are logged once per run.
- The run's record (`build record`) counts the slicing agents.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
tests/test_build_loop.py (tests/run_workflow.js harness): toSlice runs one slicing agent per
proposal and re-plans; the tasks' commit precedes the first build; a return is committed and the loop
goes on; a failed slice stops the loop with nothing built; skipped proposals logged. tests/test_build.py
for the new build subcommand(s) against real git; tests/test_guard.py for the slice confinement.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- Commands: `discipline build prepare --slice <name>` and `discipline build integrate --slice <name>
  [--commit] [--failed]` (options, not a new subcommand; decision
  docs/decisions/2026-12-16-the-loop-s-slicing-is-confined-and-ended-by-prepare-and-inte.md).
- Assumptions reported to the loop: the return's commit also carries `Verified: none (records only)`;
  a refused or failed slicing turns the ready tasks it wrote into drafts; slicing waits while a batch is
  open; changes outside the two paths since the slicing started refuse it.
