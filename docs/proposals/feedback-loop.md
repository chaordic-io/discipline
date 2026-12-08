---
title: A feedback loop - signals, a visual report, and a retro that adapts the method
status: built                # proposal | accepted | building | built | dropped
date: 2026-12-08
area: [method, records]
decisions: [2026-12-08-feedback-loop-overlays-in-this-release-evals-separate.md]                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The questions in §Q are the user's
> call. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer (2026-12-08) asked how the plugin could become more adaptable and self-improving: a
feedback mechanism that adapts the skills and workflow as a project evolves, with the measurements shown
in a visual report. Ideas first; after reading them: "I think we can have it."

## Summary

- **`discipline retro`** computes the method's signals from what the repository already records (review
  history, ledger, tasks, assumptions, decisions, git): refuted findings per lens, repeated kinds of
  finding, assumptions confirmed or changed per area, tasks failing verification, verifier flakes, lenses
  that never find anything, people reworking an agent's lines soon after its commit, flow times.
  Deterministic, no tokens; Markdown or `--json`.
- **`discipline report`** draws the same signals, as trends, into one self-contained HTML file: inline
  SVG from the standard library, no JavaScript libraries, no network, nothing leaves the machine. It
  grows out of `discipline review evidence`. Every chart names the action it points at.
- **`/discipline:retro`** reads `retro --json` and writes a proposal of changes to the project's own
  files: review-context notes, a project lens added or removed, a check moved into the gate ("review
  finds, the gate enforces"), an engineering principle, a lesson, a sharper template. Accepting it is the
  approval, as for any proposal; nothing rewrites prompts by itself. Lessons that hold in any project
  are drafted as an issue text for the maintainer to send upstream, or not.
- **Recording what is missing:** findings gain a short `kind`, so repeats can be counted; each loop run
  appends one line to `.claude/review/runs.jsonl` (agents spawned, duration, tasks, repair attempts,
  flakes), so the report can show cost per fixed finding and per built task.
- **Project overlays:** `.agents/overlays/<name>.md` adds a project's own text to a built-in lens
  checklist, the builder's brief or a skill, without forking the plugin. Overlays only add; the retro
  proposes them, and `/discipline:upgrade` leaves them alone.
- Out of scope, a later proposal: eval sets built from the review history (roadmap item 8). This
  proposal records what they need.
- About five days, in six build steps; release 0.7.0.

## Assumptions

None yet: the open points are in §Q.

## Purpose fit

Serves "agents work unattended for days on accepted proposals without drift" and "every change is
reviewed and leaves evidence" (`docs/SPEC.md` §0): today the evidence is recorded but nobody reads it
back, so the method can't tell whether it is getting better for a project, and drift in the method
itself (a noisy lens, a spec area that keeps being guessed wrong) goes unnoticed. It is roadmap item 6,
"Metrics" (`.agents/STATUS.md`). No non-goal is touched: the report is a local file, not a hosted
service.

## 1. Current state

- `.claude/review/history.jsonl`: one line per finding outcome, with `unit`, `lens`, `severity`,
  `status` (fixed, rejected, ...), `reason`, `verdict`, `run` and `at`. No field says what kind of
  finding it is, so repeats can only be found by reading titles.
- `.claude/review/ledger.jsonl`: when each (unit, lens) pair was reviewed, at which content.
- `discipline review evidence [--since]` (`plugins/discipline/src/discipline/review.py:414`): coverage
  and findings as Markdown, per unit; no trends, no other records.
- Tasks record `started` and `built` (`tasks.py`); assumptions record their state and, once settled, the
  decision and who answered (`assumptions.py`); decisions record `from:`; commits carry `Task:` and
  `Proposal:` trailers (`trace.py` reads them).
- Not recorded anywhere: how many agents a run spawned and how long it took, repair attempts, verifier
  flakes (reported in the workflow result only), and which commits people made on top of an agent's.
- Projects can already adapt the method by hand: `review-context.md`, their own lenses (`discipline
  lenses new`), `.agents/ENGINEERING.md`, lessons in `.agents/WORKING.md`. Nothing suggests when to.
  A built-in checklist or skill can't be adjusted without editing the plugin: reviewers read their
  checklist through `discipline review checklist <lens>` (`review.py:398`), builders get the task file
  as their brief (`workflows/build-loop.js:104`), and skills are the plugin's files.

## 2. Requirements and sources

- Standard library only, Python 3.10+ (CLAUDE.md, "Layout"); no third-party charting.
- The report must be readable offline and safe to attach to a pull request: no external requests, no
  scripts needed to read it.
- Claims match the code: the report says what each number is computed from.

## 3. Design

**Signals** (`src/discipline/signals.py`, *(convention)* one module, pure functions over parsed
records, tested with fixtures and real temporary git repositories):

| Signal | Computed from | Action it points at |
|---|---|---|
| Findings funnel per lens: raised, refuted, fixed, rejected | history | A noisy lens; one that never finds anything |
| Repeated kinds of finding | history `kind` | Move the check into the gate |
| Assumptions confirmed vs changed per area; time to answer | assumptions, decisions | A spec gap; questions waiting too long |
| Tasks failing `tasks built`; repair attempts | tasks, runs log | Tasks too big; unclear acceptance |
| Verifier flakes per lens | runs log | A confusing prompt |
| Rework: lines changed by a commit without a `Task:` trailer within N days of a task's commit | git | What the process missed |
| Flow: accepted → built → reviewed, per task | proposals, tasks, ledger | Review falling behind |
| Coverage: units × lenses, current or stale, and age | ledger | Where the risk is now |
| Cost: agents and minutes per run, per fixed finding, per built task | runs log | What a change costs |

**`discipline retro [--since DATE] [--json]`**: the signals, as Markdown for a person or JSON for the
skill and the report. A signal without enough data says so rather than showing a misleading number
*(convention)*.

**`discipline report [--since DATE] [--out PATH]`**: one HTML file, CSS and inline SVG, default
`.claude/report.html`, which `discipline init` adds to `.gitignore` *(convention)*. Sections follow the
table above, each a trend over weeks where the data allows, each with one line on what it is computed
from and the action it points at. Printable; legible in light and dark.

**`/discipline:retro`** (skill, also `discipline doc retro`): run at the end of a proposal or on a
`/loop`. It reads `retro --json`, looks at the records behind any signal worth acting on, and writes
`docs/proposals/retro-<date>.md` with the changes it recommends, each citing its signal. It may change
only the project's own files (review context, overlays, project lenses, the gate, `.agents/ENGINEERING.md`,
`.agents/WORKING.md`, templates in `docs/`); it never loosens the fixed rules: the gate rule, tests for
everything, the bar for blocking questions. Lessons that hold in any project go into a section of the
proposal as a drafted issue text, never sent by the skill.

