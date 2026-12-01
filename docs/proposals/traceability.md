---
title: Traceability from request to commit
status: built             # proposal | accepted | building | built | dropped
date: 2026-12-01
area: [method, records]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The questions in §Q are the user's
> call. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request (verbatim)

"So given the proposal -> task -> assumption + review-loop, there's a fairly comprehensive traceable
records on how and why something was built?" (maintainer, 2026-12-01), then: "Commit granularity should
be based on proposal or task, depending on how course-grained we work, but also a choice, that may
change during the lifecycle of the project." and "I think your suggestion on trade-off: commits on
branch and squash merge for proposal level works. Otherwise, proceed as recommended by you."

## Summary

- Every commit names what it covers in git trailers: `Task: <id>` (one or more), and `Proposal: <name>`.
  Trailers are references, not attribution, so they fit "no Co-Authored-By".
- Commit granularity becomes a recorded, dated, changeable project setting: **per task** (commits on the
  working branch), or **per proposal** (a branch per proposal, a commit per task on it, squash-merged
  with the proposal's and all its tasks' trailers). Tracing reads the trailers, never the setting, so
  history from before a switch stays traceable.
- Decisions gain `from:`: the proposal, task or assumption they came from, empty for decisions made
  outside those (a request in conversation, an upgrade, the setup).
- `discipline trace <proposal | task | assumption | file>` walks the chain both ways and prints a
  Markdown report: request, decisions, tasks, commits, review findings with verdicts, assumptions and
  who answered them.
- The gate warns about a commit since the setting took effect that names no task or proposal (warning,
  never failing: a typo-fix commit is legitimate).
- About two days of work, in four build steps.

## Assumptions

None yet: the open points are in §Q.

## Purpose fit

Serves "every change is reviewed and leaves evidence" (`docs/SPEC.md` §0): today the evidence exists
but the links between request, decision, task, commit and review are partly by convention. It also
serves teams who must answer "why was this built this way" for an audit.

## 1. Current state

- Proposals link their decisions by hand (`decisions:` front matter, `docs/proposals/TEMPLATE.md`).
- Tasks link proposal, spec, acceptance and, for answered assumptions, `from:`
  (`plugins/discipline/src/discipline/tasks.py`); `tasks built` records time, base tree and units, but
  not the commit.
- Decisions record kind, who, area, spec, tests and `superseded-by`, but not where they came from
  (`plugins/discipline/src/discipline/decisions.py`).
- Review history ties findings to units and snapshot trees; `discipline review evidence` reports per
  unit, not per task or proposal (`plugins/discipline/src/discipline/review.py`).
- Settled assumptions name their decision and who answered (`assumptions.py`).
- Commits carry no machine-readable link; the git policy (who commits) is in `.agents/WORKING.md`,
  granularity isn't recorded anywhere.

## 2. Requirements and sources

- Git trailers: `git interpret-trailers` and `git log --format=%(trailers:key=Task,valueonly)` read
  them; squash merges keep trailers when the merge message includes them (verify: the hosting
  service's squash message template, e.g. GitHub's "pull request title and commit details").

## 3. Design

- **Setting** *(convention)*: `.agents/WORKING.md` "Git" gains "Commit granularity: per task | per
  proposal (branch per proposal, squash-merged), since <date>", dated entries kept when it changes.
  Bootstrap batch 3 asks it next to who commits.
- **Trailers** *(convention)*: `Task: invoicing/02` (repeatable), `Proposal: invoicing`. A commit that
  settles assumptions may add `Assumption: invoicing#a3`. The squash merge of a proposal branch carries
  all of its tasks' trailers.
- **Decision `from:`**: one reference: `docs/proposals/<name>.md`, a task id, or `<name>#aN`; empty
  otherwise. `decisions new --from <ref>`; `assumptions settle` fills it on the decision it names when
  empty; the gate checks that a reference resolves (a problem when it names nothing, as with
  `superseded-by`).
- **`discipline trace`**:
  - `trace <proposal>`: the request (the proposal's quoted request), decisions `from:` it or its tasks
    or its assumptions, each task with its commits (by trailer), the review outcomes recorded for the
    task's units after it was built, and the settled and open assumptions.
  - `trace <task>` / `trace <name>#aN`: the same, narrowed.
  - `trace <file>`: the commits that changed it with their trailers, then `trace` of those tasks.
  - Output Markdown by default, `--json` for tools (a tracker adapter, a PR description).
- **Gate**: warns about commits since the granularity setting's date without a `Task:` or `Proposal:`
  trailer (reads `git log`, bounded to the last 200 commits).

## 4. Options considered

- **Record the commit in the task file** (`tasks built` writes the SHA): rejected, the commit happens
  after the task is built and reviewed, and a squash merge changes the SHA; trailers survive both.
- **A trace index file maintained by the commands**: rejected, a second source of truth that conflicts
  on merges (E2); everything is derivable from the records and git.
- **Commit per proposal on the main branch**: rejected by the maintainer's choice of a branch per
  proposal with squash merge, so nothing is days from its last commit while the history shows one
  commit per proposal.

## 5. Tests and verification

- Real temporary repositories (`tests/test_team.py` `Repo`): commits with trailers per task and a
  squash-merged proposal branch; `trace` from each entry point finds the same chain.
- Decision `from:` round-trip; the gate's problem for a dangling `from:`, its warning for commits
  without trailers after the setting's date and none before it.
- `trace --json` schema pinned by a test (it is a contract, E13).

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Granularity setting and trailers: WORKING.md template, bootstrap batch 3, `/discipline:working`, README | 0.5 day |
| 2 | Decision `from:` (front matter, `decisions new --from`, `assumptions settle` fills it, gate check, migration note) | 0.5 day |
| 3 | `discipline trace` with Markdown and JSON output | 1 day |
| 4 | Gate warning for commits without trailers; CHANGELOG | 0.25 day |

## Q. Questions for the user

1. **Which granularity does this repository use from now on?** Options: (a) per task, on `main`, as
   today *(recommended: most changes here are one or two tasks, and you push from main)*; (b) per
   proposal, a branch per proposal squash-merged.
2. **Should the commits-without-trailers check warn or fail the gate?** Options: (a) warn
   *(recommended: small fixes outside any task are legitimate, and "never commit broken code" is the only
   hard rule for commits)*; (b) fail, with an explicit `Task: none` for such commits.

## Q-a. Answers

Built on the recommendations while unanswered (`docs/assumptions/traceability.md`), then confirmed by
the maintainer on 2026-12-01:
1. Per task, on `main`. `docs/decisions/` "This repository commits per task, on main".
2. Warn. `docs/decisions/` "Commits without task trailers are a gate warning, not a failure".

## Built
