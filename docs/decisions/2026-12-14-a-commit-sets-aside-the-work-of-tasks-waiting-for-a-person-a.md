---
title: 'A commit sets aside the work of tasks waiting for a person, and restores it from a pinned snapshot'
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/13          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 13 of docs/proposals/gate-speed.md (§3.8): a task that changes a unit marked `"human": true`
is built, verified and reviewed, but not committed until a person approves it, and "the build loop logs
it and goes on with other tasks (it doesn't stop)". Its work stays in the working tree, uncommitted.
`build commit` stages every tracked change (`git add -u`) and runs the gate on the working tree, so the
next task's commit would take the waiting work in, unapproved, and its gate would judge a tree that
isn't the one committed (against "every commit passes the full gate", decision
2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate).

## Decision

- `build commit` of tasks other than a waiting one takes the waiting tasks' files out of the tree first:
  the files under their paths that changed since their base, put back to HEAD's version (removed where
  HEAD has none), index included. It snapshots the working tree first (pinned under
  `refs/review/trees/`) and notes the tree and the files in `.claude/build/aside.json`. The gate, the
  smoke command and the commit then see exactly what is committed; afterwards the files come back from
  the snapshot into the working tree only (nothing staged). An interrupted commit's set-aside work is
  put back by the next `build commit` or `build cleanup`.
- Only the files under the waiting task's own paths are set aside: its records under docs/ (its task
  file, spec edits, decisions) go in with the other commit; they are not code and the gate's code tree
  leaves them out.
- A waiting task keeps its paths claimed (`tasks plan` and `tasks start`), so no other task builds over
  its uncommitted work, and the tasks depending on it wait until it is approved. A task in the open
  batch that needs a person never counts as done for the batch's dependants.
- A task's build counts as committed when a commit names it in a `Task:` trailer and holds its task file
  with the same `built` stamp (among the newest 500 commits), not by commit time: `built` stamps follow
  the review ledger's clock, which may run ahead of the wall clock.
- An approval holds for the code it was given for: `approved-tree` is a pinned snapshot, compared by the
  gate's code hash (`gate.code_tree`), so changes to records (docs/, .agents/, .claude/review/, the gate's
  own runs log) don't need approving again and any change to code does.
- The units that need a person are those marked in units.json now or in the task's base, so a task
  can't take the mark off its own change (the checks come from before the change, step 10).

## Alternatives turned down

- Refusing every commit while a task waits for a person: simple, but the loop would stop at the first
  such task, which the brief rules out.
- Committing the others with the waiting files unstaged but left in the tree: the gate would run on a
  tree with code that isn't committed.
- `git stash`: global state shared with people's own stashes, and a failed pop leaves conflicts; the
  pinned snapshot plus a note file restores exactly and survives a crash.
- Building the commit in a separate worktree of the index: the gate would run somewhere other than
  where projects expect it (caches, services, environment), and it costs a checkout per commit.
- A `committed:` field written into every task file by `build commit`: a format change for every task,
  when the trailer and the task file the commit holds already say it.
