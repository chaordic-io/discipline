# Assumptions: Gate speed - measured, cached, affected-only while building, and batched commits; build-loop follow-ups

Proposal: [docs/proposals/gate-speed.md](../proposals/gate-speed.md) · its tasks: `discipline tasks list --proposal gate-speed`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. Should a never-reviewed unit's context also list the tasks already built into it, besides the proposals whose tasks own its paths?** — built (task gate-speed/01 · plugins/discipline/src/discipline/trace.py review_context (built tasks are filtered by `built > since`, and since is 0 for a never-reviewed unit))
  A task can create a new unit, which is then never reviewed. Listing that task's brief and acceptance gives the first review its intent. The spec text only states the proposals.
  - [x] Yes: tasks built into it (as for any review, since 'never'), plus the proposals _(recommended, built)_
  - [ ] Only the proposals whose tasks own its paths, as the brief's case (3) says
  - [ ] Other:

- [ ] **A2. Should a unit's first (never-reviewed) review also tell reviewers that a behaviour change nothing on record explains is worth a finding?** — built (task gate-speed/01 · plugins/discipline/workflows/review-loop.js intent(first) and whySection (FIRST set))
  A full first review has no change to explain. Without this exception, every behaviour of the unit would count as 'unexplained' and invite spurious findings.
  - [x] No: leave that clause out of a first review, and say the unit has never been reviewed _(recommended, built)_
  - [ ] Yes: the same prompt for every review
  - [ ] Other:

- [ ] **A3. With nothing known, what does `--json` print?** — built (task gate-speed/01 · plugins/discipline/src/discipline/review.py cmd_context; docs/SPEC.md §6.2)
  The brief says 'empty output when nothing is known'. I applied that to the text that goes into prompts and kept the JSON shape stable for scripts.
  - [x] The full object with every key and empty lists (the text output is empty) _(recommended, built)_
  - [ ] Nothing at all, as for the text output
  - [ ] Other:

- [ ] **A4. Where does a gate run go in runs.jsonl during a build loop?** — built (task gate-speed/02 · plugins/discipline/src/discipline/tasks.py run_gate/record_gate; review.py runs()/gates(); docs/SPEC.md §6.1)
  The brief says "in the current loop run's line or as its own line outside a loop", but the loop's line is written only at the end, after every gate ran, and the CLI can't tell whether a loop is running. Recorded as a technical decision.
  - [x] Always its own line (kind: gate), tied to a batch by tasks/step and to a loop run by time _(recommended, built)_
  - [ ] Folded into the loop run's line when the build loop logs its run at the end (needs a local file holding pending gate runs, lost if the loop dies)
  - [ ] A separate gates.jsonl
  - [ ] Other:

- [ ] **A5. What else does a gate line carry beyond the brief's fields?** — built (task gate-speed/02 · plugins/discipline/src/discipline/tasks.py gate_row)
  Needed to compute first-time quality per batch size and batch gates passing first time.
  - [x] tasks (one task when verifying, the batch when committing) and step (verify | commit) _(recommended, built)_
  - [ ] Only the brief's fields: batch sizes would then have to be inferred from git trailers
  - [ ] Other:

- [ ] **A6. When is the gate time growing, and how much data does it need?** — built (task gate-speed/02 · plugins/discipline/src/discipline/signals.py MINIMUM['gates'], GATE_GROWTH)
  Only passing runs are timed, because a failing run stops early and would read as fast.
  - [x] 6 passing full runs; growing when the later half's median is 1.25x the earlier half's or more _(recommended, built)_
  - [ ] A linear trend over weeks
  - [ ] A different ratio or minimum
  - [ ] Other:

- [ ] **A7. When is a batch size worse than one task at a time?** — built (task gate-speed/02 · plugins/discipline/src/discipline/signals.py SHARE_DROP, PER_TASK_RISE, PER_TASK_MIN, _worse)
  This decides when retro proposes a smaller batch. A size needs 3 tasks before its ratios show (batch shares need 3 batches).
  - [x] A share (verified first time, batch gate first time) more than 0.1 lower, or findings or reworked lines per task more than 25% and at least 0.5 higher _(recommended, built)_
  - [ ] Any drop at all
  - [ ] Stricter or looser thresholds
  - [ ] Other:

- [ ] **A8. Which task does a confirmed finding count against, and what counts as confirmed?** — built (task gate-speed/02 · plugins/discipline/src/discipline/signals.py quality)
  History rows don't name the task that caused a finding.
  - [x] The task built last into the finding's unit before it was raised; confirmed means fixed, or rejected by the fixer _(recommended, built)_
  - [ ] Only findings within a time window after the task was built
  - [ ] Only fixed findings
  - [ ] Other:

- [ ] **A9. What is a task's batch size, and may retro propose a larger batch at size 1?** — built (task gate-speed/02 · plugins/discipline/src/discipline/signals.py quality/advise)
  Tasks committed by a person have no commit gate and count as size 1, but add no batches, so they never lead to a 'larger' proposal.
  - [x] The number of tasks named by the latest commit gate that named it (1 without one); at size 1, larger is proposed after 10 healthy single-task batches _(recommended, built)_
  - [ ] Read the size from build.batch (not built yet, step 5)
  - [ ] Never propose larger at size 1
  - [ ] Other:

- [ ] **A10. E10: the retro skill's new `quality` row asks for a batch-size change, but names no file to change, step 4 doesn't allow one, and no `build.batch` setting exists yet** — built (plugins/discipline/skills/retro/SKILL.md:34)
  Review (ai): Until gate-speed/05 (build.batch) and gate-speed/04 (affectedGate) are built, what should /discipline:retro do with the `quality` signal's batch proposal and the `gates` signal's affected-checks advice? The spec has the signals propose them, but no setting exists to change yet.
  - [x] The retro reports the quality signal under Current state and proposes no batch change. For gates it proposes only making the gate faster, plus narrower checks as a change to the project's own gate. Name build.batch and affectedGate once they exist (built) _(recommended, built)_
  - [ ] Keep the old rows, which point at settings that don't exist
  - [ ] Hide the quality/gates rows from the retro skill until tasks 04/05 land
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/skills/retro/SKILL.md", "lens": "ai", "title": "E10: the retro skill's new `quality` row asks for a batch-size change, but names no file to change, step 4 doesn't allow one, and no `build.batch` setting exists yet", "unit": "method"} -->

- [ ] **A11. Should a gate run that the cache skips be logged in runs.jsonl?** — built (task gate-speed/03 · plugins/discipline/src/discipline/tasks.py run_gate; docs/SPEC.md §6.1 'The gate cache')
  §3.1 says every gate run is logged. A zero-second pass would pull the gate-time median down. When a commit's gate is skipped, retro's quality signal sees no commit gate, so the task counts as batch size 1 (true while build.batch is 1).
  - [x] No. Nothing ran, so the command prints 'the gate passed on this code at <at>' and logs nothing _(recommended, built)_
  - [ ] Log it as a gate row with cached: true and 0 seconds, which the gate-time and quality signals would then have to skip
  - [ ] Other:

