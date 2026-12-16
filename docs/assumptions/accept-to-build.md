# Assumptions: Accept to build - a recorded acceptance, and the build loop writes the accepted proposal's tasks

Proposal: [docs/proposals/accept-to-build.md](../proposals/accept-to-build.md) · its tasks: `discipline tasks list --proposal accept-to-build`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. How is the acceptance line written under "Q-a. Answers", and what happens when a proposal has no Q-a section?** — built (task accept-to-build/01 · plugins/discipline/src/discipline/proposals.py _add_answer; docs/SPEC.md §6.5)
  The brief says "adds a line". This repository's answers are bullets, and a plain line straight after a bullet would read as part of that bullet in Markdown.
  - [x] As a bullet ("- Accepted by <people>, <date>.") at the end of Q-a; if there is no Q-a, a new section is added before "## Built" (or at the end of the file) _(recommended, built)_
  - [ ] As a plain paragraph line with a blank line before it; if there is no Q-a, refuse
  - [ ] As a plain line straight after the existing content
  - [ ] Other:

- [ ] **A2. Which questions count as answered when deciding whether to add " Recommendations accepted."?** — built (task accept-to-build/01 · plugins/discipline/src/discipline/proposals.py open_questions; docs/SPEC.md §6.5)
  The brief asks for a simple, documented rule. This repository's answers use ranges like "Q2 to Q6".
  - [x] Any question Q-a mentions as `QN`, or inside a range `Qa to Qb` / `Qa-Qb`; none count as open if Q-a already says "Recommendations accepted" _(recommended, built)_
  - [ ] Only `QN` written out one by one
  - [ ] Any line at all in Q-a counts as answering everything
  - [ ] Other:

- [ ] **A3. What counts as a filled Build steps row?** — built (task accept-to-build/01 · plugins/discipline/src/discipline/proposals.py _has_step; docs/SPEC.md §6.5)
  The template's empty row "| 1 | | |" has a number and must still fail. A row with a number and an estimate but no step also fails.
  - [x] A row whose cell under a header starting "Step" is filled; with no such column, any cell other than a leading number. A numbered list item also counts _(recommended, built)_
  - [ ] Any row other than the header and the separator
  - [ ] Other:

- [ ] **A4. How do the matched headings work for the Request section?** — built (task accept-to-build/01 · plugins/discipline/src/discipline/proposals.py REQUIRED, sections)
  Two of this repository's built proposals use "## Request (verbatim)".
  - [x] A heading that starts with "Request" (after any number), so "Request (verbatim)" matches. A missing section counts as empty. A heading inside a fenced code block is not a heading. The first matching heading is the one checked _(recommended, built)_
  - [ ] Only an exact "Request" heading
  - [ ] Other:

- [ ] **A5. Where do the template's new fields go, and how is the printed commit written?** — built (task accept-to-build/01 · plugins/discipline/skills/bootstrap/templates/docs/proposals/TEMPLATE.md, docs/proposals/TEMPLATE.md; proposals.py commit_command)
  `--trailer` needs git 2.32 or newer. Shell quoting keeps names with quotes or `$` safe to paste.
  - [x] `accepted-by:` and `accepted:` go after `date:`, empty, with comments. The commit is printed as `git add <file> && git commit -m 'Accept <name>' --trailer 'Proposal: <name>' --trailer 'Accepted-by: <p>' ...`, quoted for the shell _(recommended, built)_
  - [ ] The fields go at the end of the front matter, and the trailers go in a second `-m` paragraph
  - [ ] Other:

- [ ] **A6. What does the refusal for a dropped proposal say?** — built (task accept-to-build/01 · plugins/discipline/src/discipline/proposals.py REFUSALS)
  Dropping and reviving a proposal are a person's decisions (decision for Q8).
  - [x] It says the proposal is dropped and that a person sets `status: proposal` again before it can be accepted _(recommended, built)_
  - [ ] It is refused with no hint about what to do
  - [ ] Other:

- [ ] **A7. Should the "has commits" reason in `skipped` name the commits?** — built (task accept-to-build/02 · plugins/discipline/src/discipline/proposals.py why_not; docs/SPEC.md §6.5 "What the build loop may slice")
  The brief and §3.2 give just "has commits". Adding the SHAs lets the loop's report show which hand-built work blocked the proposal, the same way "incomplete: <sections>" names what is missing.
  - [x] "has commits: <short SHAs>" (newest first) _(recommended, built)_
  - [ ] "has commits" alone, as the brief writes it
  - [ ] Other:

- [ ] **A8. Is a proposal file that is ignored or untracked treated as not committed?** — built (task accept-to-build/02 · plugins/discipline/src/discipline/proposals.py committed)
  Plain porcelain output shows nothing for a git-ignored file, so an acceptance that was never committed would look committed. The stricter test never slices more proposals than the plain one would.
  - [x] Yes: `git status --porcelain --ignored --untracked-files=all -- <file>` must be empty _(recommended, built)_
  - [ ] Only plain `git status --porcelain -- <file>`, as /discipline:answers uses
  - [ ] Other:

