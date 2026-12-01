---
title: Build workflow and build-time verification
status: built             # proposal | accepted | building | built | dropped
date: 2026-12-01
area: [method, build]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. Discussed with the maintainer
> throughout 2026-12-01; accepted the same day.

## Request (verbatim)

"I'd like to have build workflow and traceability." Then: "So can we do 1-2? I think we already
discussed quite thoroughly what they are? Build 1-2, _that_ is the 0.6.0 release." (maintainer,
2026-12-01)

## Summary

- **Build-time verification:** `discipline tasks built` runs the project's gate and refuses on a failure;
  acceptance tests that name a file must exist and have changed; a change to code without a change to a
  test is refused unless the task waives it with a reason; the brief gets a Tests section.
- **The build workflow** (`/discipline:build-loop`): plans with `discipline tasks plan`, builds each task
  with a builder agent (`discipline:builder`), whose hook keeps its edits inside the task's paths,
  verifies with `tasks built`, lists the builder's assumptions, runs the review loop over what was
  built, and commits when the commit policy lets agents commit. It repeats until nothing is ready, a
  usage limit stops it, or its task limit is reached.
- **Parallel builds** run in git worktrees, one per task, integrated one at a time as patches.
- **The review loop claims its units** while it runs, so no builder starts on them.

## Purpose fit

"Agents work unattended for days on accepted proposals without drift" (`docs/SPEC.md` §0): the
workflow is the unattended part, and the verification keeps "done" honest at each step.

## 3. Design

- **Settings** in `.claude/review/project.json` *(convention)*: `gate` must be a runnable command;
  `testGlobs` (which files are tests; generic defaults); `build` = `{ "concurrency": 1, "maxTasks": 8 }`;
  `commits` = `{ "by": "user" | "agent", "granularity": "task" | "proposal", "since": "<date>" }`
  (shared with traceability).
- **`discipline build`**: `prepare <id> [--worktree]` (starts the task, writes `.claude/build/task.json`
  for the guard; in worktree mode, a detached worktree of HEAD, which requires a clean tree),
  `integrate <id>` (applies a worktree's changes as a patch to the main tree, then removes it),
  `commit <id> ...` (runs the gate, then commits with `Task:` and `Proposal:` trailers), `cleanup`.
- **The builder's assumptions** are returned to the workflow, which lists them in the main tree
  (`discipline assumptions add --json`), so parallel builders never race on a checklist's numbers. A
  blocking question is found before any edit and returned with nothing built.
- **The guard** reads `.claude/build/task.json` above the file being edited: a builder may edit the
  task's `owns` and `docs/`; anything else is denied. `tasks built --strict` (which the workflow uses)
  refuses files changed outside them, which covers writes through Bash.
- **The review run's claim**: `review plan` records the run as active in `run.json`; `review mark`
  closes it; `tasks plan` treats the units of an active run (younger than three hours) as owned.

## 4. Options considered

- **Builders commit in their worktrees, branches merged:** turned down; it would force agent commits on
  projects where the user commits. Patches work under every commit policy.
- **The builder adds its assumptions itself:** fine in sequence, but parallel builders would number
  items in the same checklist concurrently.

## 5. Tests and verification

Real temporary repositories for `tasks built`, `build prepare/integrate/commit` and the claim; the
guard's decisions; the workflow end to end with scripted agents (`tests/run_workflow.js`).

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Build-time verification in `tasks built`; `testGlobs`; the brief's Tests section | 0.5 day |
| 2 | The review run claims its units | 0.25 day |
| 3 | `discipline:builder` and its guard | 0.5 day |
| 4 | `discipline build` prepare, integrate, commit, cleanup; `assumptions add --json` | 0.5 day |
| 5 | `workflows/build-loop.js` | 1 day |

## Q. Questions for the user

None open: discussed and settled in conversation on 2026-12-01.

## Built
