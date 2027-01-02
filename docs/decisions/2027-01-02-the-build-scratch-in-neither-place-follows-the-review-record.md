---
title: The build scratch in neither place follows the review records
date: 2027-01-02
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [build]                # one or two of the spec's areas, e.g. invoicing
spec: [§5]                   # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_paths.py]
superseded-by:               # set later: the file of the decision that replaced it
from: agents-md-and-discipline-home/02
---

## Trigger

Building step 2 of docs/proposals/agents-md-and-discipline-home.md (every reader and writer through
`paths`): the build loop creates its scratch (`task.json`, worktrees, prompts) on use, so it is usually in
neither place. The read-only guard hook still reads `.claude/build/task.json` until step 5 (§6 step 5), so
a builder's confinement would be lost if `build prepare` wrote the scratch to `.discipline/build/` in a
repository whose review records are still in `.claude/review/` (every repository `init` sets up until step 3).

## Decision

- `paths.Location` gains `follows`: the location whose layout a location made on use takes when it is in
  neither place. Only `build` sets it (`follows="review"`).
- `paths.rel("build", root)`: the new place if it exists, else the old one if it exists, else the old one
  when the review records resolve to their old place, else the new one.
- This reverses, for the build scratch only, the alternative "'Neither' following the repository's layout"
  that docs/decisions/2027-01-02-paths-py-resolves-each-location-by-existence-alone-config-ke.md turned
  down; the configs, the review records and the instruction file keep "else the new one".

## Alternatives turned down

- **"Else the new one" for the scratch too:** the guard hook, reading the old place until step 5, would
  not find `task.json`, and a builder would run unconfined in every pre-0.9 repository.
- **Moving the guard hook to `paths` now:** the hook is step 5 of the proposal and must stay a
  self-contained script; doing it here widens this step.

## Conventions taken during the build

- The rule can go when the hook reads through the table (step 5) or when 0.10.0 stops reading old places.
