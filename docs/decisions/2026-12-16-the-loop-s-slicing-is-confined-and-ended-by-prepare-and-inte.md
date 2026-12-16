---
title: 'The loop''s slicing is confined and ended by prepare and integrate with --slice; a refused slicing leaves drafts'
date: 2026-12-16
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.5]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_guard.py]
superseded-by:               # set later: the file of the decision that replaced it
from: accept-to-build/04     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 4 of docs/proposals/accept-to-build.md: the build loop writes an accepted proposal's tasks
with one slicing agent, confined as builders are, and commits them on their own through a `discipline
build` command rather than raw git in a prompt.

## Decision

- `discipline build prepare --slice <name>` confines the slicing agent: `.claude/build/task.json` with
  `slice`, `owns` (`docs/tasks/<name>/`, `docs/proposals/<name>.md`) and the tree before it. The guard
  reads `slice`: edits only inside `owns` (not the rest of docs/), and only `tasks new` and `proposals
  return` for that proposal among the commands that change records.
- `discipline build integrate --slice <name> [--commit] [--failed]` ends it, mirroring `integrate` for a
  task: it removes the task file, reads the outcome from the repository (tasks, or a return), refuses
  changes outside the two paths, and with `--commit` commits only the changed files under them
  ("Tasks for <name>" / "Return <name>: <n> questions", `Proposal:`, `Verified: none (records only)`).
- A refusal, or a failed slicing agent (`--failed`), turns the ready tasks it wrote into drafts: nothing
  is deleted, and nothing is built from a half-written set.

## Alternatives turned down

- A new subcommand (`build sliced`): the README's command table and `discipline --help` name every
  subcommand, so it would change files outside the task; an option on `integrate`, which already ends a
  builder's confinement, needs no new subcommand.
- Raw `git commit` in the workflow prompt: the brief asks for a command; the path-limited commit and the
  trailers are testable in Python against real git.
- Deleting the tasks a failed slicing wrote: they are uncommitted work nobody else has, and the method
  never deletes what was written; leaving them `ready` would let the next run build a half-written set.
- Trusting the slicing agent's report for the outcome: the loop's decisions rest on the repository.
