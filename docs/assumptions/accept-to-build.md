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

## Settled
