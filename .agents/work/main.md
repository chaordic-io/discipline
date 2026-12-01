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
0.6.0 and the setup are committed. Next: swap in the README rewrite (draft in the scratchpad:
`/tmp/claude-1000/-workspace/636e651d-6cfd-4f4c-9aa2-299f1d04959b/scratchpad/README.draft.md`; if it is
gone, rewrite README.md from first principles as asked on 2026-12-01: sell discipline, explain what it
is, what parts of a software factory it brings and which each project plugs in), run the review loop
over it, `make check`, commit. Then the traceability proposal once its §Q is answered.

## In progress

<!-- The step being worked on now and the files it touches: written before the step starts, set back to
"nothing" when it is done. A session that finds a step here knows the last one stopped in the middle
of it, and checks those files for half-done edits before going on. -->
- nothing

## Goal of this branch

<!-- The roadmap item(s) from STATUS.md this branch delivers, with the proposal and the user's words. -->
Roadmap item 1, 0.6.0 (`CHANGELOG.md`): tasks in `docs/tasks/`; assumptions as Markdown checklists in
`docs/assumptions/<proposal>.md` ("build the recommendation, record the assumption, raise it to the
user"; blocking only at a very high bar); the review loop builds non-blocking questions; one path from
answer to task for both loops. Plus: this repository set up on discipline itself (the maintainer asked
for the "meta improvement", 2026-12-01).

## State

- **Done on this branch:** 0.6.0 built; discipline set up on itself; first self-review run
  (wf_32cde5ac-576): 28 findings, 23 fixed, 3 rejected with reasons, 2 built as assumptions;
  `make check` passes (189 tests, also on Python 3.10); committed.
- **Uncommitted:** nothing yet besides what comes next.
- **Open for the maintainer:** `docs/assumptions/general.md` A1 (unverified questions are recorded open,
  not built) and A2 (bootstrap's recommended commit policy); `docs/proposals/traceability.md` §Q.
- **Follow-up found:** the Stop hook asks for a work-file update on every turn while a background
  step (the review run's fixer) edits files that "In progress" already names; it could skip those.

## Assumptions to confirm

<!-- Each assumption built on this branch where nothing written settled the question: its item in
docs/assumptions/ (`discipline assumptions add`) and where the spec marks it "(assumed <date>, not
confirmed; docs/assumptions/<proposal>.md#aN)". Removed when it is settled. -->