**Overlays** (`.agents/overlays/<name>.md`, where `<name>` is a lens, `builder`, or a skill such as
`working`):
- `discipline review checklist <lens>` prints the built-in checklist, then the overlay under a heading
  "This project" *(convention)*; the reviewers already read their checklist through it.
- `discipline build prepare` adds the `builder` overlay to the brief it hands the builder.
- Each skill ends with one line: read `.agents/overlays/<skill>.md` if it exists and apply it on top.
- Overlays add; they can't remove or replace the plugin's text. An overlay that contradicts a fixed
  rule (the gate rule, tests for everything, the bar for blocking questions) is a defect the review
  finds, not a setting: the prompts say the fixed rules win.
- `discipline overlays` lists them; the gate fails on an overlay whose name is no lens, `builder` or
  skill, and warns on one over 60 lines *(convention)*.
- `/discipline:retro` proposes overlays like any other change; `/discipline:upgrade` never touches them.

**Recording:**
- Findings gain `kind`: a short kebab-case slug, the reviewer's choice, with suggestions in each lens
  checklist (for example `missing-test`, `unvalidated-input`, `n-plus-one`). Old entries without one are
  counted as `unknown` *(convention)*; backward compatible.
- `.claude/review/runs.jsonl`, appended by `discipline review record` and a new `discipline build record`
  at the end of each run: `run`, `loop`, `started`, `finished`, `agents`, `units` or `tasks`, `repairs`,
  `flakes`. Merged by keeping both sides (`merge=union`), like the history.

