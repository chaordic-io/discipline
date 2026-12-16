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

## Settled
