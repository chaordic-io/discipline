---
title: Docs for gate speed
proposal: docs/proposals/gate-speed.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [docs/SPEC.md, README.md, PRACTICE.md, CHANGELOG.md, CLAUDE.md, plugins/discipline/skills/, plugins/discipline/README.md, .agents/, .claude/review/project.json, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/01, gate-speed/02, gate-speed/03, gate-speed/04, gate-speed/05, gate-speed/07, gate-speed/08, gate-speed/09, gate-speed/10, gate-speed/11, gate-speed/12, gate-speed/13] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-14T18:15:26.932Z'
base: acf6965ac8211cdb6e3cc7058bd8b54fa875b9d4
built: '2026-12-14T18:31:14.973Z'
built-tree: 700511e17973b5b87d03943e754d03ba8616db9c
units: [cli, method]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 6 of docs/proposals/gate-speed.md (§Q-a): documentation, consistent with the CLI.
- docs/SPEC.md: review context, gate timing/cache, affectedGate, batches; decisions linked.
- README: the review gets the reason for each change; gate speed (cache, affected gate, batches, the
  quality guard); the retro signals table gains gate time and first-time quality.
- CHANGELOG: 0.7.0 was never published, so this goes into it: set its heading back to
  `## 0.7.0 (unreleased)` (the maintainer dates it when tagging) and add this proposal's changes there, with migration notes for the new `project.json` keys (`affectedGate`,
  `build.batch`) and the task front-matter field `alone`; /discipline:upgrade can add them.
- WORKING template and skills (working, build-loop guidance) mention batches and review context.
- This repository: `.claude/review/project.json` `build.batch` 3 (tasks) per §Q-a 3, with an
  `affectedGate` for this repo's tests if one fits (else note why not in STATUS).
- README and SPEC also cover `commits.push` (task 07), the build loop reviewing review-pending tasks
  first (08) and units.json for new files (09); CHANGELOG migration notes for `commits.push`. README:
  git is required, Subversion works through git-svn (clone with an authors file, keep one local branch
  name, `git svn rebase`, `dcommit` is the user's).
- This repository's `.claude/review/project.json`: `commits.push: "user"`; move the two follow-ups 08
  and 09 fixed out of STATUS, and say 0.7.0 (not 0.8.0) in its roadmap item 9.
- README and SPEC also cover steps 10 to 13: checks read from before the change, the `Verified:`
  trailer, the optional `smoke` command, units that always need a person (`human: true`, `build
  approve`). Link PRACTICE.md ("How discipline relates to published practice") from the README, and add
  to PRACTICE.md the practices steps 10 to 13 now implement, with their sources (Osmani 2026, Hegazy
  2026), claiming only what is built.
- STATUS follow-ups to add: the read-only reviewers' guard (hooks/readonly_guard.py) doesn't refuse
  `discipline gate`, which writes runs.jsonl and gate.jsonl (the read-only check catches it afterwards);
  code tasks keep failing on tests that pin docs (README command table, retro skill signals) unless they
  own those files.
- `tests/test_plugin.py`: pin the claims the docs make to the CLI where possible.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- docs/SPEC.md: every gate-speed decision linked where its rule is; new §6.4 (units that always need
  a person, step 13 had none); markers of steps 11 and 13 now name their items (#a63-#a69, #a78-#a86).
- README: git required, Subversion through git-svn; PRACTICE.md linked; "Why this changed" and the
  checks from before the change in the review loop; gate speed and the quality guard; units that always
  need a person; `smoke` in `Verified:`; `Approved-by:`; retro rows for gate time and first-time quality.
- CHANGELOG: `## 0.7.0 (unreleased)`, the gate-speed changes and migration notes (`affectedGate`,
  `build.batch`, `smoke`, `commits.push` (breaking for some), `alone`, `"human": true`, `Verified:`,
  the gate cache in `.gitignore`, template lines).
- Skills: working (review context, checks from before, `smoke` in `Verified:`, affected gate, batch size
  guarded by `quality`), bootstrap reference review-loop.md, CLAUDE and WORKING templates (batches).
- This repository: `build.batch` {tasks: 3}, `commits.push` user; CLAUDE.md; STATUS (item 9 built in
  0.7.0, follow-ups 08/09 removed, three follow-ups added). No `affectedGate`: none fits a
  standard-library unittest stack without a hand-kept module-to-test map, which proposal §4 turned down.
- Tests: tests/test_plugin.py `GateSpeedDocsTest` (10 tests).
