# Status (last updated 2026-12-08)

<!-- What everyone shares: the roadmap and the shared open questions. A snapshot of
now, not a log: rewrite sections in place, never append history. Each branch's own continuation point
is in .agents/work/<branch>.md (`discipline work`), with who works on it and what it owns. Done roadmap items move to HISTORY.md the day
they are merged; answered questions become decisions in docs/decisions/; a follow-up not taken up
within a phase goes onto the roadmap or is dropped with a one-line reason. Budget: 150 lines
(`discipline handover`). -->

## Roadmap (in the user's order)

<!-- Numbered items, each with its state (done / in progress on <branch> / next), a pointer to its
proposal and decisions, and the user's words that ordered it, with the date. -->
1. **0.6.0: tasks, assumption checklists, the review loop building recommendations** — done and
   committed with the README rewrite (d5faacc, 7e6de26); pushing and tagging are the maintainer's.
   (`CHANGELOG.md` 0.6.0, `docs/decisions/2026-12-01-working-method-set-up-with-discipline-0-6-0.md`.)
2. **Build workflow** — done (0.6.0), with traceability (maintainer, 2026-12-01: "I'd like to have build
   workflow and traceability"). Proposal to write, in two parts: build-time verification first
   (`tasks built` runs the gate; acceptance tests must exist and change; `testGlobs`; a Tests section
   in the brief), then `build-loop.js` (builders in worktrees, a builder agent type whose hook guards
   `owns`, integration by the commit policy, the review loop claiming its units while it fixes, a
   driver running build → review → plan until nothing is ready, blocked or the quota stops it).
3. **Traceability from request to commit** — done (0.6.0); answers in its §Q-a
   (`docs/proposals/traceability.md`): commit trailers, granularity per task or per proposal (branch,
   squash merge), decision `from:`, `discipline trace`.
4. **Tracker sync** — later: the rule and `tasks list --json` exist; inbound and outbound sync through
   a connector, and tracker priority ordering the queue, don't.
5. **Delivery adapter** — later: a per-project delivery step after integration, behind the gate.
6. **Feedback loop: signals, a visual report, a retro, overlays** — built (0.7.0, unreleased): accepted
   2026-12-08, tasks in docs/tasks/feedback-loop/ all done (`docs/proposals/feedback-loop.md`; maintainer,
   2026-12-08: "how could we make the plugin more adaptable and self-improving?", "I think we can have
   it."). Takes in the former "Metrics" item.
7. **Holdout acceptance scenarios** — later: scenarios builders can't see, checked after the build.
8. **Eval sets for the prompts** — next: proposal written (`docs/proposals/evals.md`), waiting for answers (maintainer, 2026-12-08: "I think we do
   another Eval proposal?"); labels harvested from the review history, run outside the gate.
9. **Gate speed: measured, cached, affected-only while building, batched commits** — proposal written
   (`docs/proposals/gate-speed.md`, 0.8.0) — accepted 2026-12-14 with the recommendations; tasks in
   `docs/tasks/gate-speed/` (01 review context first: "Reviewers should know why something changes.
   This is fundamental."). Not built yet; build loop run waits for the maintainer's go-ahead.

## Branches in flight

Not kept here: each branch's work file says who works on it, its roadmap item and what it owns, and
`discipline work --list` gathers them from git. (A table here would conflict on every merge.)

## State of the default branch

- **Built and verified:** `make check` passes (262+ tests). The release log is `CHANGELOG.md`.
- **Review:** `discipline review status` / `open`.

## Open questions for the user

<!-- Shared and batched, each with options and a recommendation, and who answers it (CLAUDE.md, "Review
loop", names who answers review questions). Include the review loop's open questions (`discipline
review questions`). Answers become decisions in docs/decisions/. -->

## Follow-ups and known issues

<!-- Things found along the way that are not on the roadmap yet. -->
- The Stop hook asks for a work-file update on every turn while a background step edits files that
  "In progress" already names; it could skip those.
- The build loop should review tasks waiting for review at the start
  of a round, not only the ones it built.
- A builder that needs a one-line change outside its paths can only
  fail; the loop could offer to widen `owns` (recorded as an assumption) instead.
- A task that adds files fails the gate unless it owns
  `.claude/review/units.json`; `tasks new` could add it to `owns` for tasks whose paths name new files,
  or `tasks built` could accept units.json changes that only add the task's own new files.
- The builder's guard blocked feedback-loop/03's builder from
  writing its own task file's Built section (treated as workflow state); builders should be able to.
- The Stop hook counts untracked files another tool created (docs/templates/...)
  as changes after the work file.
- The queue orders proposals by their `date`; there is no explicit order field yet.
- `discipline init` always enables the marketplace plugin; a plugin's own repository (like this one)
  wants it off.

## How to resume

1. Read `.agents/README.md` and the files it lists.
2. Check out your branch; `discipline work` prints (or creates) its work file. Continue from its
   continuation point.
3. Install the tools (see `ENVIRONMENT.md`), run the gate to confirm the tree is green, and check the
   review state.
