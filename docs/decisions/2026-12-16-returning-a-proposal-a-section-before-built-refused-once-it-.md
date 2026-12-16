---
title: 'Returning a proposal: a section before Built, refused once it has tasks, reason is the check and the first gap'
date: 2026-12-16
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build, method]        # one or two of the spec's areas, e.g. invoicing
spec: [§6.5]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_proposals.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: accept-to-build/03     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `discipline proposals return` (docs/proposals/accept-to-build.md §3.5, build step 3) left the
section's place, its first line, and what happens to a proposal that already has tasks open.

## Decision

- The "## Returned (<date>)" section goes before "## Built" (outside code blocks), else at the end, so
  the questions sit beside "Q-a. Answers", where people answer. An earlier return's section is kept;
  the latest one gives the reason.
- Its first line names the check ("The substance check failed:"), then a bullet per reason, then the
  numbered questions. The reason `proposals list` and `check` show is that first line followed by the
  first bullet, so it names both the check and the first gap; a hand-written section without bullets
  shows its first line, as before.
- `--check substance|structure`, default `substance` (the slicing agent's check).
- Return refuses a proposal that has task files: returning is done before any task is written, and
  steps that fail alone become `--draft` tasks (§Q 6), so tasks never hang off a `proposal`.
- Like `accept`, it never commits; it prints "Return <name>: <n> questions" with a `Proposal:` trailer.

## Alternatives turned down

- Appending the section at the very end of the file, after "Built": it separates the questions from the
  answers section and puts them under the builder's notes.
- Repeating the first reason on the first line ("The substance check failed: <reason>") before the
  bullets: the reason would be written twice.
- Allowing a return with tasks present: the tasks would stay under a proposal the plan no longer builds,
  with nothing saying whether to keep them.
