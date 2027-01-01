---
title: 'The rewrite map pairs a rebase''s commits from git log'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_worktrees.py, plugins/discipline/tests/test_trace.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/03 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/03 builds delivery by rebase, gated per commit. Proposal §3.3 says the
old-to-new map comes "from `post-rewrite`, or `git rev-list` pairs when no hook runs"; one of the two had to
be built.

## Decision

`worktrees.rewrite_pairs` reads the map from `git log` after the rebase: the commits it replayed (`<target>..<old
tip>`, merges left out, oldest first) and the commits it made (`<target>..<new tip>`), paired in order by
what a rebase keeps: the author's name and email, the author date (raw) and the whole message. An old commit
with no partner was dropped by the rebase (its change was in the target already) and is listed as `dropped`,
not mapped. The map is written only once the target has moved to the rebased commits: to `<git common
dir>/discipline/rewrites.jsonl`, one JSON line per pair, appended under the delivery lock, and to the run's
`run.json` (`rewrites`). Its reader (`worktrees.rewritten`) caches the parsed file by its modification time
and size, and is asked only for an ID that no longer resolves.

## Alternatives turned down

- **A `post-rewrite` hook** receiving git's own old/new list: it needs `-c core.hooksPath=<our folder>` on
  the rebase, which switches off the project's own hooks in that worktree (or a wrapper that chains to them,
  found through `core.hooksPath`, `.git/hooks` and the hook managers people use). That is more moving parts
  in users' repositories than a read of `git log`.
- **Reading `rebase-merge/rewritten-list`** from the worktree's git folder: git's internal state, deleted
  when the rebase ends and not a documented interface.
- **Rebasing commit by commit with `git cherry-pick`**, recording each pair as it is made: it reimplements
  what `git rebase` does (skipping commits already upstream, dropping emptied ones), against the proposal's
  "`git rebase <target>`".
- **Pairing by patch ID** (`git patch-id --stable`): the context lines around a change differ after a rebase
  onto moved code, so the IDs of equal changes can differ.

## Conventions taken during the build

- Two commits with the same author, author second and message are told apart by their order, which a rebase
  keeps; only if one of them is dropped and the other kept can the pairing name the wrong one of the two.
- One line per pair (`{old, new, run, target, at}`), so a later rebase of a rebased commit chains, and the
  reader follows the chain to a commit the repository still has.
