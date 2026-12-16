---
title: Accept to build - a recorded acceptance, and the build loop writes the accepted proposal's tasks
status: accepted             # proposal | accepted | building | built | dropped
date: 2026-12-16
accepted-by: [maintainer]
accepted: 2026-12-16
area: [build, method]
decisions: [2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md]
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer, 2026-12-16. Their touch point is the proposal: they accept it and the work gets built.
They hadn't seen that the step in between, slicing the proposal's build steps into task files, is done
by the agent in their session, and that nothing does it when no session is told: an accepted proposal
dropped into the repository gives the build loop nothing to build. They asked for the build loop to
write an accepted proposal's tasks itself. An agent may record the acceptance, when a person says in a
session that they accept, as long as who accepted is recorded; each acceptance goes into a commit of
its own.

## Summary

- A proposal's acceptance is recorded: `accepted-by: <person>` and `accepted: <date>` in its front
  matter, beside `status: accepted`, committed on its own with `Proposal:` and `Accepted-by:` trailers.
- `discipline proposals accept <name> --by <person>` makes the change, so every acceptance has the same
  shape; an agent runs it only when a person says they accept, naming them.
- `discipline build plan` lists accepted proposals that need their tasks written (`toSlice`): accepted
  by a person, the acceptance committed, no task files yet.
- The build loop's plan phase, which already processes answered assumptions, gets a second step: one
  agent per such proposal writes its tasks, following a new guide (`/discipline:tasks`) that is today's
  "From proposal to tasks" made explicit; then the loop plans again and builds them as now.
- A proposal too thin to build from ("build details screen", with no why, what or where) is returned,
  not guessed at: `proposals accept` refuses one whose required sections are empty, and the slicing
  agent returns one that has the sections but doesn't say what to build, why, and what done looks
  like. Returned means back to `status: proposal` with a "Returned" section of questions, committed;
  the loop goes on with the rest.
- A proposal accepted without `accepted-by` keeps working where it has tasks; the loop only won't write
  tasks for it, and `discipline check` warns.
- Effort: five steps, about 3 hours of build-loop time (gate-speed's pace: about 30 minutes a
  task); this is 0.8.0 work, beside docs/proposals/commit-stops.md.

## Assumptions

None beyond §Q: the questions there are the open points.

## Purpose fit

docs/SPEC.md §0: teams let agents work unattended for long stretches, and people decide what is built.
Today the unattended stretch starts only after a session has written the tasks, so a person who accepts
a proposal outside a session (a pull request, an edit on GitHub) starts nothing. Recording who accepted
keeps the decision with people while removing the session as a step.

## 1. Current state

- **Acceptance is a status only.** `docs/proposals/TEMPLATE.md` front matter has `status`, `date`,
  `area`, `decisions`; nothing says who accepted or when. In repositories where agents commit as the
  maintainer (this one: `.agents/WORKING.md`), the commit author can't say either.
- **Tasks are written by a session.** The only ways a task file is created are `discipline tasks new`
  (`plugins/discipline/src/discipline/tasks.py`), run by the agent in a session as
  `skills/working/SKILL.md` "Tasks and the queue" → "From proposal to tasks" asks, and `discipline
  assumptions settle --owns` (`assumptions.py:542`), which makes one task from an answer that asks for
  a change.
- **The build loop plans existing tasks.** `workflows/build-loop.js` phase Plan processes answered
  assumptions (`answers:<round>`, line ~442), then runs `discipline build plan`, which lists tasks whose
  proposal is `accepted` or `building` (`tasks.APPROVED`, `tasks.approved`, line ~521). An accepted
  proposal without tasks is not mentioned anywhere: not by the plan, not by `discipline check`.
- **Committed-only is already a rule** for unattended runs: `/discipline:answers` processes a tick only
  when it is committed.

## 2. Requirements and sources

- Accepting a proposal approves building all of it (`CLAUDE.md`, `skills/working/SKILL.md` step 2):
  the decision is a person's; an agent may record it on a person's word, naming them (the maintainer,
  2026-12-16, in this request).