## 4. Options considered

- **A hosted dashboard or a database.** Turned down: a service to run, data leaving the machine, and a
  non-goal ("hosting ... outside Claude Code").
- **A JavaScript charting library in the report.** Turned down: a dependency, and either bundled weight
  or a network fetch. Inline SVG is enough for bars, lines and a coverage grid.
- **The retro applying low-risk changes itself, listed as assumptions** (as builders do). Recommended
  against for now (§Q2): these files steer every later run, so a change is closer to a prompt change
  than to a build decision; E10 treats prompts as code.
- **Signals inside `discipline check`.** Turned down: the gate fails or warns on correctness and
  tidiness; trends are for people to judge, and computing them on every gate run costs time.

## 5. Tests and verification

- `signals.py`: fixtures for each signal, including empty records, one run, records from before `kind`
  existed, and a cycle of runs over weeks; rework against a real temporary git repository with agent
  and human commits (`tests/test_team.py` `Repo`).
- `report`: the HTML parses (`html.parser`), contains no `<script src`, `http` URLs or external
  references, and contains a section per signal; a golden test on a small fixture.
- `runs.jsonl`: round trip, union merge of two branches' appends.
- The retro skill: the README, the skill and the CLI agree on commands and flags (the existing claims
  test in `test_plugin.py`).
- Overlays: `review checklist` with and without an overlay; the builder's brief carries it; the gate on
  an unknown name; every skill ends with the overlay line (a test over `skills/`).
- Dogfood: run `discipline report` on this repository and read it before release.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Recording: finding `kind` in the workflow schema and lens checklists; `runs.jsonl` written by both loops (`review record`, `build record`) | 0.5 day |
| 2 | `signals.py` and `discipline retro [--since] [--json]` | 1 day |
| 3 | `discipline report`: the HTML file with inline SVG charts | 1.5 days |
| 4 | `/discipline:retro` skill and `discipline doc retro` | 0.5 day |
| 5 | Overlays: `review checklist`, the builder's brief, the skills' line, `discipline overlays`, the gate check | 1 day |
| 6 | Docs: SPEC, README, CHANGELOG 0.7.0 with migration notes, bootstrap templates (`.gitignore`), `/discipline:working` | 0.5 day |

## Q. Questions for the user

1. **Scope of this release.** Options: (a) signals, report, retro skill, recording *(recommended)*; (b)
   also project overlays for built-in checklists and skills; (c) also eval sets from the review history.
   (b) and (c) are worth their own proposals once the signals show where they pay.
2. **How the retro's changes are approved.** Options: (a) a proposal; accepting it approves all of it
   *(recommended)*; (b) the retro applies them and lists each as an assumption to tick, like a build.
3. **Rework window.** How soon after an agent's commit does a person's change to the same lines count
   as rework? Options: (a) 14 days *(recommended)*, configurable in `project.json`; (b) 7 days; (c) until
   the next release tag.
4. **Upstream lessons.** Options: (a) the retro drafts an issue text in its proposal; you decide whether
   to send it *(recommended)*; (b) leave upstream lessons out entirely.

## Q-a. Answers

The maintainer, 2026-12-08: "In terms of questions: recommended, except 1, we go with b."

1. (b): project overlays are in this release; eval sets are not.
2. (a): the retro's changes come as a proposal; accepting it approves them.
3. (a): 14 days, configurable in `project.json`.
4. (a): the retro drafts an issue text; the maintainer decides whether to send it.

## Built
