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

## Settled