- [ ] **A12. How is the code tree that keys a pass computed?** — built (task gate-speed/03 · plugins/discipline/src/discipline/tasks.py code_tree; docs/decisions/2026-12-14-gate-cache-keyed-by-a-hash-of-the-code-entries-skipped-gates.md)
  The proposal says only 'the snapshot with the records left out'. The hash takes one git call and writes no objects.
  - [x] A SHA-256 over the snapshot's `git ls-tree -r` entries (mode, object, path), leaving out docs/, .agents/, .claude/review/ and .claude/build/ _(recommended, built)_
  - [ ] A real git tree object: the snapshot read into a private index, the records removed, then git write-tree
  - [ ] Other:

- [ ] **A13. How do scripts learn that the gate was reused?** — built (task gate-speed/03 · plugins/discipline/src/discipline/tasks.py main (built); plugins/discipline/src/discipline/build.py main (commit))
  The build loop parses the JSON line of `tasks built --json`, so the cached message can't go on its own line in stdout there.
  - [x] `tasks built --json` gains a `gateReused` field (the time of the reused pass, "" when the gate ran). The text output of both commands prints a line _(recommended, built)_
  - [ ] Nothing in the JSON, only a line on stderr
  - [ ] Other:

- [ ] **A14. Is a change under docs/ or .agents/ really never a change to what the gate judges?** — built (task gate-speed/03 · plugins/discipline/src/discipline/tasks.py CODE_RECORDS)
  In this repository the gate includes `discipline check`, which reads records. A records change between `tasks built` and `build commit` could in principle break it and still be committed on the cached pass. The proposal marks this a convention, so it was built as written.
  - [x] Yes, as the proposal says: the records are left out, so build commit reuses the pass after the review _(recommended, built)_
  - [ ] No: include docs/ for projects whose gate checks records (here `discipline check` validates docs/tasks, docs/assumptions and decisions)
  - [ ] Other:

- [ ] **A15. What happens in a repository set up before gate.jsonl existed, whose .gitignore doesn't list it?** — built (task gate-speed/03 · plugins/discipline/src/discipline/tasks.py GATE_CACHE_FILE / not_allowed; build.py new_files_for)
  Without this, the first pass in an upgraded repository would be committed by build commit, and the next task's --strict check would refuse it.
  - [x] `tasks built --strict` and `build commit` skip the file by name, so it is never a task's change, never committed and never named as left out; `discipline init` adds the ignore line on the next run _(recommended, built)_
  - [ ] Require the .gitignore line, which needs a migration note in CHANGELOG
  - [ ] Other:

- [ ] **A16. A gate.jsonl that git tracks is still trusted, so one machine's passes skip the gate on another's, and `build commit` keeps committing it** — built (plugins/discipline/src/discipline/tasks.py:683)
  Review (behaviour): What to do with a gate.jsonl that git already tracks (committed before .gitignore listed it). The spec says the cache is local and never part of a commit, but it doesn't say whether this machine still reads or writes a tracked cache, or whether discipline should untrack it.
  - [x] Treat it as absent: don't read it, don't write to it, and unstage its changes in `build commit` (git reset after git add -u). The committed file stays as it is. _(recommended, built)_
  - [ ] Don't read it, but keep recording this machine's passes in it. The file then stays modified in the working tree and is unstaged at every commit.
  - [ ] Untrack it automatically (git rm --cached). That removes it for everyone and is user-visible.
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/tasks.py", "lens": "behaviour", "title": "A gate.jsonl that git tracks is still trusted, so one machine's passes skip the gate on another's, and `build commit` keeps committing it", "unit": "records"} -->

- [ ] **A17. Which changed files does the affected gate get?** — built (task gate-speed/04 · plugins/discipline/src/discipline/tasks.py affected_files; docs/SPEC.md §6.1 'The affected gate')
  Starting a task changes its task file and proposal, and every gate run appends to runs.jsonl. Passing those to `{files}` commands is noise, and would break the cache.
  - [x] Code files only: everything under docs/, .agents/, .claude/review/ and .claude/build/ is left out, the same as the gate cache's code tree _(recommended, built)_
  - [ ] Every changed file except the loops' own logs (history, ledger, trees, runs, gate cache, .claude/build/)
  - [ ] Every changed file
  - [ ] Other:

- [ ] **A18. What happens to deleted files, and when the only changes are deletions?** — built (task gate-speed/04 · plugins/discipline/src/discipline/tasks.py gate_run / affected_files)
  Linters and test runners usually fail on paths that no longer exist. With only deletions, nothing would tell the affected tool what depended on the deleted files.
  - [x] They are not given; if only deletions changed, the full gate runs and says so _(recommended, built)_
  - [ ] They are given like other files
  - [ ] They are not given; if only deletions changed, nothing runs
  - [ ] Other:

- [ ] **A19. What happens when no code files changed?** — built (task gate-speed/04 · plugins/discipline/src/discipline/tasks.py gate_run)
  An empty `{files}` makes `pytest {files}` run every test and makes `eslint {files}` fail.
  - [x] Nothing runs, it passes and says 'nothing to check', and nothing is logged _(recommended, built)_
  - [ ] Run the affected command with an empty list
  - [ ] Run the full gate
  - [ ] Other:

- [ ] **A20. What does `--since` default to?** — built (task gate-speed/04 · plugins/discipline/src/discipline/tasks.py default_since)
  The brief says 'the task's base / HEAD' but not how the task is found when there are several, or none.
  - [x] The base of the builder's task (.claude/build/task.json), else the one task building, else HEAD _(recommended, built)_
  - [ ] Always HEAD
  - [ ] Other:

- [ ] **A21. How is an affected pass cached?** — built (task gate-speed/04 · plugins/discipline/src/discipline/tasks.py record_pass / gate_passed_at)
  The same code with a different set of files to check is a different run.
  - [x] The row carries a scope; the key is the command with `{files}` substituted, or the command plus the stdin list; rows without a scope count as full _(recommended, built)_
  - [ ] Key by the template command only
  - [ ] Other:

- [ ] **A22. What does the fixer's prompt say when an affectedGate is set?** — built (task gate-speed/04 · plugins/discipline/workflows/review-loop.js fixerGate; build-loop.js fastGate)
  The brief says to name the command instead of prose. Whether the affected gate includes lint is up to the project's command.
  - [x] It replaces both fixGate and affectedTests with `discipline gate --affected` _(recommended, built)_
  - [ ] It names `discipline gate --affected` alongside fixGate (lint)
  - [ ] Other:

- [ ] **A23. What does the retro `quality` row say about batches?** — built (task gate-speed/04 · plugins/discipline/skills/retro/SKILL.md:34)
  Follows assumption A10 in docs/assumptions/gate-speed.md: name affectedGate once it exists. build.batch does not exist yet (task 05).
  - [x] It adds that batches will need an affectedGate, so a project without one may propose it first; it still proposes no batch change _(recommended, built)_
  - [ ] Leave the quality row unchanged
  - [ ] Other:

- [ ] **A24. What does the affected gate do when a {files} command is longer than the system's argument limit?** — built (task gate-speed/04 · plugins/discipline/src/discipline/gate.py gate_run; docs/SPEC.md 'The affected gate')
  The spec says nothing about very long file lists; the operating system rejects an over-long command line.
  - [x] Run the full gate instead and say so (over 100,000 bytes); a command reading standard input has no limit _(recommended, built)_
  - [ ] Refuse to run (exit 2)
  - [ ] Split the files over several runs
  - [ ] Other:

- [ ] **A25. Is --since accepted without --affected?** — built (task gate-speed/04 · plugins/discipline/src/discipline/gate.py main; docs/SPEC.md 'The affected gate')
  The full gate doesn't use the changed files, so --since alone would be silently ignored.
  - [x] Refuse it (argparse error, exit 2): it only sets the affected gate's comparison _(recommended, built)_
  - [ ] Accept and ignore it
  - [ ] Other:

- [ ] **A26. `discipline gate --since REV` without `--affected` ignores REV, although the help promises exit 2 for an unknown REV** — built (plugins/discipline/src/discipline/tasks.py:1175)
  Review (contracts): Neither the spec nor gate-speed.md says what `discipline gate --since REV` should do without `--affected`, where REV has no meaning. The help promised exit 2 for an unknown REV, but the flag was silently ignored.
  - [x] Refuse `--since` without `--affected` (argparse error, exit 2, nothing runs); usage becomes `discipline gate [--affected [--since REV]]` _(recommended, built)_
  - [ ] Resolve REV in both scopes (exit 2 when unknown) but otherwise ignore it for the full gate
  - [ ] Keep ignoring it (current behaviour)
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/tasks.py", "lens": "contracts", "title": "`discipline gate --since REV` without `--affected` ignores REV, although the help promises exit 2 for an unknown REV", "unit": "records"} -->

- [ ] **A27. How are a task's changed lines counted for the `lines` limit of build.batch?** — built (task gate-speed/05 · plugins/discipline/src/discipline/tasks.py changed_lines / task_lines; docs/SPEC.md §6.1 Batches)
  The proposal says 'M changed lines' but not which lines. Leaving out the same records as the gate cache's code tree keeps task files and review logs from filling a batch.
  - [x] Lines added plus deleted (git diff --numstat) from the task's base to the tree it was verified at, with docs/, .agents/, .claude/review/ and .claude/build/ left out; binary files count nothing _(recommended, built)_
  - [ ] Every changed line, records included
  - [ ] Only added lines
  - [ ] Other:

- [ ] **A28. When does the lines limit close a batch?** — built (task gate-speed/05 · plugins/discipline/src/discipline/build.py batch_closes; build-loop.js full)
  The proposal says the batch closes 'when the next task would pass M changed lines', which can't be known before the task is built.
  - [x] Once the batch's lines reach M (a task's lines are known only after it is built, so the batch may go past M by one task) _(recommended, built)_
  - [ ] Estimate a task's lines before building it and close before it would pass M
  - [ ] Other:

- [ ] **A29. Does build.concurrency still apply once batches are on?** — built (task gate-speed/05 · plugins/discipline/src/discipline/build.py plan / prepare --batch)
  Parallel worktrees need the code committed, and an open batch's work isn't. With the default batch of 1 and concurrency above 1, a round is still committed as one commit, as before.
  - [x] Yes, for a batch's first round (parallel worktrees from HEAD); later tasks join the open batch one at a time, in place, because its work isn't committed _(recommended, built)_
  - [ ] No parallel worktrees while batching
  - [ ] Other:

- [ ] **A30. Does a failing commit gate get the batch repair even when the batch is one task (the default)?** — built (task gate-speed/05 · plugins/discipline/workflows/build-loop.js closeBatch / repairBatch)
  At batch size 1 the commit gate fails only when the review's fixer broke something. Applying the repair everywhere keeps one code path, but it changes the default slightly: one more attempt before the loop stops.
  - [x] Yes: any failing commit gate gets one repair over the batch, a single task included _(recommended, built)_
  - [ ] Only batches of more than one task; a single task's failing commit gate still just stops the loop as before
  - [ ] Other:

- [ ] **A31. Is the batch repair reviewed before it is committed?** — built (task gate-speed/05 · plugins/discipline/workflows/build-loop.js repairBatch)
  The proposal reviews first and gates second, so without a second review the repair's changes would be committed unreviewed.
  - [x] Yes: after the repair the review loop runs again over the batch's units (incremental: only what the repair changed is stale), then the commit _(recommended, built)_
  - [ ] No: commit straight after the repair, through the gate only
  - [ ] Other:

- [ ] **A32. What does 'the tasks stay building' mean for a batch whose gate still fails, when `tasks built` already marked its tasks built?** — built (task gate-speed/05 · plugins/discipline/src/discipline/build.py reopen; build-loop.js closeBatch)
  Left built, the tasks count as done once reviewed and their dependents would start. Side effect: if two tasks in the batch own overlapping paths, `discipline check` reports both building, which also needs a person.
  - [x] Put them back to building (`discipline build reopen`): base kept, built and built-tree cleared, so tasks that depend on them don't start on code that fails the gate _(recommended, built)_
  - [ ] Leave them built and only stop the loop
  - [ ] Mark them blocked with the gate output as the reason
  - [ ] Other:

- [ ] **A33. May a task whose paths overlap a task in the open batch join that batch?** — built (task gate-speed/05 · plugins/discipline/src/discipline/tasks.py plan (batch))
  Answer Q-a 2 lets dependent tasks share a batch, and dependent tasks often extend the same files. Each task is still verified only against its own base.
  - [x] Yes: the batch's built tasks don't claim their paths (chains of tasks often touch the same files) _(recommended, built)_
  - [ ] No: they claim their paths, so an overlapping task waits for the next batch
  - [ ] Other:

- [ ] **A34. Is `alone` written into every new task file?** — built (task gate-speed/05 · plugins/discipline/src/discipline/tasks.py new; bootstrap templates/docs/tasks/README.md)
  Writing it only when set leaves new task files as they were, so no migration is needed. The tasks README template documents the field.
  - [x] Only when set (`tasks new --alone` writes `alone: yes`); a missing field means no _(recommended, built)_
  - [ ] Always written as `alone: no`
  - [ ] Other:

