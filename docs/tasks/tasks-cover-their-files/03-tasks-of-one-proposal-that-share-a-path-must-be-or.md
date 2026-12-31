---
title: 'Tasks of one proposal that share a path must be ordered: reported by check, refused at slicing'
proposal: docs/proposals/tasks-cover-their-files.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_tasks.py, plugins/discipline/src/discipline/build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/src/discipline/prompt.py, plugins/discipline/tests/test_prompt.py, plugins/discipline/skills/tasks/SKILL.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [tasks-cover-their-files/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [6.1, 6.5]             # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_tasks.py, plugins/discipline/tests/test_build_loop.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T22:58:07.520Z'
base: cf78ff12f1615956f56e6c2259ae5c8d84e3be02
built: '2026-12-30T23:10:35.493Z'
built-tree: d7a608a637f8824a71a821997006fb613e09ed4b
units: [method, records, review-loop]
blocked-by:
---

## Brief

Build step 3 of docs/proposals/tasks-cover-their-files.md (§3.7; §5 "Overlaps"). The gap it closes:
configs-in-yaml/03 and /04 both owned a test file with no order between them.

- In tasks.py, a function over a list of tasks giving the pairs of unfinished tasks (not done or dropped)
  of the same proposal whose `owns` overlap (a path equal to or under the other's; the existing
  `tasks.overlaps(a, b)` compares two path lists, with `config.alike`), where neither depends on the other,
  directly or through other tasks. The proposal calls it `tasks.overlaps(tasks)`; that name is taken by
  the two-list helper, so give the new one its own name (e.g. `unordered_overlaps`) and report it as a
  convention.
- `discipline check` reports each pair as a problem (through `tasks.problems()`, which check.py already
  shows), naming both tasks, the shared path and the fix (a `depends-on`).
- The slicer's confinement: `build.sliced` (`build integrate --slice`) refuses the slicing while two of its
  tasks overlap unordered, through its existing `refuse` (which holds the ready tasks back as drafts),
  with the reason.
- The slicer prompt (prompt.py, the slicer role) and the tasks guide (skills/tasks/SKILL.md, section 3,
  `--depends-on`) say that tasks of one proposal owning the same path must be ordered. Tasks of different
  proposals are left to the plan, which already keeps overlapping tasks apart.
- This repository's task files must keep passing `discipline check`. If an unfinished pair of another
  proposal is reported, say so in the report rather than editing those tasks.

Rests on SPEC §6.1 (tasks and the plan) and §6.5 (accepting a proposal, the slicing), and
docs/decisions/2026-12-16-the-loop-s-slicing-is-confined-and-ended-by-prepare-and-inte.md.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

- plugins/discipline/tests/test_tasks.py: two unordered tasks owning the same path are reported; one owning
  a parent folder of the other's path is reported; a direct dependency and order through a third task both
  count as order; done and dropped tasks, and tasks of different proposals, are not reported; a config
  file's two names (units.yaml, units.json) count as one path.
- plugins/discipline/tests/test_build_loop.py: a slicing that writes two overlapping unordered tasks is
  refused by `build integrate --slice` and its tasks held back as drafts; ordered, it is accepted.
- plugins/discipline/tests/test_prompt.py: the slicer prompt says overlapping tasks must be ordered.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Convention: the new function is `tasks.unordered_overlaps(tasks, rows)` (the proposal's
  `tasks.overlaps(tasks)` name is taken by the two-list helper, which now rests on `tasks.shared_path`);
  `tasks.overlap_problem` words a pair the same way for `discipline check` and the slicing refusal.
- Assumed: an unordered pair is a failing problem of `discipline check`, not a warning (the proposal says
  "a problem"); a user repository with such a pair fails the gate after upgrading until a `depends-on`
  orders it, which needs a CHANGELOG migration note (CHANGELOG.md is outside this task's paths).
- Assumed: "done" is `is_done` (built and reviewed); a built task whose review is pending, a draft and a
  building task are unfinished. A dropped task still orders the tasks it sits between.
- Assumed: the shared path named is the narrower of the two (`src/billing/x.py` when the other owns `src/`).
- This repository's task files pass `discipline check`: no unordered pair is reported.
- Not changed (outside the task's paths): skills/working/SKILL.md still says to link a dependency "only
  where a task builds on another's code"; the tasks guide now adds the ordering rule.
