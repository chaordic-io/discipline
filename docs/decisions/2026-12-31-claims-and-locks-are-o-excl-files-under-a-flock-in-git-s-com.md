---
title: 'Claims and locks are O_EXCL files under a flock in git''s common directory, a process known by its pid and start time'
date: 2026-12-31
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, review]        # one or two of the spec's areas, e.g. invoicing
spec: ["6.9"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_build.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: dag-runner/06          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task dag-runner/06 (docs/proposals/dag-runner.md §3.6): several runs claim tasks, units and owned paths
from one queue, so the claims must be shared by every worktree, made atomically, and lapse when a run
crashes, without a reused pid keeping them.

## Decision

- One JSON file per claim in `<git common dir>/discipline/claims/` (`<kind>-<key, URL-quoted>.json`),
  created with `O_CREAT|O_EXCL`, naming the run, the pid, the process's start time and when it was made.
  Locks (the delivery lock) are the same kind of file in `locks/`.
- Every change to the claims or locks happens under an exclusive `fcntl.flock` on the folder's `.mutex`
  (readers take a shared one), so checking for a live holder, removing a lapsed claim and creating the new
  one is a single step, and a task with its path locks is claimed all or none.
- A process is known by its pid and its start time: field 22 of `/proc/<pid>/stat` on Linux, else `ps -o
  stat=,lstart= -p <pid>`; a claim whose process is gone, a zombie, or another process with the same pid
  (another start time) has lapsed. An unreadable claim file (a crash mid-write) is no claim.
- The run a command works for is `DISCIPLINE_RUN`, which the runner sets; a person's command leaves out
  every live run's claims.

## Alternatives turned down

- **O_EXCL alone, with lapsed claims removed by rename or unlink:** two runs that both saw a lapsed
  claim could each remove it, and the second could remove the claim the first had just made; there is no
  compare-and-delete on files in the standard library. The mutex closes that window.
- **`flock` on the claim files themselves (held for the run's life):** the lock would vanish with the
  process, which lapses claims for free, but a file locked by a live process can't say which run holds it
  to a reader on another machine sharing the folder, and the brief asks for files naming run and process.
- **A pid alone:** a pid is reused after a crash, so a claim could outlive its run indefinitely.
- **Claims in `.discipline/` of the primary worktree:** visible, but not atomic across worktrees on every
  file system layout git allows (a common directory elsewhere, `GIT_COMMON_DIR`); the proposal (§4) puts
  claims and locks in the common directory.
- **A claims database (SQLite):** standard library, but one more format to migrate, for a handful of
  rows.

## Conventions taken during the build

- Windows is not supported here (`fcntl`), as the runner's process groups are POSIX already.
- A key longer than 200 characters once quoted gets the file name `<kind>-sha256-<hash>.json`.