- [ ] **A35. At a usage stop, the closing review gets the same usage guard and stops at once, so the batch never commits** — built (plugins/discipline/workflows/build-loop.js:304)
  Review (behaviour): Task gate-speed/05 says the batch closes at a usage stop and is then reviewed once, gated and committed. When the plan's quota is not ok, closeBatch calls `discipline:review-loop` with the same `stopAt`/`stopAt5h`. The review loop's first plan checks the same quota and returns `stoppedForQuota` (review-loop.js:425). So `reviewed` is false, nothing is committed, and the run stops with 'usage limit reached during the review'. The test `test_the_open_batch_is_closed_and_committed_at_the_usage_and_task_limits` mocks the review as clean and asserts a commit that can't happen when both loops use the same thresholds. The spec doesn't say whether the closing review should go past the guard. It matters because a batch of several verified tasks is left uncommitted at every usage stop.
  - [x] Skip the review and commit at a usage stop and report the open batch under `results.uncommitted` with a clear stop reason (and fix the test to match) _(recommended, built)_
  - [ ] Current: the closing review runs under the same usage guard and stops at once; nothing is committed and the tasks stay built and review-pending
  - [ ] Run the closing review without the usage guard so the batch is committed, going past the limit by one review
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/workflows/build-loop.js", "lens": "behaviour", "title": "At a usage stop, the closing review gets the same usage guard and stops at once, so the batch never commits", "unit": "review-loop"} -->

- [ ] **A36. Should `discipline check` compare `commits.by` with the WORKING.md policy as well as `commits.push`?** — built (task gate-speed/07 · plugins/discipline/src/discipline/build.py policy_problems; docs/SPEC.md §6.1 "Who pushes")
  The brief says "the way it checks commits.by", but no such check existed. A mismatched `by` would let the loop commit when the policy says the user commits.
  - [x] Compare both by and push (one policy maps to both settings) _(recommended, built)_
  - [ ] Compare only commits.push, as the brief's wording might mean
  - [ ] Other:

- [ ] **A37. What does the check do when WORKING.md "Git" states no policy, or more than one?** — built (task gate-speed/07 · plugins/discipline/src/discipline/build.py working_policy)
  The WORKING.md template keeps all three policies until bootstrap picks one. A repository that records a later policy change as a second bullet also lands here.
  - [x] Nothing to compare: no problem reported _(recommended, built)_
  - [ ] Report a problem asking for exactly one policy
  - [ ] Other:

- [ ] **A38. Is a branch that tracks the default branch under another name treated as the default branch?** — built (task gate-speed/07 · plugins/discipline/src/discipline/build.py push)
  For example, a local `feature` branch tracking `origin/main` would otherwise push into main.
  - [x] Yes: refused unless pushDefault is true _(recommended, built)_
  - [ ] No: only the local branch name counts
  - [ ] Other:

- [ ] **A39. Does build push run a bare `git push`, or name the remote and the upstream branch explicitly?** — built (task gate-speed/07 · plugins/discipline/src/discipline/build.py push; decision 2026-12-14-build-push-names-the-remote-and-upstream-branch-explicitly-r.md)
  What a bare `git push` sends depends on each user's `push.default` setting, so it would behave differently on different machines.
  - [x] git push <remote> refs/heads/<branch>:<upstream>, read from the branch's tracking config _(recommended, built)_
  - [ ] bare git push
  - [ ] Other:

- [ ] **A40. Does the project.json template carry `pushDefault` as a key?** — built (task gate-speed/07 · plugins/discipline/skills/bootstrap/templates/claude/review/project.json)
  The brief says the template gains `commits.push`; `pushDefault` is optional and defaults to false.
  - [x] No: only `push: "user"`; pushDefault is explained in the template's comment and is false when absent _(recommended, built)_
  - [ ] Yes: add `pushDefault: false` to the template
  - [ ] Other:

- [ ] **A41. No `commits` block in project.json skips the policy check, even when WORKING.md says agents commit and push** — built (plugins/discipline/src/discipline/build.py:493)
  Review (behaviour): `policy_problems` returns [] when project.json has no `commits` object (`if not isinstance(project.get("commits"), dict): return []`), and `test_nothing_to_compare_means_no_problem` pins this. The tools still read defaults in that case: `settings()` gives by=user and push=user, and build-loop.js reads `settings.commits.by`/`.push`. Take a repository whose WORKING.md "Git" says "Agents commit and push" and whose project.json has no `commits` block. The build loop silently neither commits nor pushes, and the gate says nothing. That gap between the words and the settings is exactly what proposal §3.6 asks the check to catch. The task brief and the proposal don't name this exception. Assumption a37 covers only a WORKING.md that states no policy or more than one, not a missing setting. The spec now states the exception as settled, without the `(assumed ...)` marker the method requires for builder choices. It may be deliberate, so that repositories set up before `commits` existed don't start failing the gate on upgrade, but nobody has confirmed it.
  - [x] Report a warning when WORKING.md states a policy other than "The user commits" and project.json has no `commits` block. That catches the silent mismatch without breaking upgraded repositories. List the choice in docs/assumptions/gate-speed.md and mark the spec sentence as assumed. _(recommended, built)_
  - [ ] Current: no `commits` block means nothing to check (no problem reported)
  - [ ] Compare the defaults (user, user) with the stated policy, so a WORKING.md that says agents commit fails until `commits` is added (with a CHANGELOG migration note)
  - [ ] Report a warning, not a problem, when a policy is stated but `commits` is absent
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/build.py", "lens": "behaviour", "title": "No `commits` block in project.json skips the policy check, even when WORKING.md says agents commit and push", "unit": "gate"} -->

- [ ] **A42. E10: bootstrap question 1 says to set commits.pushDefault 'only if the user lets agents push the default branch' but never asks that** — built (plugins/discipline/skills/bootstrap/SKILL.md:143)
  Review (ai): Batch 3 question 1 now writes `commits.push`, and its 'Goes into' column says `commits.pushDefault: true` only if the user lets agents push the default branch. Nothing in the question asks this, though. Many projects work directly on the default branch (this repository's WORKING.md says 'Work happens on `main`'). Take a user who picks 'agents commit and push' and works on main. `pushDefault` stays absent (false), so `discipline build push` refuses (build.py push(): 'is the default branch'). build-loop.js:322-329 then stops the whole run after its first commit, in every run. The user chose that agents push and never learned a second setting was needed. Proposal §3.6 only says 'Bootstrap's batch 3 question 1 writes it', which leaves open whether the default-branch permission is asked.
  - [x] Option 2: when the answer is 'agents commit and push', add a follow-up to question 1: may agents push the default branch (recommend no, which keeps the more restrictive default)? Write `commits.pushDefault` and the WORKING.md wording from the answer, and say that with 'no' the build loop's pushes only work on a non-default branch. _(recommended, built)_
  - [ ] Current: question 1 doesn't ask; pushDefault is set only if the user brings it up, otherwise false
  - [ ] When the user picks 'agents commit and push', ask a follow-up: may agents push the default branch? Write `commits.pushDefault` from the answer, and record it in WORKING.md 'Git' too
  - [ ] When agents push but may not push the default branch, have the recommendation say the build loop must run on a branch other than the default
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/skills/bootstrap/SKILL.md", "lens": "ai", "title": "E10: bootstrap question 1 says to set commits.pushDefault 'only if the user lets agents push the default branch' but never asks that", "unit": "method"} -->

- [ ] **A43. What does the loop do when a review-pending task is still pending after this run's review completed (for example, the review loop's maxUnits cap left pairs for later, and the user commits)?** — built (task gate-speed/08 · plugins/discipline/workflows/build-loop.js (pendingTried); docs/SPEC.md Review-pending tasks first)
  The spec says to review them first but not what happens when a completed review leaves pairs due. Stopping rules out an endless loop.
  - [x] Stop the loop and name the task in the result's reviewPending, rather than reviewing it again _(recommended, built)_
  - [ ] Review it again each round until no pairs remain
  - [ ] Ignore it and build on
  - [ ] Other:

- [ ] **A44. With the review off (args.review false), what happens to review-pending tasks?** — built (task gate-speed/08 · plugins/discipline/workflows/build-loop.js (pending computed only when doReview))
  Committing work from an earlier run unreviewed just because this run skips review seemed too far.
  - [x] Leave them as they are and build on, as before this change _(recommended, built)_
  - [ ] Commit them without review when agents commit
  - [ ] Other:

- [ ] **A45. Do review-pending tasks count towards this run's task limit (maxTasks)?** — built (task gate-speed/08 · plugins/discipline/workflows/build-loop.js)
  They were built earlier; the limit and the runs log's tasks list cover what this run started.
  - [x] No: the limit counts only tasks this run starts _(recommended, built)_
  - [ ] Yes
  - [ ] Other:

- [ ] **A46. Which units are reviewed when a pending task has no recorded units?** — built (task gate-speed/08 · plugins/discipline/workflows/build-loop.js)
  Normally the recorded units from `tasks built` are used; this fallback only covers a missing record.
  - [x] The units of its pending (unit:lens) pairs _(recommended, built)_
  - [ ] The units of its owned paths (units_of(owns))
  - [ ] Other:

- [ ] **A47. When a review-pending task's units are held by a live review run, what does the build loop do with it that round?** — built (task gate-speed/08 · plugins/discipline/workflows/build-loop.js (held); plugins/discipline/src/discipline/tasks.py (pending_entry))
  review-loop#1: two review loops must not work on one unit; the spec doesn't say whether the round waits or builds on. Ready tasks on held units wait already.
  - [x] Leave it to that run (tagged reviewing in build plan) and build on with tasks on other units _(recommended, built)_
  - [ ] Stop the loop until the review run marks
  - [ ] Leave it out of reviewPending entirely
  - [ ] Other:

- [ ] **A48. Review-pending tasks are reviewed even while another review run holds their units, so two review loops run on the same units** — built (plugins/discipline/workflows/build-loop.js:376)
  Review (behaviour): When a review-pending task's units are held by a live review run, the spec doesn't say whether the build loop's round waits for that run or builds on. Filed as docs/assumptions/gate-speed.md#a47.
  - [x] Leave the task to that run (build plan tags it with `reviewing`) and build on with tasks on other units _(recommended, built)_
  - [ ] Stop the loop until the review run marks
  - [ ] Leave it out of reviewPending entirely
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/workflows/build-loop.js", "lens": "behaviour", "title": "Review-pending tasks are reviewed even while another review run holds their units, so two review loops run on the same units", "unit": "review-loop"} -->

- [ ] **A49. Held review-pending tasks are missing from the result when the loop ends with nothing to build** — built (plugins/discipline/workflows/build-loop.js:383)
  Review (behaviour): How should the build loop's result report review-pending tasks it skipped because a live review run holds their units, when the loop stops in that round? The spec only says such a task is left to that run (assumption gate-speed#a47).
  - [x] A separate `reviewHeld` list of ids in the result, plus the stop message naming each held task and the units its review run holds (e.g. "nothing left to build; invoicing/01 awaits the review run on billing") _(recommended, built)_
  - [ ] Add them to the existing `reviewPending` list in the result. That list currently means "still pending after this run reviewed it", so the two cases would be mixed together.
  - [ ] Name them only in the stop message, with no field in the result
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/workflows/build-loop.js", "lens": "behaviour", "title": "Held review-pending tasks are missing from the result when the loop ends with nothing to build", "unit": "review-loop"} -->

- [ ] **A50. What may a new unit added by a task that doesn't own units.json contain?** — built (task gate-speed/09 · plugins/discipline/src/discipline/tasks.py (units_change_refusal, NEW_UNIT_KEYS); docs/SPEC.md 'New files and units.json')
  The brief says 'a new unit whose paths match only them'. Context and exclude point at other files, so I counted them as the kind of change that needs ownership.
  - [x] Only id, include and lenses (no exclude or context) _(recommended, built)_
  - [ ] Any keys, as long as its include paths cover only added files
  - [ ] Other:

- [ ] **A51. Is an added path that matches none of the task's new files allowed?** — built (task gate-speed/09 · plugins/discipline/src/discipline/tasks.py units_change_refusal)
  A path that matches nothing technically covers 'only them', but it covers nothing, so it isn't the change the allowance is for.
  - [x] Refused ('covers no file the task added') _(recommended, built)_
  - [ ] Allowed, since it matches nothing outside the task's files
  - [ ] Other:

- [ ] **A52. Is a units.json rewrite that adds no path (reformatting only) allowed?** — built (task gate-speed/09 · plugins/discipline/src/discipline/tasks.py units_change_refusal)
  Reformatting a shared file causes merge conflicts and isn't an 'adds paths' change.
  - [x] Refused ('it adds no paths') _(recommended, built)_
  - [ ] Allowed, because the JSON content is unchanged
  - [ ] Other:

- [ ] **A53. Is reordering existing units allowed?** — built (task gate-speed/09 · plugins/discipline/src/discipline/tasks.py units_change_refusal)
  Unit order decides which unit a file belongs to (`unit_of` takes the first match), so a reorder can move other files between units.
  - [x] Refused ('it reorders units') _(recommended, built)_
  - [ ] Allowed if no paths changed
  - [ ] Other:

- [ ] **A54. Does the allowance also apply to the `build integrate` check (`build.strays`) of what changed meanwhile?** — built (task gate-speed/09 · plugins/discipline/src/discipline/tasks.py not_allowed(new_units=...))
  The brief names only `tasks built --strict`. In strays the change comes from others, and build.py is outside this task's paths.
  - [x] No, only to verifying a task (`tasks built --strict`) _(recommended, built)_
  - [ ] Yes, in both places
  - [ ] Other:

