# Assumptions: Settling a changed answer through a proposal - `assumptions settle --via-proposal`

Proposal: [docs/proposals/settle-via-proposal.md](../proposals/settle-via-proposal.md) · its tasks: `discipline tasks list --proposal settle-via-proposal`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. Where does the via-proposal note go in the Settled line of a changed answer?** — built (task settle-via-proposal/01 · The Settled lines in docs/assumptions/<proposal>.md (written by settle in plugins/discipline/src/discipline/assumptions.py))
  signals.py _SETTLED_LINE and trace.py recognise a changed answer by the exact '(changed from what was built)' text. Putting the note inside it would make the retro count the answer as confirmed.
  - [x] After the decision, as its own parenthesis: '... (changed from what was built) (<who>, <date>) → docs/decisions/<file> (via docs/proposals/<name>.md)' _(recommended, built)_
  - [ ] Inside the changed note, as the proposal worded it: '(changed from what was built; via docs/proposals/<name>.md)'
  - [ ] Other:

- [ ] **A2. Should --proposal be refused when it is given together with --via-proposal?** — built (task settle-via-proposal/01 · plugins/discipline/src/discipline/assumptions.py, the settle subparser in main())
  The brief only asks for --via-proposal to be exclusive with --owns, and --proposal without --owns is already harmless.
  - [x] Accepted and ignored: --proposal only chooses where a new task goes, and with --via-proposal no task is made _(recommended, built)_
  - [ ] Refused as mutually exclusive with --via-proposal
  - [ ] Other:

- [ ] **A3. --via-proposal frees the task a blocking question held back, and that task carries no answer** — built (plugins/discipline/src/discipline/assumptions.py:540)
  Review (behaviour): settling a blocking item with --via-proposal moved it to Settled, which freed the task it held back to be built from a brief without the answer. The spec, the proposal and the brief never said what happens to that task.
  - [x] Refuse --via-proposal while a blocking item holds back a task still `draft` or `ready`; the message says to set it aside (`discipline tasks set <id> blocked`, or `dropped`) or to settle without --via-proposal _(recommended, built)_
  - [ ] Settle via the proposal and leave the held-back task's brief as it is (the task is freed with no answer)
  - [ ] Append the answer to the held-back task's brief (as a normal settle does), still making no new task
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/assumptions.py", "lens": "behaviour", "title": "--via-proposal frees the task a blocking question held back, and that task carries no answer", "unit": "records"} -->

- [ ] **A4. Settling a blocking question via a proposal leaves the task it held back ready to build with its old brief** — built (plugins/discipline/skills/answers/SKILL.md:44)
  Review (behaviour): after `settle --via-proposal` the task a blocking question held back is no longer held, and the build loop would build it from the brief written before the answer.
  - [x] The answers skill tells the agent to set the held task aside first, `discipline tasks set <id> blocked --reason "superseded by docs/proposals/<name>.md (<ref>)"` (or `dropped`), before settling via the proposal _(recommended, built)_
  - [ ] Leave the held task as it is: it becomes buildable with its old brief
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/skills/answers/SKILL.md", "lens": "behaviour", "title": "Settling a blocking question via a proposal leaves the task it held back ready to build with its old brief", "unit": "method"} -->

## Settled
