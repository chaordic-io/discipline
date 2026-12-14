---
title: Gate cache keyed by a hash of the code entries; skipped gates not logged
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [6.1]                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_gate_cache.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/03          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building task gate-speed/03 (docs/proposals/gate-speed.md §3.2): a passing gate is cached against "the
code tree: the working tree snapshot with the records left out". The proposal doesn't say how that tree
is computed, nor whether a skipped gate shows in the runs log.

## Decision

- The code tree is a SHA-256 over the `git ls-tree -r -z` entries (mode, object id, path) of the working
  tree snapshot (`review.snapshot_tree`), skipping paths under `docs/`, `.agents/`, `.claude/review/` and
  `.claude/build/` (`tasks.code_tree`). One git call, no index or object written.
- A gate the cache skips is not logged in `runs.jsonl`: nothing ran. The commands say so instead
  ("the gate passed on this code at <at>"), and `tasks built --json` carries `gateReused`.
- The cache file, `.claude/review/gate.jsonl`, is skipped by `tasks built --strict` and `build commit`
  even where `.gitignore` doesn't list it yet (a repository set up before it existed), so an upgrade
  needs no step.

## Alternatives turned down

- A real git tree object for the code (read the snapshot into a private index, remove the records,
  `git write-tree`): three git calls and objects written for a key that is only compared; nothing reads
  it as a tree.
- Logging a skipped gate as a run with `cached: true`: a zero-second pass would pull the gate-time median
  down, and the first-time-quality signal would need to learn to skip it, for no information the commit
  doesn't already have.
- Keeping the cache under `.claude/build/` (already ignored): the proposal names `.claude/review/gate.jsonl`.
