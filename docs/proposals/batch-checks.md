---
title: Checks sized to the change inside a batch - a task threshold, paths that always or never count, tuned by retro
status: proposal             # proposal | accepted | building | built | dropped
date: 2026-12-17
accepted-by:                 # who accepted it (names or roles); set by `discipline proposals accept`
accepted:                    # the date it was accepted
area: [gate, build]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer (2026-12-17) asked how to keep "everything gets checked" while being pragmatic about work
in progress, so that a batch of many small changes doesn't run a long gate after each one: below a
size threshold (1000 changed lines by default, configurable) a task in an open batch runs only the tests
for its change, the full gate runs when the batch closes or its tasks pile up past a second limit (3000
lines), and changes to files no check reads, such as most markdown, never start the gate. The
repository's own statistics should tune these limits, through the retro, as the numbers in this
conversation did.

## Summary

- **The invariant stays:** every commit passes the full gate on exactly what it commits (decision
  2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate). What runs between a batch's tasks
  only finds a breakage early, while it is clear which task caused it.
- **A task threshold** (`build.batch.taskLines`, default 1000 changed lines): a task in an open batch
  under it is checked with the affected gate, or, without one, not until the batch closes; a task over
  it gets the full gate at once (cached when unchanged).
- **A batch cap on by default** (`build.batch.lines`, today unlimited): 3000 changed lines close a batch,
  bounding how much code waits for the full gate.
- **Batching without an affected gate.** Today a batch is one task unless the project has an
  `affectedGate`; with the threshold, small tasks may wait for the batch's full gate instead.
- **Paths that never count** (`gate.ignore`, globs, empty by default; bootstrap offers `**/*.md` when no
  check reads it): left out of the gate cache's code tree, of the files the affected gate gets and of
  the line counts. A change only there starts no check.
- **Paths that always count** (`gate.always`, globs; bootstrap fills them for the stack: dependency
  manifests, lockfiles, the gate's and CI's configuration, migrations): a task touching one gets the full
  gate whatever its size.
- **Retro tunes the limits** from the repository's own records (task sizes, gate times, first-time
  quality, failures at the batch close by how each task was checked), with a minimum sample and one
  change at a time; you accept each change.
- **Effort:** five tasks, about 2.5 hours of build-loop time.

## Assumptions

- The threshold counts changed lines of code (added plus removed) outside the records, `gate.ignore` and
  `globalExclude` (generated files), tests included, as `build.batch.lines` does today. (§Q 1)
- A task's merged work from a parallel worktree (`build.concurrency` > 1) counts as over the threshold:
  the merge can break what neither task's tests cover. *(convention)*
- Without an `affectedGate`, a small task gets no recorded check until the batch closes; its builder
  still runs its own tests, as the brief tells it to. (§Q 4)

## Purpose fit

SPEC §0: agents work unattended for long stretches and their output can be trusted. The gate is the
largest fixed cost per task here (about four minutes against about 30 for building it); a threshold makes
long runs of small tasks cheaper without weakening what a commit guarantees. Tuning from the project's
own records is the feedback loop of §0 applied to the method's own settings.

## 1. Current state

- `build.batch` {tasks, lines} (`src/discipline/build.py:193` `batch_limits`): without an
  `affectedGate`, a batch is one task whatever the setting; `lines` has no default limit.
- In a batch every task is verified with `discipline tasks built --affected`, whatever its size
  (`workflows/build-loop.js:625`); the batch's commit runs the full gate (`discipline build commit`).
- The gate cache keys a pass by the code tree outside the records (`src/discipline/gate.py:60`
  `CODE_RECORDS`: `docs/`, `.agents/`, `.claude/review/`, `.claude/build/`); any other file, markdown
  included, is code (`tests/test_gate_cache.py:255`). The same paths are left out of the affected gate's
  files (`gate.py:220`).
- Deleted files already send the affected gate to the full gate (decision
  2026-12-14-the-affected-gate-gets-code-files-only-deletions-run-the-ful).