- [ ] **A55. A task that doesn't own units.json can pick which lenses review its own new code, including none** — built (plugins/discipline/src/discipline/tasks.py:839)
  Review (security): units_change_refusal accepts a new unit as long as its keys are within NEW_UNIT_KEYS. It never looks at the values of `lenses`. A builder confined to its paths can therefore put its new files in a new unit with `"lenses": []` or `["simplicity"]`. The files are then covered, so the gate's coverage check passes, and `lenses check` only refuses lenses the profile turns off, so it passes too. But the code is never reviewed by security, or by anything at all, and the task counts as done once its (zero) lenses are reviewed. The reorder check only compares the order of the old units, so the new unit can also be inserted ahead of an existing unit whose glob already covered those files. `review.unit_of` takes the first match, so the files leave that unit's lenses and context. For an existing unit, the brief and SPEC §'New files and units.json' say changing lenses needs ownership. For a new unit, neither says what its lenses may be (assumption a50 only settles which keys it may have), so this is a question rather than a defect.
  - [x] Option 2, the restrictive one, which can be loosened later. Refuse with 'new unit X leaves out lenses …' or 'X takes F from unit Y'. Add tests for lenses: [], a subset of the lenses, and a new unit inserted ahead of a covering unit. _(recommended, built)_
  - [ ] Current: any lenses value, at any position
  - [ ] A new unit's lenses must equal the units.json top-level lens list (every lens in use), and an added path may not take a file away from the unit that covered it at base (unit_of over the base units); anything narrower needs ownership
  - [ ] A new unit's lenses must be a non-empty list, with no other limit
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/tasks.py", "lens": "security", "title": "A task that doesn't own units.json can pick which lenses review its own new code, including none", "unit": "records"} -->

