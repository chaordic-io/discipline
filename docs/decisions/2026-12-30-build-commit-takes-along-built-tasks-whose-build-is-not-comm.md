---
title: 'build commit takes along built tasks whose build is not committed, under their own trailers'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from:                        # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build loop run wf_1ef5cb97-cc7 (2026-12-30) committed configs-in-yaml/05 as f71d7b3, and the commit also
held the reviewed work of configs-in-yaml/03 and /07 without their `Task:` trailers: a run that reviewed
them couldn't commit, so their changes stayed in the tree and the next commit staged everything. Fixed in
d5a7fb3; review run 1798663539948 (records#1, records#2) asked for the output and the spec to say so.

## Decision

`discipline build commit <ids>` takes along every other built task whose build isn't committed: built in
this tree (not in a worktree), not waiting for a person's approval (that work is set aside), and whose
task file at HEAD lacks its current `built` stamp (`build.built_along`). Their `Task:` and `Proposal:`
trailers go in, `--reviewed` refuses while any of them is unreviewed since it was built, and the output
line names them after the given ids: `committed <sha>: <ids> (<along> came along: its built work was in
the tree)`. A task `building` in this tree still refuses the commit.

## Alternatives turned down

- Refuse the commit while another built, uncommitted task's work is in the tree: the build loop would stop
  on every review that couldn't commit, though the work is verified and only needs its trailer.
- Set the other task's work aside, as for a task waiting for a person: its files overlap what the named
  tasks changed often enough (shared tests, the spec) that the set-aside tree would not be the one built
  and reviewed.
- Leave the output naming only the given ids: the build loop logs that line, and it would hide a task
  committed on its behalf.
