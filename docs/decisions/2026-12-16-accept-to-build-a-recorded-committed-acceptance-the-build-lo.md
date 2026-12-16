---
title: 'Accept to build: a recorded, committed acceptance; the build loop writes the tasks and returns thin proposals'
date: 2026-12-16
kind: product                # product | technical
decided-by: people           # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [build, method]        # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: docs/proposals/accept-to-build.md  # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer's touch point is the proposal, but an accepted proposal got built only when a session
wrote its tasks. They accepted docs/proposals/accept-to-build.md on 2026-12-16 with every
recommendation; on Q8 with the condition that a returned proposal says why it is back.

## Decision

- **Acceptance (Q1, Q2):** `accepted-by` and `accepted` in the proposal's front matter, set by
  `discipline proposals accept <name> --by <person>`, which an agent runs only on a person's word; the
  acceptance is committed on its own with `Proposal:` and `Accepted-by:` trailers.
- **The loop writes the tasks (Q3, Q5):** only for an acceptance that is committed, by a person
  (`accepted-by`), of a proposal without tasks and without code commits for it; the tasks are committed
  on their own before the first build.
- **Open questions at acceptance (Q4):** accepting means the recommended answer to each one not
  answered otherwise.
- **Steps that can't be sliced with confidence (Q6):** draft tasks with the reason, waiting for a
  session; the rest is built.
- **Proposals accepted before (Q7):** left alone by the loop, with a `check` warning and a migration
  note (built ones get `status: built`).
- **Thin proposals (Q8):** refused at acceptance when a required section is empty; returned by the
  slicing agent when they don't say why, what, where and what done looks like: back to `status:
  proposal`, tagged `returned: <date>`, with a "Returned" section giving the reasons (the check, the
  section or step, what is missing) before its questions, shown by `proposals list`, `check` and the
  loop's report.

## Alternatives turned down

- The acceptance from git alone, or only as a trailer: the author can't say who decided where agents
  commit as a person; the trailer alone needs a history search per proposal.
- Taking uncommitted acceptances: a file being edited could start a build.
- A person reviewing every task set: a second approval the method turned down when tasks came in.
- Slicing old accepted proposals: one built by hand and left `accepted` would be built twice.
- A `returned` status, or `dropped`, for a thin proposal: dropping is a person's decision; a status of
  its own adds a state every tool must know, where the `returned` field and section say it.
- CI starting the build on a pushed acceptance: credentials and cost per trigger; a `/loop` or
  scheduled run picks it up.
