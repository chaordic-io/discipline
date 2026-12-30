---
title: Settling a changed answer through a proposal - `assumptions settle --via-proposal`
status: accepted             # proposal | accepted | building | built | dropped
date: 2026-12-30
accepted-by: [maintainer]    # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2026-12-30         # the date it was accepted
area: [method]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

harness-independence assumption A10 was answered "changed" on 2026-12-28. The change it asks for is a
proposal of its own, docs/proposals/project-owned-lenses.md, not a task. `discipline assumptions settle`
can only turn a changed answer into a task. A task under a proposal that isn't accepted would still be
built at once (an answer's task needs no accepted proposal), and it would stop the build loop slicing
that proposal later. Asked how A10 should be settled, the maintainer chose on 2026-12-30 to add a
settle option that points the answer at a proposal, with no task.

## Summary

- `discipline assumptions settle <ref> --decision D --via-proposal <name>`. It moves a changed answer
  to Settled with ` (changed from what was built; via docs/proposals/<name>.md)`, and creates no task.
- The proposal must exist. Its acceptance is what approves the work; the settle doesn't approve it.
- The option is refused with `--owns` (no task is made), and for a confirmed answer (nothing to change).
- About 1 h, one step.

## Assumptions

None.

## Purpose fit

SPEC §0: people steer unattended agents through answers. A change too large for one task belongs in a
proposal, and the record should say so instead of forcing a task or a false "confirmed".

## 1. Current state

- `plugins/discipline/src/discipline/assumptions.py:499` `settle`: for an answer that needs work, it
  uses the task the question held back, or makes a new one (`--owns`), under the checklist's proposal or
  `--proposal`.
- The answers skill (`skills/answers/`) tells agents to run settle with `--owns`.

## 2. Requirements and sources

- **Prompts are code (E10):** the answers skill names the new flag only once it exists, and a claims
  test pins it.

## 3. Design

- `settle(..., via_proposal="")`. When it is given:
  - the answer must be `changed`;
  - `docs/proposals/<name>.md` must exist;
  - `owns` must be empty.
  No task is made. The Settled entry gets `; via docs/proposals/<name>.md` inside the "changed" note,
  and the decision's `from` is set as today.
- The CLI gets `--via-proposal NAME`, in a mutually exclusive group with `--owns`.
- **The answers skill:** when a changed answer asks for a whole proposal, write the proposal (status
  proposal) and settle with `--via-proposal`.

## 4. Options considered

- **Re-tick as confirmed** and name the proposal in the decision. That needs no code, but the record
  says "confirmed" for a changed answer. The maintainer turned it down.
- **Leave it open until the proposal is accepted.** It leaves an answered item warning in `discipline
  check` for as long as that takes. Turned down.

## 5. Tests and verification

- Settling with `--via-proposal`:
  - moves the item, with the via note, and makes no task;
  - is refused when the answer is confirmed, the proposal is missing, or `--owns` is also given;
  - leaves the checklist unchanged when it is refused.
- A claims test: the answers skill names the flag, and the flag exists.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `settle --via-proposal` in `assumptions.py` and its CLI, the tests, the answers skill, SPEC (the settle command), the CHANGELOG line | 1 h |

## Q. Questions for the user

None.

## Q-a. Answers

- The maintainer chose this option for settling harness-independence#a10, 2026-12-30.
- Accepted by maintainer, 2026-12-30.

## Built
