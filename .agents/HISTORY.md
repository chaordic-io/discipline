# History

The order in which things were built. The reasoning for each item is in `docs/decisions/`
(indexed in `docs/DECISIONS.md`); this file is the timeline that ties them together.

**Sessions read the last three entries;** the older ones are reference. Keep each to a few lines with
pointers, not a retelling. Past the budget (200 lines), move the oldest entries to `docs/history.md`
and leave one line here pointing to it.

<!-- One bullet per phase, feedback round or merged branch, added at the end (the file is merged with
git's union driver, so entries from different branches are both kept): the date range, what was built,
the decisions it produced (pointers into docs/decisions/), and the verification at its end (gate,
end-to-end and smoke numbers). Example:

- **<date>, kickoff.** What the product is; the stack and why; the quality gate and review loop set up.
- **<date>, first build (branch `feature/invoices`).** Features built; suites added.
- **<date>, feedback round.** The user's findings, grouped by area, each with its decision.
-->

## 2026-12-01: 0.6.0 and discipline on itself
- Tasks (`docs/tasks/`), assumption checklists (`docs/assumptions/`), the review loop building
  non-blocking questions, one path from answer to task for both loops; commit policies in bootstrap.
- This repository set up with discipline (gate `make check`, CI, plugin from the checkout); baseline
  at 0.5.0; first self-review: 28 findings, 23 fixed, 3 rejected, 2 assumptions.