- `discipline report` shows first-time quality per batch size and the minutes per run; the retro
  (`/discipline:retro`) proposes changes to overlays, lenses, the gate and the review context, not to
  `build` settings.
- This repository got an `affectedGate` on 2026-12-17 (decision
  2026-12-17-this-repository-s-affected-gate-chooses-tests-from-the-impor), so batches of 3 run here now.

## 2. Requirements and sources

- The numbers behind the defaults, from this repository's 25 build-loop tasks (lines changed outside
  the records, tests included): 25th percentile 433, median 684, 75th 878, 90th 1195, largest 2947. At
  1000, about 80% of tasks take the cheap check.
- The full gate here: about 230 seconds of tests; the slowest modules `test_build` (67 s) and
  `test_tasks` (45 s).

## 3. Design

### 3.1 How a task in an open batch is checked

`discipline tasks built --batch` (replacing the loop's `--affected` in batches) picks the check, and
records it on the task and in its `runs.jsonl` line (`check: none | affected | full | deferred`):

| The task's changed files | Checked with |
|---|---|
| only `gate.ignore` paths (or records) | nothing (`none`) |
| any `gate.always` path, a deletion, merged worktree work, or more than `taskLines` lines | the full gate (`full`; cached when the code passed already) |
| otherwise, with an `affectedGate` | the affected gate (`affected`) |
| otherwise, without one | nothing until the batch closes (`deferred`) |

The acceptance-test and tests-with-code checks of `tasks built` run in every case: they cost nothing.
`--strict` and `--affected` keep their meaning outside batches.

### 3.2 The batch

- `batch_limits` no longer needs an `affectedGate` for more than one task.
- `build.batch.lines` defaults to 3000; `null` or `0` is no limit. A batch closes on the first of: a task
  standing alone, N tasks, the line cap, nothing more ready, the usage limit (unchanged order).
- At the close, the full gate, then one commit, as today. A failing close gives the batch repair the list
  of tasks checked `affected` or `deferred`, with the files each changed, to look at first.
- `Verified:` stays `gate` for the commit (it passed the full gate); the tasks' own `check` values are in
  the runs log, and `discipline trace` shows them.
- An interrupted batch (a crash, the usage limit) leaves built tasks with `deferred` or `affected`
  checks; `discipline tasks list` and the session start say so, and the next commit runs the full gate
  first, as now.

### 3.3 Paths that never or always count

- `gate.ignore` and `gate.always` in `.claude/review/project.json`, lists of globs (the units' glob
  syntax). `discipline check` reports a value that isn't a list of strings, and a path in both.
- `gate.ignore` is added to `CODE_RECORDS` for the cache key, the affected gate's files and the line
  counts. It is meant for paths no check reads: a repository whose tests read its README (this one)
  leaves it out. *(convention: documented in the setting's comment and the gate section of the README)*
- Bootstrap asks once, with the stack: it offers `**/*.md` for `gate.ignore` (minus the skills or docs
  the gate checks), and the stack's manifests, lockfiles, CI and gate configuration and migrations for
  `gate.always` (from `/discipline:stack`'s capability checklist).
- Commits made by hand outside the build loop are unaffected: the full gate, cached as today.

### 3.4 Retro tunes the limits

- New signals (`discipline retro --json`, `discipline report`): task sizes (percentiles), full and
  affected gate times, and for each batch close whether it failed, with how each task in it was checked.
- `/discipline:retro` may propose changes to `build.batch` (tasks, lines, taskLines), `build.concurrency`
  and the two path lists, each with the numbers behind it, only when there are at least 20 built tasks or
  10 batches since the setting last changed, and at most one such setting per retro. The next retro
  compares before and after and proposes reverting a change that made first-time quality worse.
- Examples it would write: "84% of tasks are under 1000 lines and none of those failed at a batch
  close: keep it"; "README edits are a third of all gate runs and no test reads README: add it to
  `gate.ignore`"; "the full gate takes 20 s: set `taskLines` to 0".

## 4. Options considered

- **The full gate after every task** (today without an `affectedGate`): simple, and slow for many small
  tasks; kept as `taskLines: 0`.
- **The affected gate for every task whatever its size** (today with one): a large task's breakage then
  shows only at the close, with more to search. Turned down for large tasks.
- **No checks inside a batch at all:** cheapest, but a breakage in the first task is found only after
  the last, and the repair can't tell which task caused it.
- **Per-task commits with the full gate on the batch head only:** turned down before (decision
  2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate); not reopened.
- **Ignoring all markdown by default:** wrong where the gate reads markdown (this repository pins the
  README's claims in tests; docs sites build from it). Offered by bootstrap, not assumed.
- **Retro changing the settings itself:** turned down for now; the settings bound how much unchecked
  code can pile up, so a person accepts each change (a standing permission can follow later).

## 5. Tests and verification

- The check choice over each row of §3.1, against real git repositories (`tests/test_team.py` `Repo`),
  including a deletion, a merged worktree, a task exactly at the threshold, and only-ignored changes.
- `batch_limits` without an affected gate; the 3000 default; `null` and `0`.
- `gate.ignore` leaves the cache key and the affected files unchanged; `gate.always` forces `full`;
  `discipline check` refuses bad values and overlaps.
- The build loop (`tests/run_workflow.js`): a batch of a small and a large task records `affected`/`full`
  and commits once; a failing close names the partly checked tasks to the repair.
- The retro signals over seeded runs; the minimum sample and one-setting rules in the skill pinned by a
  test of its text.
- README, SPEC, CHANGELOG claims pinned to the code.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Settings: `build.batch.taskLines`, the `lines` default, `gate.ignore`, `gate.always`; `discipline check`; the template; `gate.ignore` in the cache key, affected files and line counts | 30 min |
| 2 | The check choice: `tasks built --batch`, recorded `check`; batches without an affected gate | 30 min |
| 3 | The build loop: `--batch` in batches, the repair told the partly checked tasks, interrupted batches shown by `tasks list` and the session start | 30 min |
| 4 | Retro: the signals, the report, the skill's rules for proposing settings | 30 min |
| 5 | Docs: SPEC (gate, batches, retro), README, bootstrap's question, CHANGELOG with migration | 30 min |

## Q. Questions for the user

1. **The task threshold's default.** Options: (a) 1000 changed lines, tests included *(recommended: about
   80% of this repository's tasks)*, (b) 500, (c) code lines only, tests left out.
2. **The batch cap's default.** Options: (a) 3000 lines *(recommended)*, (b) no limit, as today (the
   task count alone bounds a batch).
3. **The default batch size for new repositories.** Options: (a) stays 1, bootstrap offers 3, retro
   proposes raising it from the evidence *(recommended: a batch is one commit, which changes what users
   see in their history)*, (b) 3 for everyone.
4. **Without an `affectedGate`, small tasks wait for the batch's full gate.** Options: (a) yes, recorded
   as `deferred` *(recommended)*, (b) the full gate after every task, as today (batching stays off
   without an affected gate).
5. **Retro proposes settings changes; a person accepts them.** Options: (a) yes, with at least 20 tasks or
   10 batches of evidence and one setting at a time *(recommended)*, (b) retro applies them itself.

## Q-a. Answers

- Q1: (a) 1000 changed lines, tests included.
- Q2: (a) a 3000-line cap per batch.
- Q3: (a) the default batch size stays 1; bootstrap offers 3; retro proposes raising it from the evidence.
- Q4: (a) without an `affectedGate`, small tasks wait for the batch's full gate, recorded as `deferred`.
- Q5: (a) retro proposes settings changes (at least 20 tasks or 10 batches of evidence, one setting at a time); a person accepts them.
- Answered by maintainer, 2026-12-28.

## Built
