---
title: 'Run worktrees and branches, worktreeSetup, claims and locks in git''s common directory, the gate cache moved there, delivery by merge under a lock'
proposal: docs/proposals/dag-runner.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/worktrees.py, plugins/discipline/tests/test_worktrees.py, plugins/discipline/src/discipline/gate.py, plugins/discipline/src/discipline/review.py, plugins/discipline/tests/test_gate_cache.py, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/tests/test_build.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_config.py, plugins/discipline/skills/bootstrap/reference/review-loop.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [dag-runner/01, dag-runner/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
alone: yes                   # yes: committed in a batch of its own (migrations, shared configuration, the gate)
spec: [6.1, 6.8]             # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_gate_cache.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-31T03:55:43.912Z'
base: 3c3e8beeda1ccea1a41664722d655d4f4a3b8842
built: '2026-12-31T04:28:09.740Z'
built-tree: ac95fb1fe3cac98260db921191eda99104485986
units: [method, records, review-loop]
blocked-by:
---

## Brief

Build step 6 of docs/proposals/dag-runner.md (§3.6 "Run worktrees, claims and delivery"; §2 "git"; §Q-a 2
and 4; decision docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md):
what lets several runs go at once. Committed alone: it moves the gate cache, which the gate reads. It
depends on task 04 only because both change `config.py`.

- **`src/discipline/worktrees.py`:** a run's branch `discipline/run/<run>` from the target's head, checked
  out in `.discipline/worktrees/<run>/` of the primary worktree; the project's `worktreeSetup` command run
  there first when set (a new optional string in the project settings, `config.py`; a failing setup stops
  the run with its output); task worktrees made from the run's worktree when `build.concurrency` > 1
  (reuse what `build prepare --worktree` does). After the last delivery a run's worktree and branch are
  removed; when not delivered they are kept, with the reason.
- **Claims** in `<git common dir>/discipline/claims/` (`git rev-parse --git-common-dir`, shared by every
  worktree): one file per claimed task, unit and owned-path lock, naming its run and process (pid and its
  start time), created atomically (`O_CREAT|O_EXCL`). `build plan` and `review plan` leave out what another
  live run claimed (`build.py`, `review.py`; unchanged behaviour when there are no claims). A claim lapses
  when its process is gone, checked by pid and start time so a reused pid doesn't keep it. Released when
  the run finishes or stops.
- **The gate cache** moves to `<git common dir>/discipline/gate.jsonl`, so a pass counts in every
  worktree. For one release the old `.claude/review/gate.jsonl` is read when the new one is missing, and
  never written. Update every place that names or exempts the old path (`gate.py`, `review.py`'s
  `GATE_CACHE`, `build.py`, `tasks.py`'s help text and its exemption, `skills/bootstrap/reference/review-loop.md`);
  keep the old line in `init.GITIGNORE`, as the old file may still exist.
- **Delivery by merge**, under a delivery lock in the common directory (one delivery at a time across
  runs): when the target hasn't moved, fast-forward it to the run's commit; when it has, merge the target
  into a temporary worktree at the run's commit, run the full gate on exactly that tree, commit the merge
  with a `Verified:` line worked out from the records as `build commit` does (decision
  docs/decisions/2026-12-14-the-verified-line-is-worked-out-from-the-records-never-from-.md), then
  fast-forward the target to it. A target checked out in a worktree is fast-forwarded with `git merge
  --ff-only` there, which keeps a person's uncommitted changes that don't conflict; when git refuses, the
  delivery waits (recorded, for `run deliver`, task 09). A conflicting merge, or one whose gate fails, stops
  delivery for that run, never touches the target, and says what conflicted. Never push, never force.
  Rebase, squash and pull requests are phase 5.

Verify, and record under Built (proposal §2, **(verify)**): that `git merge --ff-only` in a worktree with
uncommitted changes behaves as stated; the tests below pin it.

All paths under `src/`, `tests/` and `skills/` are in `plugins/discipline/`. Standard library only, Python
3.10+, no third-party test libraries. Read the proposal's §3 in full before starting; the decision above
and the boundary in docs/SPEC.md §6.8 (discipline calls no model API and runs no tool loop) hold for every
task of this proposal. Spec: describe what this task builds in docs/SPEC.md §6.9 "The DAG runner" (create
the section after §6.8 if it is not there yet, one sub-heading per piece, marked as phase 2 in progress),
and correct §6.1 where it names the gate cache's place; task 12 makes §6.9 whole. The JS workflows stay the
default: change nothing in `workflows/`.

Done: the tests below pass and the full gate is green (this task touches the gate cache).

## Tests

All against real temporary git repositories (`tests/test_team.py` `Repo`), never this one (E5).
- `tests/test_worktrees.py` (acceptance): a run's worktree and branch; `worktreeSetup` run, and failing;
  **two runs claiming from one queue** never take the same task or unit; a crashed run's claims lapse (a
  dead pid, and a reused pid with another start time); fast-forward delivery; a moved target with a clean
  merge (the merge commit carries `Verified:`, the gate ran on its tree), with a conflicting one and with
  one whose gate fails (the target unchanged in both); a target checked out with unrelated uncommitted
  changes (delivered, changes kept) and with conflicting ones (waits, nothing lost); one delivery at a time
  under the lock; removal after delivery, kept when undelivered.
- `tests/test_gate_cache.py` (acceptance): a pass recorded in one worktree counts in another; the old
  `.claude/review/gate.jsonl` is read when the new file is missing; only the new file is written.
- `tests/test_build.py`: `build plan` leaves out another live run's claimed tasks; the existing tests pass,
  an expected value changing only where it names the cache's path (citing docs/proposals/dag-runner.md
  §3.6 in the test).

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- **(verify) checked:** `git merge --ff-only` in a worktree whose branch is the target fast-forwards and
  keeps uncommitted changes to other files (tracked and untracked), and refuses, changing nothing, when an
  uncommitted change is to a file the fast-forward changes (`tests/test_worktrees.py`
  `test_a_checked_out_target_keeps_unrelated_uncommitted_changes`,
  `test_a_checked_out_target_with_conflicting_changes_waits_and_loses_nothing`), as git-merge(1) says.