- [ ] **A9. Does the "accepted but no accepted-by" warning apply to accepted proposals that already have tasks?** — built (task accept-to-build/02 · plugins/discipline/src/discipline/proposals.py warnings)
  §3.4 says to warn on an accepted proposal without accepted-by, but §5 says there should be no warnings for proposals accepted before that already have tasks, which build as before.
  - [x] No: only accepted proposals without task files _(recommended, built)_
  - [ ] Yes: every accepted proposal without accepted-by
  - [ ] Other:

- [ ] **A10. Do a merge commit's own changes count as work for a proposal its trailer names?** — built (task accept-to-build/02 · plugins/discipline/src/discipline/proposals.py work_commits)
  The commits merged in carry their own trailers and are counted on their own; merges are also left out of the existing commit warnings.
  - [x] No: `git diff-tree` without -m lists nothing for a merge, so only regular commits count _(recommended, built)_
  - [ ] Yes: diff the merge against its first parent
  - [ ] Other:

- [ ] **A11. How does the return record which check failed (structure or substance)?** — built (task accept-to-build/03 · plugins/discipline/src/discipline/proposals.py (CHECKS, return_text); docs/SPEC.md §6.5 Returning)
  The brief asks for the check that failed but names only `--reason` and `--question`; a hand-edited accepted proposal can still fail the structure check.
  - [x] A `--check substance|structure` flag, default substance _(recommended, built)_
  - [ ] Always substance, with structure failures left to `accept` and `build plan`
  - [ ] Free text in the first `--reason`
  - [ ] Other:

- [ ] **A12. Should `proposals return` refuse a proposal that already has task files?** — built (task accept-to-build/03 · plugins/discipline/src/discipline/proposals.py return_text; docs/SPEC.md §6.5)
  §3.5 returns a proposal before any task is written. Tasks left under a proposal that is back at `status: proposal` would never be planned.
  - [x] Refuse, and point to `--draft` tasks for the failing steps _(recommended, built)_
  - [ ] Allow it and leave the tasks in place
  - [ ] Other:

- [ ] **A13. Where does the Returned section go, and what does the shown reason say?** — built (task accept-to-build/03 · plugins/discipline/src/discipline/proposals.py _insert_section, returned_reason; docs/SPEC.md §6.5)
  The brief says 'appends'. Q8 asks for the details of why a proposal is back, so the reason shown should name both the check and the first gap.
  - [x] Before `## Built` (else at the end); the reason is the first line ('The <check> check failed:') plus the first bullet _(recommended, built)_
  - [ ] Appended at the very end of the file; the reason is the first line only
  - [ ] Other:

- [ ] **A14. Where does a draft task's reason go?** — built (task accept-to-build/03 · plugins/discipline/skills/tasks/SKILL.md section 2)
  `tasks new --draft` has no reason field, and §Q 6 asks for draft tasks with the reason.
  - [x] The first line of its brief ('Draft: <what is missing>') with the question to settle _(recommended, built)_
  - [ ] A `discipline tasks set <id> blocked --reason` instead
  - [ ] Other:

- [ ] **A15. What happens to the tasks a slicing wrote when the slicing is refused or the agent fails?** — built (task accept-to-build/04 · plugins/discipline/src/discipline/build.py _hold_back / sliced; docs/SPEC.md §6.5)
  §3.3 says nothing is built from a half-written set but not what happens to the files. Left ready, the next run would build them; deleting them would destroy written work.
  - [x] They become drafts: kept, never built, and they wait for a session _(recommended, built)_
  - [ ] They are deleted
  - [ ] They are left ready, so the next run builds them
  - [ ] Other:

- [ ] **A16. Does the return's commit carry a Verified line too?** — built (task accept-to-build/04 · plugins/discipline/src/discipline/build.py commit_records)
  `discipline check` warns on commits without a `Verified:` line, and the return changes records only.
  - [x] Yes: `Verified: none (records only)`, like the tasks' commit _(recommended, built)_
  - [ ] Only the `Proposal:` trailer, as the brief writes it
  - [ ] Other:

- [ ] **A17. Does the loop write tasks while a batch is open?** — built (task accept-to-build/04 · plugins/discipline/workflows/build-loop.js Plan phase (toSlice filter))
  The open batch's work is in the tree, uncommitted. The tasks' commit is path-limited, but keeping the batch rules simple seemed safer.
  - [x] No: it waits until the batch has closed (the next round) _(recommended, built)_
  - [ ] Yes, beside the open batch
  - [ ] Other:

- [ ] **A18. Is a slicing that changed files outside its two paths refused?** — built (task accept-to-build/04 · plugins/discipline/src/discipline/build.py sliced)
  The hook doesn't check what shell commands write, so this is the second line of defence, as `tasks built --strict` is for builders.
  - [x] Yes: refused, nothing committed, its tasks held back as drafts (loop state under .claude/review/ and .claude/build/ aside) _(recommended, built)_
  - [ ] No: commit the two paths and ignore the rest
  - [ ] Other:

- [ ] **A19. Which command ends a slicing and commits it?** — built (task accept-to-build/04 · plugins/discipline/src/discipline/build.py main)
  A new subcommand would need the README command table and src/discipline/cli.py help changed, both outside this task's paths.
  - [x] `discipline build integrate --slice <name> [--commit] [--failed]` (an option on an existing subcommand) _(recommended, built)_
  - [ ] A new subcommand such as `discipline build sliced`
  - [ ] Other:

- [ ] **A20. `integrate --slice` works without a slicing having been prepared: it skips the out-of-path check and can turn a proposal's committed ready tasks into drafts** — built (plugins/discipline/src/discipline/build.py:820)
  Review (behaviour): What should `discipline build integrate --slice <name>` do when no slicing of that proposal was prepared: its task file is missing, names something else, or its `before` tree is gone? The spec's refusal of changes 'since it started' and its rule that the tasks 'the slicing wrote' are held back both assume a prepare. To build this, the existing test test_another_task_file_is_left_alone had to expect exit 2 instead of success. The test cites SPEC §accept-to-build as the reason.
  - [x] Refuse (exit 2): commit nothing and hold no tasks back as drafts (built; the more restrictive choice) _(recommended, built)_
  - [ ] Carry on without the check on files outside the two paths (the old behaviour), holding back every ready task of the proposal when it refuses
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/build.py", "lens": "behaviour", "title": "`integrate --slice` works without a slicing having been prepared: it skips the out-of-path check and can turn a proposal's committed ready tasks into drafts", "unit": "records"} -->

- [ ] **A21. `integrate --slice` refuses an unprepared slicing, but the help text and SPEC still say every refusal turns the tasks it wrote into drafts** — built (plugins/discipline/src/discipline/build.py:34)
  Review (contracts): What should `build integrate --slice` do when no slicing of the proposal was prepared, or when its task file or start tree is gone? Without the start tree, the command cannot tell what the slicing changed or which tasks it wrote.
  - [x] Refuse with exit 2, commit nothing and hold nothing back, so tasks that were already committed never turn into drafts _(recommended, built)_
  - [ ] Refuse and turn every ready task of the proposal into a draft
  - [ ] Integrate anyway, treating every changed file under the proposal's paths as the slicing's work
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/build.py", "lens": "contracts", "title": "`integrate --slice` refuses an unprepared slicing, but the help text and SPEC still say every refusal turns the tasks it wrote into drafts", "unit": "records"} -->

- [ ] **A22. Which commands does the README name for running the build loop on a regular schedule?** — built (task accept-to-build/05 · README.md "Accepting a proposal" (Run it regularly); CHANGELOG.md 0.8.0; docs/SPEC.md §6.5 intro)
  The brief asks for `/loop` or `/schedule`. Both are Claude Code commands, not discipline's, so the claims test can only pin that the text names them, not that they work.
  - [x] `/loop 1h /discipline:build-loop` in a long-running session, or a scheduled run with `/schedule`, plus a note that each run still needs the build-loop permission in CLAUDE.md _(recommended, built)_
  - [ ] Only `/loop`, because `/schedule` is a Claude Code feature this repository's tests can't pin
  - [ ] Neither: only say that a recurring run picks up accepted proposals
  - [ ] Other:

- [ ] **A23. How does /discipline:upgrade handle accepted proposals that have no tasks, and a custom lens called `tasks`?** — built (task accept-to-build/05 · plugins/discipline/skills/upgrade/SKILL.md steps 5 and 6)
  An acceptance is a person's decision (the decision for Q1 and Q2). The guide's existing rule forbids moving overlays, but the brief's rename steps include `.agents/overlays/tasks.md`.
  - [x] It asks the user, for each proposal, whether it is built (`status: built`) or still to build and who accepted it, and never records an acceptance on its own judgement. It proposes a new lens name and asks the user to move the lens's overlay, because the guide never moves overlays _(recommended, built)_
  - [ ] The agent infers from git which proposals are built and sets the fields itself
  - [ ] The upgrade guide only points to the CHANGELOG and has no step of its own
  - [ ] Other:

- [ ] **A24. How does the migration record the acceptance of a proposal that is already `accepted` but not built?** — built (task accept-to-build/05 · CHANGELOG.md 0.8.0 Migration; docs/SPEC.md §6.5 Migration)
  `proposals accept` refuses anything that isn't at `status: proposal` (§6.5).
  - [x] By hand, adding `accepted-by: [<person>]` and `accepted: <date>` the way `discipline proposals accept` writes them and committing that on its own, because the command refuses a proposal that is already accepted _(recommended, built)_
  - [ ] Set it back to `status: proposal`, then run `discipline proposals accept`
  - [ ] Other:

## Settled