- Splitting the build steps into tasks is technical work with no second approval
  (`skills/working/SKILL.md`, "From proposal to tasks").
- Users' repositories keep working across versions: existing accepted proposals without the new fields
  must not stop building (CLAUDE.md, "Users' repositories are someone else's").

## 3. Design

**3.1 Recording the acceptance.** Two optional front-matter fields on a proposal: `accepted-by`, a list
of people (names or roles, as `people` in decisions), and `accepted`, the date. `discipline proposals
accept <name> --by <person> [--by …]`:
- refuses unless the status is `proposal` (an accepted, built or dropped one says so);
- sets `status: accepted`, `accepted-by`, `accepted` (today), keeping the rest of the file byte for byte;
- adds "Accepted by <people>, <date>." under "Q-a. Answers", with "Recommendations accepted." when §Q
  has questions without an answer there (§Q 4);
- prints the commit to make: `git commit <file> -m "Accept <name>"` with `Proposal: <name>` and
  `Accepted-by: <person>` trailers. Who commits follows `commits.by`: the agent here, the person where
  only people commit. The command doesn't commit *(convention: no command commits except `build
  commit`)*.
`discipline proposals list [--json]` lists proposals with status, acceptance and task counts (the plan
and check read the same function).

**3.2 What the loop may slice.** A proposal is in `toSlice` when all hold:
- status `accepted`, and `accepted-by` names someone;
- the acceptance is committed: `git status --porcelain -- <file>` is empty, the same test
  `/discipline:answers` uses for ticks;
- no task files exist under `docs/tasks/<name>/`;
- no commit with a `Proposal: <name>` trailer changed anything outside the records (`docs/`,
  `.agents/`, `.claude/`): work for it was committed already (a proposal built by hand in a session,
  without tasks, and left `accepted`), so it is never built twice. The acceptance, the return and the
  tasks' own commits change records only, so they don't count.
`discipline build plan` adds `toSlice: [{proposal, file, acceptedBy}]`, and `skipped: [{proposal,
why}]` for accepted proposals without tasks that miss a condition (no `accepted-by`, uncommitted, has
commits), so the loop can report them instead of saying nothing.

**3.3 Writing the tasks.** A new guide, `skills/tasks/SKILL.md` (`/discipline:tasks`, `discipline doc
tasks`): today's "From proposal to tasks" in full: read the proposal and the spec sections it names,
one task per build step (or a split where a step can't gate on its own), `discipline tasks new` with
`--owns`, `--depends-on` (only where a task builds on another's code), `--acceptance`, `--spec`,
`--alone`/`--exclusive` where they apply; fill each brief; a step it can't slice with confidence
becomes a `--draft` task with the reason, which waits for a session (§Q 6). It ends with `discipline
tasks list --proposal <name>` and `discipline check`. The working guide's section shrinks to a pointer.
In the loop's Plan phase, after the answers step: for each `toSlice` proposal, in order, one agent
(`slice:<proposal>`, the builder's tools, confined to `docs/tasks/<name>/` and the proposal's own
file, for a return) follows the guide; then
`discipline build plan` runs again. The task files are committed on their own when agents commit
("Tasks for <name>", `Proposal:` trailer, `Verified: none (records only)`) before anything is built
(§Q 5). A slicing agent that fails, or leaves neither tasks nor a return (§3.5), stops the loop with
the reason; nothing is built from a half-written set.

**3.4 Migration and warnings.** `discipline check` warns (never fails) on an `accepted` proposal
without `accepted-by`, and on one in `toSlice` (accepted, no tasks), so a person sees it waiting. The
template gains the two fields, commented. Existing accepted and building proposals with tasks build as
before. The CHANGELOG's migration: an accepted proposal without tasks that is already built gets
`status: built` (never `accepted-by`, which would let the loop slice it); one not yet built gets the
acceptance recorded, if a person accepted it. A proposal built before commits carried trailers has none,
so the migration's check is the guard there, not the trailer.

**3.5 Thin proposals are returned.** Two layers, the cheap one first:
- **Structure (deterministic).** `discipline proposals accept` refuses, naming what is missing, and
  `build plan` lists in `skipped` ("incomplete"), a proposal whose Request, Purpose fit, Design or
  Build steps section is empty: only the template's comments, or a Build steps table without a filled
  row. The check reads text, so it catches the empty template, not a vague one.
- **Substance (the slicing agent, before any task).** The `/discipline:tasks` guide starts with a
  check: for the proposal as a whole, why it is wanted and how it serves docs/SPEC.md §0; for each
  build step, what to build, where (the spec section, or the files or the area of the code) and what
  done looks like, precise enough for an acceptance test. Whatever the spec, the decisions and the code
  already settle counts as said. When the proposal fails it, the agent writes no task: it sets
  `status: proposal` and tags it `returned: <date>` in the front matter (keeping `accepted-by`, now
  meaning "accepted, returned"), and adds a "## Returned" section saying why it is back: which check
  it failed (structure or substance), and for each gap the section or build step and what is missing
  (the why, what to build, where, what done looks like), then one question per gap, each with options
  and a recommendation where it can give one. The loop commits it ("Return <name>: <n> questions",
  `Proposal:` trailer) and its report names the reasons. `discipline proposals list` and `discipline
  check` show a returned proposal apart, with the first line of its reasons. Accepting it again
  clears `returned` and keeps the section, answered, as history. The loop
  reports the return and goes on with the other proposals and tasks. When only some steps fail it,
  §Q 6 decides (draft tasks for those steps, the rest built).
- A person answers the questions in the proposal and accepts it again, which is a new acceptance
  (§3.1): the loop then slices it as any other.

## 4. Options considered

- **The acceptance from git alone** (the commit author of the status change): turned down: where
  agents commit as a person, the author says nothing about who decided.
- **Only an `Accepted-by:` trailer, no front matter:** the loop would read git history for every
  accepted proposal; the front matter is one read, and the trailer still goes on the commit.
- **Taking an uncommitted acceptance:** turned down for unattended runs, as for ticks: a file being
  edited could start a build half-way.
- **Slicing as part of acceptance only** (the session writes tasks when it records the acceptance, as
  today, nothing in the loop): keeps a session in the path, which is what the request removes.
- **A person reviews the tasks before building:** a second approval that the method turned down when
  tasks were introduced ("splitting the steps is technical work: no second approval"); §Q 6 keeps
  draft tasks for what an agent can't slice with confidence.
- **CI starting the build on a pushed acceptance** (a GitHub Action running Claude Code): possible on
  top of this, but it needs credentials and costs per trigger; a `/loop` session picks the proposal up
  on its next run already. Not in this proposal.

## 5. Tests and verification

- `proposals accept`: status and fields set, the rest of the file unchanged (round trip), refusals for
  each status, several `--by`, the Q-a line with and without open questions.
- `build plan` `toSlice`/`skipped` against real git repositories (`tests/test_team.py` `Repo`): an
  accepted committed proposal without tasks is listed; uncommitted, without `accepted-by`, or with
  tasks are not, each with its reason.
- `discipline check`: the two warnings, and none for proposals accepted before (with tasks).
- A proposal with a committed `Proposal:` trailer on a commit that changed code, and no tasks, is never
  in `toSlice` (`skipped`, "has commits"), whatever its fields say; its acceptance and return commits
  alone don't skip it.
- A return writes `returned`, the reasons (check, section or step, what is missing) and the questions;
  `proposals list` and `check` show them; accepting again clears `returned` and keeps the section.
- `proposals accept` and `build plan` on thin proposals: the empty template, each required section
  empty in turn, a Build steps table without a filled row; a filled one passes.
- The guide's substance check, pinned by the workflow test: a slicing agent that returns the proposal
  leads to its "Return" commit, no tasks, and the loop going on with the next proposal.
- The workflow (`tests/run_workflow.js`): a plan with `toSlice` runs one slicing agent per proposal,
  then plans again; a slicing failure stops the loop with nothing built; the tasks' commit precedes the
  first build.
- The guide: every command and flag it names exists (the test that pins guides to the CLI).

## 6. Build steps

| # | Step | Estimate (build-loop time) |
|---|---|---|
| 1 | `discipline proposals list` and `accept` (new `proposals.py`, in the cli unit), the template's two fields, the structure check, tests | 40 min |
| 2 | `build plan`: `toSlice` and `skipped`; `discipline check` warnings; tests against real git | 30 min |
| 3 | The guide `skills/tasks/SKILL.md` (`discipline doc tasks`), the substance check and the return, the working guide pointing to it | 30 min |
| 4 | `build-loop.js`: the slicing step in Plan, re-plan, the tasks' own commit, the stop on failure; workflow tests | 45 min |
| 5 | Docs: SPEC §6, README (accepting a proposal, the build loop), CHANGELOG with the migration, `/discipline:upgrade` | 20 min |

## Q. Questions for the user

1. **Where the acceptance is recorded.** Options: (a) `accepted-by` and `accepted` in the front matter,
   plus `Accepted-by:` and `Proposal:` trailers on its commit *(recommended)*; (b) the trailer only;
   (c) the front matter only.
2. **A command for it.** Options: (a) `discipline proposals accept <name> --by <person>`, the agent runs
   it on a person's word *(recommended)*; (b) the guide tells agents which fields to set, no command.
3. **Committed acceptances only.** Options: (a) the loop slices a proposal only once its acceptance is
   committed, in every run *(recommended)*; (b) in a session the loop may take an uncommitted one too.
4. **Open questions at acceptance.** Options: (a) accepting means the recommended answer to every §Q
   question not answered otherwise, recorded as "Recommendations accepted" *(recommended)*; (b)
   `proposals accept` refuses while a question has no answer in Q-a.
5. **Committing the tasks.** Options: (a) a commit of their own before the first build, when agents
   commit *(recommended)*; (b) with the first task's commit.
6. **Tasks the agent can't slice with confidence.** Options: (a) written as `--draft` with the reason,
   the rest built; drafts wait for a session *(recommended)*; (b) the loop stops and builds nothing of
   that proposal until a session slices it; (c) a setting for a person to review every task set first.
7. **Accepted proposals without `accepted-by` and without tasks** (accepted before this release).
   Options: (a) a `check` warning, the loop leaves them, and the CHANGELOG says how to record the
   acceptance *(recommended)*; (b) the loop slices them as today's sessions would (turned down: one
   built by hand and left `accepted` would be built again).
8. **Where a returned proposal goes.** Options: (a) back to `status: proposal` with a "## Returned"
   section of questions *(recommended)*; (b) a new status `returned`, shown apart in lists and checks;
   (c) `dropped`, so the person writes a new one (turned down: dropping is a person's decision).

## Q-a. Answers

<!-- Filled in when the user answers: each answer and the date. Accepting the recommendations is one
line ("Recommendations accepted, <date>"); quote only an answer whose words add to the choice. -->
- Q1 and Q7, 2026-12-16, the maintainer: the recommendations, (a) each.
- Q2 to Q6, 2026-12-16, the maintainer: the recommendations, (a) each. Accepted by the maintainer,
  2026-12-16.
- Q8, 2026-12-16, the maintainer: (a), on condition that a returned proposal is tagged with the details
  of why it is back. Built into §3.5: the `returned` field, and the "Returned" section's reasons before
  its questions, shown by `proposals list`, `check` and the loop's report.

## Built

<!-- Conventions taken during the build, so they can be revisited. Questions the spec didn't settle while
building are not listed here: they are in docs/assumptions/<this proposal's file name>, a checklist the
user answers by ticking (`discipline assumptions --proposal <name>`). -->
