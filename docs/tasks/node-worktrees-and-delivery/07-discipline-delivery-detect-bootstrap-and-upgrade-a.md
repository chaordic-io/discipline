---
title: 'discipline delivery detect; bootstrap and upgrade ask and write delivery:'
proposal: docs/proposals/node-worktrees-and-delivery.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/delivery.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/tests/test_delivery.py, plugins/discipline/skills/bootstrap/, plugins/discipline/skills/upgrade/, README.md, plugins/discipline/README.md] # the paths this task changes; nobody else edits them meanwhile
depends-on: [node-worktrees-and-delivery/01] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.9]                 # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_delivery.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2027-01-02T00:28:39.335Z'
base: 709a84705565bebbd6f079723cdf1b9aaba9bc90
built: '2027-01-02T00:44:36.469Z'
built-tree: ee8bbd005d17ecf542907ab4d74a82b2a6587cdf
units: [cli, method, records]
blocked-by:
widened: [README.md, plugins/discipline/README.md] # the paths the build loop added to `owns` (`discipline build widen`): once per task
---

## Brief

Proposal §3.6, §Q-a 1. `discipline delivery detect [--json]` reads the CI files it knows (GitHub
Actions first, then GitLab CI's `rules`/`only` on the default branch and tags) and reports, with file
and line: deploys on every push to <target> / releases on tags / can't tell. The bootstrap skill and
`/discipline:upgrade` run it, show what it found, and ask "Does every commit on <target> reach users?"
only when it can't tell; every commit ships: `unit: proposal`, `via: pr`; tags ship: `unit: run`, `via:
merge`; no answer: `unit: proposal`, `via: pr` with a comment saying why. They write the `delivery:`
block only with the person's answer; an existing project keeps phase 2's behaviour until upgrade asks
(§Q-a 1). Done: detect tests over small CI files of each kind (push-to-deploy, tag releases, neither,
GitLab), the JSON shape, and the skills naming only commands that exist.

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

- `discipline delivery detect [--target BRANCH] [--json]` in `delivery.py` (SPEC §6.9 "Detect, then ask"); CI
  files read as a tolerant outline (decision 2027-01-02 "delivery detect reads CI files as a tolerant outline").
- Assumed, for people to confirm: a push-triggered workflow that deploys nothing recognisable is `ci`, not
  counted; a CI file it doesn't read turns "releases on tags" into "can't tell"; where `via: pr` can't work
  (no `commits.push: agent` or no remote) the skills offer `unit: proposal`, `via: merge`.
- Bootstrap: batch 3 question 1c and step 11; upgrade: step 4 "Delivery (0.9.0)".

- Paths widened by the build loop: README.md, plugins/discipline/README.md (README.md: Its `discipline` command table needs a row for `discipline delivery detect` (test_plugin FeedbackLoopDocsTest.test_the_command_table_names_every_command_and_subcommand requires one for every cli.COMMANDS entry).; plugins/discipline/README.md: It must list exactly the CLI's commands, so it needs `delivery` (test_plugin TasksCoverTheirFilesDocsTest.test_the_plugin_readme_lists_exactly_the_cli_s_commands).); listed as docs/assumptions/node-worktrees-and-delivery.md#a37.

- `plugins/discipline/src/discipline/delivery.py` added to review unit records as `plugins/discipline/src/discipline/delivery.py` (23 of 40 covered files in plugins/discipline/src/discipline/ are in records; by `discipline tasks built`)
- `plugins/discipline/tests/test_delivery.py` added to review unit records as `plugins/discipline/tests/test_delivery.py` (23 of 38 covered files in plugins/discipline/tests/ are in records; by `discipline tasks built`)
