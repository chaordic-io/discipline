---
title: 'commits.push: who pushes, read by the tools'
proposal: docs/proposals/gate-speed.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/skills/, README.md, plugins/discipline/src/discipline/build.py, plugins/discipline/src/discipline/check.py, plugins/discipline/src/discipline/tasks.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/skills/bootstrap/, plugins/discipline/tests/test_build.py, plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_plugin.py, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: [gate-speed/05]  # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: []                     # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_check.py, plugins/discipline/tests/test_build.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-14T14:48:39.309Z'
base: 32caa8da6e290db5f6d7f57eeb8a515716ede21a
built: '2026-12-14T15:07:43.740Z'
built-tree: b56f616cb5931f8c66c33d7507061f26c3037e3b
units: [cli, gate, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 7 of docs/proposals/gate-speed.md (§3.6 Who pushes, §Q-a).
- `project.json` `commits.push`: `user` (default when absent) | `agent`; optional `commits.pushDefault`
  (default false). `discipline check` fails when it disagrees with `.agents/WORKING.md` "Git" (the
  "Agents commit and push" policy ↔ `agent`; the other two ↔ `user`), the way it checks `commits.by`.
- `discipline build push`: pushes the current branch to its upstream (`git push`, never `--force`);
  refuses the default branch unless `pushDefault`; refuses with no upstream, saying how to set one. The
  build loop runs it after each successful commit when `push` is `agent`; a failed push is reported and
  stops the loop; the commit stays.
- Bootstrap batch 3 question 1 writes `commits.push` with `commits.by`; the project.json template gains
  it.
- Tests with real git repos and a bare remote in temp folders (`tests/test_team.py` `Repo`): push to
  upstream, refused on the default branch, allowed with pushDefault, no upstream, the check's
  agreement table; the loop's push step (`tests/test_build_loop.py`).

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `discipline check` compares `commits.by` with the WORKING.md policy as well as `commits.push` (no
  `commits.by` check existed before); assumed, listed by the build loop in docs/assumptions/gate-speed.md.
- A WORKING.md "Git" section stating no policy or more than one is not compared (the template before
  bootstrap keeps all three); neither is a project.json without `commits`.
- A branch whose upstream is the default branch under another name counts as the default branch.
- `build push` runs `git push <remote> refs/heads/<branch>:<upstream>` rather than a bare `git push`
  (decision docs/decisions/2026-12-14-build-push-names-the-remote-and-upstream-branch-explicitly-r.md).
- CHANGELOG.md is outside this task's paths: the 0.7.0 entry still needs a line for `commits.push`,
  `build push` and the new check, with the migration (a repository whose WORKING.md says "Agents commit
  and push" sets `commits.push: "agent"`, or `discipline check` fails).