- [ ] **A56. Should `build commit` also run the gate command from before the change (the base of the batch's earliest task), or the working tree's gate?** — built (task gate-speed/10 · plugins/discipline/src/discipline/build.py commit (unchanged); docs/SPEC.md §6.3)
  The brief names verification and review only. Four existing build and gate-cache tests pin the commit to the working tree's gate. Using the base at commit would also judge the fixer's later code changes by the old gate.
  - [x] Keep the working tree's gate at commit; only `tasks built` (verification) and the review use the base's _(recommended, built)_
  - [ ] Use the base of the task that started first in the batch at commit too
  - [ ] Other:

- [ ] **A57. What happens when units.json, the profile or project.json (or the `gate` key) is absent at the base?** — built (task gate-speed/10 · review.config_at, review.gate_settings_from, lenses.checklist_text; docs/SPEC.md §6.3)
  Otherwise the task that first sets up the gate could never be verified. An affected gate absent at the base falls back to the full gate, which is the safe direction.
  - [x] Use the working tree's, since nothing earlier judged anything; but an `affectedGate` or `smoke` absent at the base stays absent _(recommended, built)_
  - [ ] Refuse: the task can't be verified or reviewed until the configuration exists in a base
  - [ ] Other:

- [ ] **A58. Which lenses does a unit get when it doesn't exist at the base (added by the change)?** — built (task gate-speed/10 · review.unit_at)
  Task 09 lets a task that doesn't own units.json add a unit only if it has every lens. A task that owns units.json could otherwise pick a new lens for its own code.
  - [x] Its own lenses, limited to those the base's units.json lists; a lens new in the change applies from the next review _(recommended, built)_
  - [ ] Every lens the base's units.json lists
  - [ ] Its own lenses as written
  - [ ] Other:

- [ ] **A59. Which edits make `review context` say "This change edits the checks themselves" for a unit?** — built (task gate-speed/10 · review.checks_edited; trace.context_markdown)
  A unit shouldn't be told its checks changed because another unit's lenses did.
  - [x] Only the unit's own checks: its entry in units.json (not paths added only for coverage), the profile's lens settings, the checklists and overlays of its lenses, the review context, and the gate commands _(recommended, built)_
  - [ ] Any check file that differs anywhere
  - [ ] Other:

- [ ] **A60. When does a unit stop being judged by its base's checks?** — built (task gate-speed/10 · review.review_units; decision docs/decisions/2026-12-14-a-unit-is-judged-by-the-checks-of-its-base-until-its-change-.md)
  Taken literally, the rule deadlocks: a unit whose only change is to its checks has nothing stale under its base, so it is never reviewed again and its base never moves.
  - [x] Once every pair under the base's lenses and context has been reviewed; after that the working tree's checks apply, so a lens the change adds is due next (reviewed in full) _(recommended, built)_
  - [ ] Always the base until the task is done or the unit is marked
  - [ ] Other:

- [ ] **A61. Which tree do the fixer's gate commands in `review plan` come from?** — built (task gate-speed/10 · review.plan_gate_base)
  The plan has a single `project` for the whole run. The brief ties the gate commands to tasks.
  - [x] The base of the unfinished task that started first among the selected units' tasks; the working tree's when no task covers them _(recommended, built)_
  - [ ] The oldest base among all selected units, including ones changed by hand outside a task
  - [ ] Other:

- [ ] **A62. How do reviewers read `.agents/review-context.md` from the base?** — built (task gate-speed/10 · review.cmd_specifics; workflows/review-loop.js; README command table)
  The plugin's lens checklists (agents/, outside this task) still say to read the file, so the prompt tells reviewers to use the command's output instead.
  - [x] A new command, `discipline review specifics [--unit U ...]`, and prompts that tell reviewers to use its output in place of the file _(recommended, built)_
  - [ ] Prompts that tell reviewers to run `git show <tree>:.agents/review-context.md`
  - [ ] Other:

- [ ] **A63. With `build stamp --none "<reason>"` when the records show checks did run on the tree, what is printed?** — built (task gate-speed/11 · plugins/discipline/src/discipline/build.py `stamp`; docs/SPEC.md §6.1 `Verified:` bullet)
  The brief says stamp reports what the records show; it doesn't say what happens when the person's reason contradicts them.
  - [x] Print the checks that ran and say on standard error that the reason wasn't used (the records win) _(recommended, built)_
  - [ ] Print `none (<reason>)` as the person asked
  - [ ] Refuse with exit 2
  - [ ] Other:

- [ ] **A64. Which tree does `build stamp` report on?** — built (task gate-speed/11 · plugins/discipline/src/discipline/build.py `stamp`)
  The gate and its cache key on the working tree, so a person with unstaged changes gets a stamp for the working tree.
  - [x] The working tree as it is (the tree the gate runs on) _(recommended, built)_
  - [ ] The staged index (what `git commit` takes)
  - [ ] Other:

- [ ] **A65. When does `build stamp` say `review`?** — built (task gate-speed/11 · plugins/discipline/src/discipline/build.py `stamp`)
  The spec doesn't say how a person's commit shows it was reviewed.
  - [x] When every unit the tree changes since HEAD has every lens current in the ledger at its content (a baseline doesn't count); with no unit changed, never _(recommended, built)_
  - [ ] When the review loop ran at any time since HEAD
  - [ ] Other:

- [ ] **A66. When does `build commit` add `affected`?** — built (task gate-speed/11 · plugins/discipline/src/discipline/build.py `affected_verified`)
  The brief says `affected` for the batch's per-task checks. A cached affected pass isn't logged, so it isn't seen.
  - [x] When the latest passing verification (runs.jsonl, step verify) of any task in the commit, since it started, ran the affected gate _(recommended, built)_
  - [ ] When the batch holds more than one task
  - [ ] A new task front-matter field recording the scope
  - [ ] Other:

- [ ] **A67. How are odd values read: `none` next to other names, unknown names, a line naming nothing, reasons with parentheses?** — built (task gate-speed/11 · plugins/discipline/src/discipline/trace.py `parse_verified`; build.py `verified_value`)
  The brief asks for parsing tests (case, extra spaces, `none` with and without a reason) but doesn't define the edge cases.
  - [x] `none` beside other names reads as `none`; unknown names are kept; an empty line counts as no line; reasons the tools write are kept to one line with parentheses turned into brackets _(recommended, built)_
  - [ ] Any malformed line counts as no line
  - [ ] Other:

- [ ] **A68. Which commits does the retro `verified` signal count, and how many does the share need?** — built (task gate-speed/11 · plugins/discipline/src/discipline/signals.py `verified`; docs/SPEC.md §6.1)
  Counting history from before a project stamped would make the share meaningless.
  - [x] Commits (merges aside) from the first one carrying a `Verified:` line; the share needs 5 commits _(recommended, built)_
  - [ ] All commits since `commits.since`
  - [ ] All commits
  - [ ] Other:

- [ ] **A69. Does the `discipline check` warning cover commits made before this feature existed?** — built (task gate-speed/11 · plugins/discipline/src/discipline/build.py `unstamped_commits`; check.py)
  The brief says 'like the existing trailer warning'. It is a warning, never a failure.
  - [x] Yes, every commit since `commits.since`, like the trailer warning (in this repository: 39 commits since 2026-12-01) _(recommended, built)_
  - [ ] Only from the first stamped commit on
  - [ ] Other:

- [ ] **A70. How is `smoke.timeout` set, when `smoke` is a command?** — built (task gate-speed/12 · plugins/discipline/src/discipline/tasks.py smoke_settings/smoke_problems; template project.json _comment; docs/SPEC.md "The smoke command")
  The brief says `smoke` is a command and also names `smoke.timeout`. Accepting both forms keeps a plain string valid.
  - [x] `smoke` is a string (default 300 s) or an object {"command", "timeout"} _(recommended, built)_
  - [ ] A sibling key `smokeTimeout` next to a string `smoke`
  - [ ] `smoke` must always be an object
  - [ ] Other:

- [ ] **A71. Is a smoke pass reused on the same code, like the gate's cached pass?** — built (task gate-speed/12 · tasks.run_smoke; build.commit; docs/SPEC.md "The smoke command")
  The smoke checks the started product, which depends on more than the code. The brief says the commit runs it after the gate. The cost is that it runs twice per task (verify and commit).
  - [x] Never reused: it runs at every `tasks built --strict` and every `build commit` _(recommended, built)_
  - [ ] Reused on the same code tree and command, like the gate
  - [ ] Other:

- [ ] **A72. Does `tasks built` run the smoke without `--strict`?** — built (task gate-speed/12 · tasks.built)
  The build loop always uses --strict. A person's own `tasks built` skips the smoke, but the commit still runs it.
  - [x] Only with --strict (the brief's words); with or without --affected _(recommended, built)_
  - [ ] Always when the gate runs
  - [ ] Other:

- [ ] **A73. What happens to processes the smoke command leaves running?** — built (task gate-speed/12 · tasks.run_smoke / _stop_group)
  A server left running would hold its port and break the next run. Daemons that detach (docker compose -d) escape the group and are the project's to clean up.
  - [x] Its whole process group is killed when it ends (and at the timeout) _(recommended, built)_
  - [ ] Leave them running
  - [ ] Other:

- [ ] **A74. Is a commit refused by the smoke command repaired like a failing gate in the build loop?** — built (task gate-speed/12 · plugins/discipline/workflows/build-loop.js closeBatch, batchRepairPrompt; build.SMOKE_FAILS)
  The brief says a smoke failure fails like the gate. The repair prompt says the gate or the smoke command failed.
  - [x] Yes: the same one batch repair, triggered by `nothing committed: the smoke command` _(recommended, built)_
  - [ ] No repair: the loop stops as for other commit failures
  - [ ] Other:

- [ ] **A75. Which kinds of product does bootstrap ask about smoke for?** — built (task gate-speed/12 · plugins/discipline/skills/bootstrap/SKILL.md batch 2 row 7b)
  The brief lists web apps, services, mobile and desktop apps. A CLI run is one of the stack examples, but cli is not in the bootstrap list. This is wording and easy to change.
  - [x] web-app, backend-service, public-api, internal-tool, mobile-app, desktop-app (not library, static-site, data-pipeline, cli) _(recommended, built)_
  - [ ] Also cli
  - [ ] Other:

- [ ] **A76. Do smoke rows in runs.jsonl keep their step (verify or commit)?** — built (task gate-speed/12 · tasks.run_smoke; build.affected_verified; signals.quality (not changed))
  With the step kept, retro's first-time quality (signals.py, outside this task) can count a smoke row as a task's first verify or commit row when the gate's pass was reused and logged nothing.
  - [x] Keep the step; build.affected_verified ignores smoke rows _(recommended, built)_
  - [ ] Log them with step "" so step-based signals never see them
  - [ ] Other:

- [ ] **A77. A `smoke` object with a timeout but no command passes `discipline check` and silently turns the smoke command off** — built (plugins/discipline/src/discipline/tasks.py:737)
  Review (behaviour): Should `discipline check` reject a `smoke` object that has settings (a `timeout`) but no `command`? The spec only says an absent, null or empty `smoke` means no smoke command.
  - [x] Report it as a problem. `{}`, `{"command": ""}` and an absent `smoke` stay the explicit ways to have no smoke. A misspelt key is already reported as unknown, so it is not reported twice. _(recommended, built)_
  - [ ] Accept it silently, which turns smoke off (the current behaviour).
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/tasks.py", "lens": "behaviour", "title": "A `smoke` object with a timeout but no command passes `discipline check` and silently turns the smoke command off", "unit": "gate"} -->

- [ ] **A78. When another task is committed while one waits for approval, should the waiting task's records under docs/ (its task file, spec edits, decisions) go into that commit?** — built (task gate-speed/13 · plugins/discipline/src/discipline/build.py waiting_aside / set_aside)
  Records are not code, the gate ignores them, and files like docs/SPEC.md are shared with other tasks, which makes setting them aside fragile.
  - [x] Yes: only its code (files under its own paths) is set aside; its records go in with the other commit _(recommended, built)_
  - [ ] Set aside its records too, so nothing of it is committed before approval
  - [ ] Other:

- [ ] **A79. What change after approval means it has to be approved again?** — built (task gate-speed/13 · plugins/discipline/src/discipline/tasks.py approval_current)
  The brief says 'a tree changed after approval'. The gate's own run log is a record, so counting records would void every approval as soon as the commit's gate ran.
  - [x] Any change to code anywhere in the working tree; records (docs/, .agents/, .claude/review/) may change _(recommended, built)_
  - [ ] Only changes to the task's own files or units
  - [ ] Any change at all, records included
  - [ ] Other:

- [ ] **A80. Does a waiting task's approval have to come after its review?** — built (task gate-speed/13 · plugins/discipline/src/discipline/build.py approve)
  The spec doesn't say. Allowing it is harmless because any code change afterwards needs a fresh approval.
  - [x] No: approval is accepted at any time once the task is built; review fixes that change code then need a new approval _(recommended, built)_
  - [ ] Refuse approval until the task's units are reviewed
  - [ ] Other:

- [ ] **A81. How does the tool know a waiting task has been committed, including when a person commits it by hand?** — built (task gate-speed/13 · plugins/discipline/src/discipline/tasks.py committed_build)
  A person's own commit without a Task: trailer leaves the task shown as waiting until someone approves it.
  - [x] A commit (among the newest 500) names it in a Task: trailer and contains its task file with the same built stamp _(recommended, built)_
  - [ ] A new committed: field written into the task file by build commit
  - [ ] Compare commit time with the built stamp
  - [ ] Other:

- [ ] **A82. While a task waits for approval, may an exclusive task, or one whose paths overlap the waiting task's, start?** — built (task gate-speed/13 · plugins/discipline/src/discipline/tasks.py plan and start)
  Its uncommitted work stays in the tree. A task building over those files would mix its changes with work nobody has approved yet.
  - [x] No: a waiting task keeps its paths claimed, so overlapping and exclusive tasks wait _(recommended, built)_
  - [ ] Yes: only tasks that depend on it wait
  - [ ] Other:

- [ ] **A83. When the full gate or smoke command fails at the commit of tasks a person approved, does an agent repair it?** — built (task gate-speed/13 · plugins/discipline/workflows/build-loop.js closeBatch)
  Review finding review-loop#2. A repair changes code in an area that needs a person, which voids the approval (a79); the spec doesn't say whether an agent may repair approved work.
  - [x] No: nothing is repaired or committed, the tasks stay built, reviewed and approved, the failure names the gate output, and the loop stops for a person to fix it (and approve the fix) _(recommended, built)_
  - [ ] Repair it as for any batch, then leave the tasks waiting for a new approval
  - [ ] Other:

- [ ] **A84. Which agents may record a person's approval of a task that needs one?** — built (task gate-speed/13 · plugins/discipline/hooks/readonly_guard.py decide)
  Review finding review-loop#3. Approval records git's user.name, so any agent running it forged a person's approval. Built as the most restrictive option; it matches the command anywhere in a subagent's shell command.
  - [x] None: the read-only guard denies the approve command to every subagent (any agent_type), even where a command only mentions it; only the main session may run it _(recommended, built)_
  - [ ] Deny it only to the build loop's builders and the review loop's agents
  - [ ] Other:

- [ ] **A85. After an interrupted commit, what happens to a set-aside file someone changed before it was put back?** — built (task gate-speed/13 · plugins/discipline/src/discipline/build.py restore_aside)
  Review finding records#2. Putting the snapshot back silently overwrote edits made after the interruption.
  - [x] Keep their version, put back the others, and name the kept files with the command that restores the set-aside version _(recommended, built)_
  - [ ] Refuse to put anything back until they resolve it
  - [ ] Other:

- [ ] **A86. An approved task whose commit gate fails gets a batch repair that voids its approval, then is reopened as `building`, and the stop blames the gate** — built (plugins/discipline/workflows/build-loop.js:352)
  Review (behaviour): Whether an agent may repair approved work when the full gate or smoke command fails at its commit. A repair changes code in an area that needs a person, and under a79 that voids the approval. Recorded as docs/assumptions/gate-speed.md#a83.
  - [x] No repair. Nothing is committed, the tasks stay built, reviewed and approved, the failure names the gate output, and the loop stops for a person _(recommended, built)_
  - [ ] Repair it as for any batch, then leave the tasks waiting for a new approval
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/workflows/build-loop.js", "lens": "behaviour", "title": "An approved task whose commit gate fails gets a batch repair that voids its approval, then is reopened as `building`, and the stop blames the gate", "unit": "review-loop"} -->

- [ ] **A87. Nothing stops an agent other than the builder from running `discipline build approve`, so the person-only gate rests on agent restraint, and the forged approval carries the git user's name** — built (plugins/discipline/hooks/readonly_guard.py:56)
  Review (security): Which agents the guard stops from running the approve command. Built as the most restrictive interim rule: it is denied to every subagent (any agent_type), even when the command only mentions it, for example in a heredoc. The main session may still run it. Recorded as docs/assumptions/gate-speed.md#a84.
  - [x] Deny it to every subagent wherever the command appears; only the main session may run it _(recommended, built)_
  - [ ] Deny it only to the build loop's builders and the review loop's agents
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/hooks/readonly_guard.py", "lens": "security", "title": "Nothing stops an agent other than the builder from running `discipline build approve`, so the person-only gate rests on agent restraint, and the forged approval carries the git user's name", "unit": "review-loop"} -->

- [ ] **A88. A stale aside.json from an interrupted commit silently overwrites later edits to the waiting task's files at the next `build commit` or `build cleanup`** — built (plugins/discipline/src/discipline/build.py:142)
  Review (behaviour): What happens to a set-aside file that someone changed after an interrupted commit, before it is put back. Recorded as docs/assumptions/gate-speed.md#a85.
  - [x] Keep their version, put the other files back, and name the kept files with the git restore command that brings back the set-aside version _(recommended, built)_
  - [ ] Refuse to put anything back until they resolve it
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/build.py", "lens": "behaviour", "title": "A stale aside.json from an interrupted commit silently overwrites later edits to the waiting task's files at the next `build commit` or `build cleanup`", "unit": "records"} -->

- [ ] **A89. Should this repository get an `affectedGate` now, so that `build.batch` 3 actually batches?** — built (task gate-speed/06 · .claude/review/project.json; .agents/STATUS.md (Follow-ups); CLAUDE.md (Build loop, Batches))
  §Q-a 3 asks to try batch 3 here. The stack is standard-library unittest, with no tool that knows which tests a change affects, and proposal §4 turned down hand-kept maps because they can pass broken code.
  - [x] No `affectedGate` for now: `build.batch` is 3, but batches stay one task; STATUS records why and the options _(recommended, built)_
  - [ ] A hand-kept map from changed modules to test modules in the affectedGate command
  - [ ] Add a dev-only `pytest --testmon` as the affected gate
  - [ ] Other:

- [ ] **A90. Should the gate-speed text in CLAUDE.template.md and the WORKING.md template reach existing repositories through upgrade?** — built (task gate-speed/06 · CHANGELOG.md 0.7.0 Migration, last bullet; plugins/discipline/skills/bootstrap/templates/)
  The lines only describe behaviour the tools already have, so leaving them out breaks nothing.
  - [x] Optional: the migration note says to merge the new template lines by hand if wanted _(recommended, built)_
  - [ ] Required migration steps
  - [ ] Other:

- [ ] **A91. Where in the spec should units that always need a person live?** — built (task gate-speed/06 · docs/SPEC.md §6.4)
  Step 13 left no spec text. It is about approval, not the feedback loop or the gate, so it got its own section beside §6.2 and §6.3.
  - [x] A new section, docs/SPEC.md §6.4 _(recommended, built)_
  - [ ] Another bullet under §6.1 with the other gate-speed rules
  - [ ] Other:

## Settled
