# Assumptions: Settling a changed answer through a proposal - `assumptions settle --via-proposal`

Proposal: [docs/proposals/settle-via-proposal.md](../proposals/settle-via-proposal.md) · its tasks: `discipline tasks list --proposal settle-via-proposal`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

## Settled

- A1. Where does the via-proposal note go in the Settled line of a changed answer? → After the decision, as its own parenthesis: '... (changed from what was built) (<who>, <date>) → docs/decisions/<file> (via docs/proposals/<name>.md)' (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-settle-via-proposal-assumptions-.md (task settle-via-proposal/01)
- A2. Should --proposal be refused when it is given together with --via-proposal? → Accepted and ignored: --proposal only chooses where a new task goes, and with --via-proposal no task is made (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-settle-via-proposal-assumptions-.md (task settle-via-proposal/01)
- A3. --via-proposal frees the task a blocking question held back, and that task carries no answer → Refuse --via-proposal while a blocking item holds back a task still `draft` or `ready`; the message says to set it aside (`discipline tasks set <id> blocked`, or `dropped`) or to settle without --via-proposal (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-settle-via-proposal-assumptions-.md
- A4. Settling a blocking question via a proposal leaves the task it held back ready to build with its old brief → The answers skill tells the agent to set the held task aside first, `discipline tasks set <id> blocked --reason "superseded by docs/proposals/<name>.md (<ref>)"` (or `dropped`), before settling via the proposal (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-settle-via-proposal-assumptions-.md
