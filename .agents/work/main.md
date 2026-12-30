---
branch: main
started: 2026-12-01
who: maintainer              # the person (and their sessions) working on this branch
roadmap: 0.6.0               # the roadmap item from STATUS.md, with its proposal
owns: [plugins/discipline/]   # the directories this branch changes; others don't edit them meanwhile
---

# Work on `main`

<!-- This branch's continuation point and state. The shared roadmap and open questions are in
.agents/STATUS.md; `discipline work --list` shows every branch's front matter (who, roadmap, owns).
Update the continuation point after every step. When the
branch is merged: move what was done to HISTORY.md, anything still open to STATUS.md, then delete
this file. Budget: 80 lines. -->

## Continuation point (start here)

<!-- The next concrete step, precise enough that a fresh session can start on it without asking. -->
0.7.0 released (tagged 2026-12-14; gate-speed and the feedback loop; all assumptions confirmed).
0.7.1 released 2026-12-16; it fixes a user's report: a build-loop commit waited forever for a
review of a unit whose only change was a generated (globalExclude'd) file; plus the same class found by
a sweep (units_touched: lens context, overlapping units; a batch with no units starts no review). The
rest of the sweep is in STATUS follow-ups. docs/proposals/accept-to-build.md (0.8.0) accepted 2026-12-16 with
all recommendations; built by the build loop 2026-12-16 (all 5 tasks committed;
0.8.0 tagged 2026-12-17; 0.8.1 (docs: how often the gate runs, the affected-gate example) tagged the same day, both awaiting the maintainer's push); 24 assumptions open in docs/assumptions/accept-to-build.md. commit-stops.md and batch-checks.md (checks sized to the change inside a batch; 2026-12-17) wait for answers to §Q. This repo's affectedGate is .github/affected.py (2026-12-17), so build.batch 3 is in effect. A pushed v* tag now drafts a GitHub release (.github/workflows/release.yml,
checked by .github/release.py); first used for 0.7.1. 0.7.2 (released 2026-12-16): records quote the user only where the
words add something (maintainer feedback). Open for the maintainer: the evals
proposal (later); docs/proposals/harness-independence.md (2026-12-28: harness-agnostic DAG runner; SPEC §0 changed by decision 2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness) accepted 2026-12-28 (2f573c0); build loop run wf_49418632-a23 (2026-12-28) sliced phase 1 (tasks 01-05, committed d50e3db) and built 01-03, then stopped before committing: task 02's step timing used Date.now(), which Claude Code's workflow runtime forbids, so its review loop crashed. Fixed (steps untimed, assumption a12; tests/run_workflow.js now forbids Date too, added to task 02's paths); a second run (wf_572a275f-4aa) failed at once on the session's stale workflow scripts; after /reload-plugins, run wf_8f108d1e-f27 (2026-12-28) settled a1-a9, a11, a12 and reviewed the batch (7 findings fixed, delta clean) but marked only gate/method/packaging: diff reviewers listed big changed files they read only the diff of as `skipped`, so review-loop, feedback, cli stayed unmarked and the commit was refused. Fixed in prompt.py reviewer_prompt and review-loop.js's schema (a skip in a diff review = an unread change; a13, SPEC §6.6); gate passes (838 tests). Next: reload the plugin (review-loop.js changed), then the build loop reviews and commits accept-to-build/05 and harness-independence/01-03, then builds 04-05. 2026-12-28 the maintainer answered every open question (recommended everywhere): accept-to-build a1-a24 and harness-independence a13 confirmed, a10 answered 'change it' (lenses become project-owned config; written as docs/proposals/project-owned-lenses.md, status proposal, §Q 1-4 open); commit-stops.md and batch-checks.md §Q answered in Q-a (not accepted yet; commit-stops targets 0.9.0). 26 answers wait for /discipline:answers (the build loop's first round does it). 2026-12-29: after /reload-plugins, build loop run wf_b6b41e9e-deb started (processes the answers, reviews and commits the batch, builds 04-05); the plugin/tests files changing meanwhile are its work. project-owned-lenses §Q answered in Q-a (format open: the maintainer prefers YAML; I recommended YAML for human-edited configs via a strict stdlib subset parser, as a separate 'configs in YAML' proposal built first; awaiting their yes). Decision 2026-12-29-the-next-release-is-0-9-0-with-no-intermediate-releases: everything goes into one 0.9.0. Run wf_b6b41e9e-deb stopped at commit again: review-loop's base tree was lost (made in another clone; pins are local) and units with lens context weren't recovered, so it got full reviews too large to finish; fixed in review.py recover_bases/cmd_plan (per-lens hashes with context; regression test). Answers weren't processed because the ticks were uncommitted: committed b74dcbf (records only, gate run on that tree). Run 4 (wf_845c58a7-ebb) settled accept-to-build a1-a24 (decision 2026-12-29-the-maintainer-confirms-the-accept-to-build-assumptions-as-b) but reviewed nothing: my hand-run `discipline review plan` had left an unfinished run holding review-loop (released by setting run.json finished = started, as the CLI does for a run that stops early). Follow-up: `review plan` has no dry run, so checking a plan holds units for 3 h. harness-independence phase 1 is built and committed (61126dc 01-03, 5bc17bb 04, e9be865 05; full gate after the loop: 871 tests OK). a13 settled; a10 answered (lenses become project-owned config) but unsettled on purpose: `assumptions settle` can only turn a changed answer into a task, and the change is docs/proposals/project-owned-lenses.md (not accepted; its config format waits for the maintainer's YAML answer) - settle a10 when that proposal is accepted (follow-up: let settle point a changed answer at a proposal). 12 assumptions open for the maintainer (harness-independence a14-a24 and one more). Nothing pushed; no release until 0.9.0 (decision 2026-12-29). Its answers step settled a13 (decision 2026-12-29-a-diff-review-s-skips-are-only-changed-files-whose-changes-w, SPEC §6.6 marker removed) and left a10 for a session with the maintainer: its answer is 'changed', so settle wants a task, but a task under project-owned-lenses (not accepted) would be built at once (an answer's task needs no accepted proposal) and would stop the loop slicing that proposal later; the change is the proposal itself. Ask: settle a10 pointing at project-owned-lenses with no task (needs a settle option, e.g. --via-proposal), or re-tick it as confirmed with the proposal recorded in the decision. 2026-12-30: docs/proposals/configs-in-yaml.md written (YAML for edited configs, strict stdlib subset parser, ~13 h, before project-owned-lenses); maintainer answered its §Q (all recommended; not yet accepted) and the 12 open assumptions: all confirmed except harness-independence#a15, changed to its own setting `retro.escapedDays` (90 days); a20 kept, revisit after phase 2 (STATUS). project-owned-lenses Q1 is now YAML, `.agents/lenses.yaml`. configs-in-yaml accepted (829dcf6); settle-via-proposal (A10's settle option, maintainer's choice) written and accepted. 2026-12-30 build loop answers step: settled harness-independence a14-a24 and general a4 (11 decisions dated 2026-12-30, SPEC §6.1 markers replaced); a15 (changed) became task harness-independence/06 (retro.escapedDays, 90 days). Next: the build loop slices configs-in-yaml and settle-via-proposal and builds them with 06; settle a10 with --via-proposal project-owned-lenses once built. Build loop run wf_e821512e-7cf (2026-12-30) sliced configs-in-yaml (01-06, 2aa40e5) and settle-via-proposal (01, b741a50), built harness-independence/06 (a15, uncommitted) and stopped on configs-in-yaml/01: yamlconf.py and its tests were in no review unit and units.json isn't in the task's owns; I added them to the records unit (uncommitted, check clean). Follow-up: slicing could add new files to units. Run wf_fc9ed978-3c6 started to verify 01, review and commit the batch and build the rest; the plugin/tests/docs files changing meanwhile are its work. Run wf_fc9ed978-3c6 refused to commit 05/06 while 01 was building, and its review marked records (with yamlconf.py newly added to it) from an empty diff: the base, pinned by run 1's review of 06, already held 01's files. Fixed in review.py (newly_covered/tree_without: files a unit took in after its base are diffed as added; 32d3c3b, gate 873 OK); the bogus records rows removed; 01 verified by me without --strict (its only strict refusal was run 1's legitimate review rows for records). Next: build loop reviews and commits 05/06/01, builds the rest. Follow-up: the loop doesn't resume a building task before committing others. Run wf_fe326a16-3d0 committed 05, 06, configs-in-yaml/01 (443d51d) and stopped on 02 for the same reason as 01 (new config.py/test_config.py in no unit; builders can't edit units.json): I added them to records and 02 passed --strict. Run wf_27f2804f-e1a started for the rest. Follow-up to propose: `tasks built` (or the builder's guard) should let a task add its own new files to a unit (a pure addition SPEC §6.1 already accepts), so these stops end. Run wf_27f2804f-e1a committed configs-in-yaml/02 (f84d2dc) and stopped on 03: it must rewrite three tests in test_config.py (owned by 04, unordered with 03). I widened 03's owns by test_config.py, made 04 depend on 03, set 03 back to ready (nothing built). Run 5 started. Run wf_aae496ac-3f7 built configs-in-yaml/03 (uncommitted, open batch) and stopped on 05: init writing YAML breaks the test helpers (test_team Repo, test_tasks TaskRepo and ~10 modules read the JSON configs), outside 05's owns. I added task configs-in-yaml/07 (test helpers read/write configs by name; exclusive; brief written by me) and made 05 depend on it; 05 set back to ready (nothing built). Run 6 started. docs/proposals/tasks-cover-their-files.md written 2026-12-30 at the maintainer's request (`discipline review cover`, run by `tasks built` for a task's new uncovered files; ~4 h; §Q 1-2 open); widened at their answer (Q2 b: also loop-widening of paths with an assumption, and refusing unordered overlapping tasks), answered and accepted (d7c9a99, 43eda31). Run wf_f1efa42f-3c9 built configs-in-yaml/07 (uncommitted, batch with 03) and stopped on 05 again (README template link, units.json lenses.json->yaml entry, 47 tests in test_config/test_tasks/test_checks_from_base/test_team). I widened 05's owns by .claude/review/units.json (the rest were already in it), re-confined with `build prepare 05 --resume`, the builder found 05 already done; I verified it without --strict (its only refusal: run 6's legitimate review rows from reviewing 07 while 05 was mid-build). 03 and 07 reviewed, uncommitted; run 7 started to review 05 and commit the batch. Follow-up (STATUS): the loop reviews a closed batch while another task's unverified edits are in the tree. Then settle harness-independence#a10 with --via-proposal project-owned-lenses. 2026-12-30 answers step: a10's decision written (2026-12-30-overrides-rules-stays-built-in-only-until-project-owned-lens, SPEC §6.7 marker replaced) but not settled: settle still wants --owns until settle-via-proposal/01 (ready) is built; then `discipline assumptions settle harness-independence#a10 --decision docs/decisions/2026-12-30-overrides-rules-stays-built-in-only-until-project-owned-lens.md --via-proposal project-owned-lenses`. 6 new assumptions open (configs-in-yaml a1-a5, harness-independence a25). Review run 1798648895408 (configs-in-yaml/02 batch): all 17 findings fixed by its fixer, affected gate OK, uncommitted (the loop commits). docs/.allmend, docs/AGENTS.md, docs/Inbox.md,
docs/templates/, docs/views/ are the maintainer's, git-ignored. Git identity set locally.

## In progress

<!-- The step being worked on now and the files it touches: written before the step starts, set back to
"nothing" when it is done. A session that finds a step here knows the last one stopped in the middle
of it, and checks those files for half-done edits before going on. -->
nothing

## Goal of this branch

<!-- The roadmap item(s) from STATUS.md this branch delivers, with the proposal and who asked. -->
Roadmap item 1, 0.6.0 (`CHANGELOG.md`): tasks in `docs/tasks/`; assumptions as Markdown checklists in
`docs/assumptions/<proposal>.md` ("build the recommendation, record the assumption, raise it to the
user"; blocking only at a very high bar); the review loop builds non-blocking questions; one path from
answer to task for both loops. Plus: this repository set up on discipline itself (the maintainer asked
for the "meta improvement", 2026-12-01).

## State

- Follow-ups found while building are in `.agents/STATUS.md`, "Follow-ups and known issues".

- **Done (2026-12-01):** build-workflow/01-07 and traceability/01-04, built and reviewed (runs
  wf_7d2333cc-dcd and wf_5dd787b0-f00: 29 findings, 28 fixed, 1 rejected, 2 assumptions); both proposals built.
- **Done on this branch:** 0.6.0 built; discipline set up on itself; first self-review run
  (wf_32cde5ac-576): 28 findings, 23 fixed, 3 rejected with reasons, 2 built as assumptions;
  `make check` passes (189 tests, also on Python 3.10); committed (d5faacc). README rewritten
  and reviewed (1 finding, fixed: the gate rule was stated as a guarantee).
- **Uncommitted:** nothing.
- **README rewritten** for 0.6.0 (reviewed: run wf_d5160a2a-7dd, 3 findings, 3 fixed).
- **Finding (dogfooding):** "a dependency must be done (reviewed) before dependents start" forces a
  review between sequential tasks by one builder; dependency links were dropped for this build.
- **Open for the maintainer:** docs/assumptions/build-workflow.md A1, traceability.md A3 (built on the
  recommendation by the review run).
- **Build run 1 (wf_2ff51199-9ba):** feedback-loop/01 built but failed verification: its `owns` (set
  when planning) left out cli.py (help line), tasks.py (runs.jsonl as appended review state) and
  .gitattributes. Widened by hand, the three edits made with a regression test, `tasks built --strict`
  passed. Run 2 (wf_da9261f2-476) stopped at once: the build loop only reviews tasks its own round
  built, so a task built by hand stays "review pending" and its dependents wait. Review run
  wf_818ad155-434 (units cli, records, review-loop) reviews it; then commit it (`discipline build commit
  feedback-loop/01 --reviewed`) and start the build loop again.

## Assumptions to confirm

<!-- Each assumption built on this branch where nothing written settled the question: its item in
docs/assumptions/ (`discipline assumptions add`) and where the spec marks it "(assumed <date>, not
confirmed; docs/assumptions/<proposal>.md#aN)". Removed when it is settled. -->
