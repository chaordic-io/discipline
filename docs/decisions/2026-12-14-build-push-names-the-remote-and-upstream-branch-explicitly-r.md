---
title: 'build push names the remote and upstream branch explicitly, read from the branch''s tracking config'
date: 2026-12-14
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: ["6.1"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: gate-speed/07          # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task gate-speed/07 (docs/proposals/gate-speed.md §3.6): "`discipline build push`: pushes the current
branch to its upstream (`git push`, never `--force`); refuses the default branch unless `pushDefault`".

## Decision

`discipline build push` reads the branch's upstream from git's own tracking configuration
(`branch.<name>.remote`, `branch.<name>.merge`) and runs `git push <remote> refs/heads/<branch>:<merge>`,
with `GIT_TERMINAL_PROMPT=0`, never with `--force`. The default-branch rule is checked against both the
branch and the branch it tracks (`work.default_branch()` plus the remote's own `HEAD` when known), so a
local branch tracking the default branch under another name is refused too. The policy check
(`build.policy_problems`, run by `discipline check`) lives in build.py beside the settings it reads.

## Alternatives turned down

- A bare `git push`: what it pushes depends on the user's `push.default` (`simple` refuses an upstream
  of another name, `matching` pushes every matching branch, `current` ignores the upstream), so the
  command would do different things on different machines.
- `git push --set-upstream` when no upstream exists: it would pick a remote and a branch name for the
  user and publish a branch they never published; refusing and saying how is reversible, pushing is not.
- Leaving credential prompts on: an unattended loop would hang on a prompt nobody answers.
