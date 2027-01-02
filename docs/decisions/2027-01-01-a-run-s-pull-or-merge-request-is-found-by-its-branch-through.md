---
title: 'A run''s pull or merge request is found by its branch through gh and glab each time, not kept by number'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§6.9]                 # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_forge.py, plugins/discipline/tests/test_run_build.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: node-worktrees-and-delivery/04 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task node-worktrees-and-delivery/04 (proposal §3.4, §Q-a 7): `via: pr` creates a request the first time and
edits it after, with GitHub (`gh`) and GitLab (`glab`). With `unit: proposal` several runs, each with its own
`run.json`, add to one proposal branch and so to one request: something has to tell a run that the request
exists.

## Decision

- Every `request` node asks the forge for the open request from the branch into the target (`gh pr list --head
  <b> --base <t> --state open`, `glab mr list --source-branch <b> --target-branch <t>`), edits the one it finds,
  and creates one when there is none. The number found is then noted in the run's `run.json` (`request`) for
  `discipline run status`, never read back to choose between creating and editing.
- The forges are reached only through their command lines (`forge.py`), with the person's login, as the
  harnesses are through theirs (§6.8): no HTTP client, no token handling in discipline. Tests put fake `gh` and
  `glab` executables on `PATH` that record their arguments (tests/test_forge.py `FakeForge`); git itself is never
  faked (E5).
- A request that merged or closed is not found (only open ones are), so a run that adds work after a merge opens a
  new request for it, rather than pushing to a merged one unseen.

## Alternatives turned down

- **Keep the number in a file in git's common directory, per branch:** one more state file to keep in step with
  the forge; a request closed or merged by a person would still be edited. Turned down: the forge is the record.
- **Keep it only in `run.json`:** a later run on the same proposal branch has its own `run.json`, so it would
  create a second request.
- **Call the forges' HTTP APIs directly (urllib):** standard library only would allow it, but it means handling
  tokens, pagination and two APIs' error shapes, and differs from how people already log in (`gh auth login`,
  `glab auth login`).
- **`gh pr create` failing on an existing request and then editing:** relies on an error message's wording, and
  GitLab's differs.

## Conventions taken during the build

- The forge's host is read from `remote.<name>.url` as configured (`git remote get-url` applies `insteadOf`, which
  can hide it).
- The tools run with `GH_PROMPT_DISABLED=1`, `NO_PROMPT=1` (glab's; to verify in the live run), `NO_COLOR=1`, `GIT_TERMINAL_PROMPT=0` and a
  120 s limit per call.
