---
title: overrides.rules stays built-in only until project-owned lenses replace it
date: 2026-12-30
kind: product                # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.7"]              # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_lenses.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: 'harness-independence#a10' # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

docs/assumptions/harness-independence.md#a10 ("Can `overrides.rules` also replace a custom lens's rule?"),
ticked in commit 61126dc. The maintainer chose neither option, answering under "Other": "neither; lenses
become project-owned config generated from the plugin's starter templates, with no overrides. Commit task
03 as built; a separate proposal (after phase 1) replaces `overrides.rules`, with provenance and an upgrade
diff, profile changes suggesting lenses, and a migration from today's config".

Read together with the agent: the answer rejects extending `overrides.rules` to custom lenses and sets the
direction for lenses, but it asks for no change to what task harness-independence/03 built. The change it
asks for is a proposal of its own, not a task under this one.

## Decision

- Until docs/proposals/project-owned-lenses.md is built, the behaviour task harness-independence/03 built
  stands: `overrides.rules` replaces a built-in lens's rule only; naming a custom lens there is refused,
  and the error says to set `customLenses.<name>.when` instead (SPEC §6.7).
- The direction is that lenses become project-owned config generated from the plugin's starter lenses,
  with no `overrides`: provenance and an upgrade diff so upstream fixes reach projects, profile changes
  that suggest lenses rather than switch them, and a migration from today's config with no change in
  behaviour. That is docs/proposals/project-owned-lenses.md (status: proposal), to be built after
  harness-independence phase 1; it replaces `overrides.rules` and `customLenses`.
- No task is created from this answer: the follow-up work is that proposal, and it becomes tasks when it
  is accepted.

## Alternatives turned down

- No, built-in lenses only, as a lasting rule (the built option): it stands only until the proposal lands;
  the maintainer doesn't want an override layer at all.
- Yes, `overrides.rules` also replaces a custom lens's rule and wins over its `when`: two places for one
  lens's rule, and it deepens the override layer the maintainer wants gone.
- Rebuilding lenses as project-owned config inside this proposal: the maintainer chose to keep phase 1 as
  built and do it as a separate proposal afterwards.