- **Decisions:** docs/decisions/2026-12-31-claims-and-locks-are-o-excl-files-under-a-flock-in-git-s-com.md,
  docs/decisions/2026-12-31-a-delivery-merges-in-a-temporary-worktree-and-gates-it-throu.md.
- **Assumptions** (listed by the loop in docs/assumptions/dag-runner.md): a failing `worktreeSetup`
  removes the new worktree and branch; the run a command works for is `DISCIPLINE_RUN`, and a person's
  command leaves out every live run's claims; `tasks plan` leaves claims out as `build plan` does, and a
  task in a unit another run reviews waits; the merge commit's `Verified:` names the gate only (no smoke
  run at delivery); the run's branch moves to the merge commit; the delivery lock is waited for 30
  minutes; a delivered run's worktree with uncommitted changes is kept; `.discipline/worktrees/` carries
  its own `.gitignore` of `*`.
- **Conventions:** an old `.claude/review/gate.jsonl` that git tracks is not read (gate-speed.md#a16), but
  no longer turns the cache off: this machine's passes are in the new file. The gate cache outside a git
  repository is none (nothing read from the new place, nothing written).
- **Left for later tasks:** README.md still names `.claude/review/gate.jsonl` (task 12's paths, with the
  CHANGELOG's migration note); `.gitignore` lines for `.discipline/` in users' repositories are task 11's.

- `plugins/discipline/src/discipline/worktrees.py` added to review unit records as `plugins/discipline/src/discipline/worktrees.py` (16 of 33 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_worktrees.py` added to review unit records as `plugins/discipline/tests/test_worktrees.py` (15 of 29 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
