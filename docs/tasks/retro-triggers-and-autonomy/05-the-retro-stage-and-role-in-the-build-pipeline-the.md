---
title: 'The retro stage and role in the build pipeline, the retro skill rewritten for it; SPEC, READMEs, CHANGELOG, template'
proposal: docs/proposals/retro-triggers-and-autonomy.md
status: ready                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/pipelines.py, plugins/discipline/src/discipline/pipelines/build.yaml, plugins/discipline/tests/test_pipelines.py, plugins/discipline/src/discipline/prompt.py, plugins/discipline/tests/test_prompt.py, plugins/discipline/src/discipline/run_build.py, plugins/discipline/tests/test_run_build.py, plugins/discipline/src/discipline/runner_claude.py, plugins/discipline/tests/test_runner_claude.py, plugins/discipline/skills/retro/SKILL.md, plugins/discipline/skills/working/SKILL.md, README.md, plugins/discipline/README.md, CHANGELOG.md, plugins/discipline/skills/bootstrap/templates/claude/review/project.yaml] # the paths this task changes; nobody else edits them meanwhile
depends-on: [retro-triggers-and-autonomy/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6.1, §6.9]           # the docs/SPEC.md section(s)
acceptance: []               # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
---

## Brief

Proposal §3.1 (the stage), §3.6, §Q-a 7; SPEC §6.1, §6.9. A new optional stage kind `retro` in the
default build pipeline (pipelines.py, pipelines/build.yaml), after `record` and before `push`: a command
node runs `retro due`; when due, an agent node with the new writing role `retro` (`discipline prompt
retro` in prompt.py: the retro skill's procedure, `retro --json` since the last retro, the levels in
force; runner_claude.py's writing roles) writes or updates `docs/proposals/retro-<date>.md`, committed on
its own as records only (run_build.py); not due, a `kind: retro` line with `skipped` and the numbers. A
project drops it from its pipeline copy like any optional stage. Rewrite skills/retro/SKILL.md for the
stage (the split proposal, the kinds, `loosens`, the ladder, `next-retro`), add to skills/working that
the retro runs itself; SPEC §6.1 and §6.9, README.md, plugins/discipline/README.md, CHANGELOG.md
(0.9.0), the template project.yaml's `retro:` comment. Done: the stage with the fake runner (skipped
below the threshold with its `kind: retro` line, run above it, the proposal committed records-only),
pipeline and prompt tests, the README claims pinned by the claims test.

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
