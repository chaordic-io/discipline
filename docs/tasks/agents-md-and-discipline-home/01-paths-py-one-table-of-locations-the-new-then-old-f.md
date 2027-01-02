---
title: 'paths.py: one table of locations, the new-then-old fallback, the both-places problem; config and review built from it'
proposal: docs/proposals/agents-md-and-discipline-home.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/paths.py, plugins/discipline/src/discipline/config.py, plugins/discipline/tests/test_paths.py, plugins/discipline/tests/test_config.py, plugins/discipline/tests/test_team.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/08] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§5]                   # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-02T00:51:22.156Z'
base: 9ce409c14230e6f1b444d54fd1678950b6feebda
built: '2027-01-02T01:03:55.480Z'
built-tree: f9efac63e5a2911b9b849a7e9fcdebf3240e430c
units: [records]
blocked-by:
widened: [plugins/discipline/tests/test_team.py] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Proposal §3.1, §6 step 1 (§Q-a: all recommendations). New `paths.py`: a table of named locations, each
with its new and old path (`instructions` AGENTS.md/CLAUDE.md, `project` .discipline/project and
.claude/review/project, `units` likewise, `review` .discipline/review/ and .claude/review/, `build`
.discipline/build/ and .claude/build/, `profile` .agents/profile unchanged). `paths.get(name, root)`:
the new path if it exists, else the old one if it exists, else the new one. `config.CONFIGS` is built
from it (the `.yaml`/`.json` rule of `config.path` applies inside the chosen folder); a location present
in both places is a `discipline check` problem naming both and `discipline migrate`. SPEC §5 describes
the table. Done: tests in real git repositories in temporary folders (`test_team.Repo`, never mocked)
for every location in each state (new only, old only, neither, both); config tests unchanged in
meaning for the old layout.

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- Paths widened by the build loop: plugins/discipline/tests/test_team.py (plugins/discipline/tests/test_team.py: ConfigHelpersTest.test_a_missing_config_is_written_as_yaml (line 198) expects a config missing from both places to be written to `.claude/review/project.yaml`. Proposal §3.1 (accepted 2027-01-01) says a new file goes to the new place, so the expected value becomes `.discipline/project.yaml`, with a comment citing §3.1. It is the only failing test in the fast gate.); listed as docs/assumptions/agents-md-and-discipline-home.md#a6.
