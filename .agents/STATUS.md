# Status (last updated 2026-12-31)

<!-- What everyone shares: the roadmap and the shared open questions. A snapshot of
now, not a log: rewrite sections in place, never append history. Each branch's own continuation point
is in .agents/work/<branch>.md (`discipline work`), with who works on it and what it owns. Done roadmap items move to HISTORY.md the day
they are merged; answered questions become decisions in docs/decisions/; a follow-up not taken up
within a phase goes onto the roadmap or is dropped with a one-line reason. Budget: 150 lines
(`discipline handover`). -->

## Roadmap (in the user's order)

<!-- Numbered items, each with its state (done / in progress on <branch> / next), a pointer to its
proposal and decisions, and who ordered it, with the date. -->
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
6. **Feedback loop: signals, a visual report, a retro, overlays** — released in 0.7.0 (2026-12-14): accepted
   2026-12-08, tasks in docs/tasks/feedback-loop/ all done (`docs/proposals/feedback-loop.md`; maintainer,
   2026-12-08: "how could we make the plugin more adaptable and self-improving?", "I think we can have
   it."). Takes in the former "Metrics" item.
7. **Holdout acceptance scenarios** — later: scenarios builders can't see, checked after the build.
8. **Eval sets for the prompts** — next: proposal written (`docs/proposals/evals.md`), waiting for answers (maintainer, 2026-12-08: "I think we do
   another Eval proposal?"); labels harvested from the review history, run outside the gate.
9. **Gate speed: measured, cached, affected-only while building, batched commits** — released in
   0.7.0 (2026-12-14; maintainer: "this becomes 0.7.0", "let's tag and push 0.7.0 now"). `docs/proposals/gate-speed.md`, accepted 2026-12-14 with the recommendations; tasks 01-13 in
   `docs/tasks/gate-speed/` (01 review context first: "Reviewers should know why something changes.
   This is fundamental."; 07-09 who pushes and the build-loop follow-ups; 10-13 from published
   practice; 06 the docs, last). Its assumptions were all confirmed 2026-12-14. This
   repository has `build.batch` 3 (§Q-a 3) and, since 2026-12-17, an `affectedGate`
   (`.github/affected.py`: tests chosen from the import graph), so batches of 3 are in effect. 0.7.1 (2026-12-16) fixed build-loop commit stalls a user reported; a pushed v* tag now drafts the GitHub release.

10. **Harness independence: a DAG runner in the CLI, any agent CLI as a runner** — phase 1 done
   (unreleased; goes into 0.9.0 with what follows, decision 2026-12-29-the-next-release-is-0-9-0-with-no-intermediate-releases):
   `discipline prompt`, the per-step evidence, the lens registry, `Fixes:` and escaped defects, the docs
   (tasks `docs/tasks/harness-independence/01`-`05`, SPEC §6.8). Proposal
   `docs/proposals/harness-independence.md`, accepted 2026-12-28 (maintainer: work must also run with
   Codex and/or Copilot; Pi added later); SPEC §0 changed (decision
   2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness). The loops still run only on
   Claude Code. Each phase a proposal of its own, in this order (its §7):
   1. phase 2: built (unreleased, into 0.9.0): `discipline run` (the DAG runner, its Claude Code adapter,
      a worktree and branch per run with claims and delivery by merge, `run status` with ETA),
      `discipline pipelines` and the pipeline files, the docs (SPEC §6.9; tasks
      `docs/tasks/dag-runner/01`-`15`; `docs/proposals/dag-runner.md`); no sandbox awareness (decision
      2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs). The workflows stay the
      default in a session. The phase's live run (proposal §5, §Q-a 5) done 2026-12-31: `discipline run
      build --proposal dag-runner --max 1` built, reviewed, committed and delivered dag-runner/15 (022a0a8)
      in 17 min for $2.06; the two earlier attempts ($0.26) found the fixes a366c4b and 870ff41
      (assumption dag-runner#a93). **Next:** phase 3;
   2. phase 3: the benchmark of the workflows against the runner, then the workflows deprecated;
   3. phase 4: the Codex, Copilot, Pi and Antigravity adapters, with their cost and billing per step;
   4. phase 5: worktrees for every node, rebase and squash delivery, PRs and merge queues, detect then ask;
   5. phase 6: `AGENTS.md` and `.discipline/`, with the migration;
   6. phase 7: the retro's triggers and self-sizing, loop-time signals, the shift-left ladder, autonomy;
   7. phase 8: starting on acceptance (local watcher, CI job); later, removing the workflows.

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
- A builder that needs a one-line change outside its paths can only
  fail; the loop could offer to widen `owns` (recorded as an assumption) instead.
- The read-only reviewers' guard (`hooks/readonly_guard.py`) doesn't refuse `discipline gate`, which
  writes `.claude/review/runs.jsonl` and `gate.jsonl`; the read-only check (`review touched`) catches it
  only afterwards. The guard could deny it to `discipline:review-reader`.
- Code tasks keep failing on tests that pin the docs (the README's command table, the retro skill's
  signal table, in `tests/test_plugin.py`) unless they own those files, so the docs task fixes them
  later. A task that adds a command or a signal could own the line it needs, or the pins could move to
  the docs task's acceptance.
- From the gate-speed build: the guard doesn't refuse `discipline build approve` to the read-only
  reviewers or the review loop's fixer (only the working skill's rule stops them); an invalid
  units file crashed every command on import (review.py loaded it at module level; read on use since
  configs-in-yaml/02); the `quality`
  signal can take a `scope: smoke` row as a task's first verify row; `discipline gate` can't run the
  smoke by hand; the `(assumed …)` marker check misses markers wrapped over two lines.
- From the 0.7.1 sweep (same class as the generated-code stall, not fixed yet):
  `review mark` advances every ledger unit whose hash changed since the plan, not only the units the run
  reviewed or the fixer touched, so a concurrent edit (another session, a person) elsewhere is recorded
  as reviewed (review.py `cmd_mark`); the build loop counts a review with partial units or units left
  over (`remainingUnits`) as complete, so the commit refuses and the loop stops again
  (build-loop.js `reviewUnits`); `tasks.unreviewed` takes the lenses from the current units.yaml, the
  review from the base's, so a task adding a lens needs a second review run; symlinks are hashed by
  target in the working tree but left out of git-tree hashes (`repo_files` vs `tree_entries`); the
  retro's review timing (`signals.reviewed_at`) doesn't count pairs already current.
- From a user's report (2026-12-15): the build loop's commit stops on duplicates the review fixer
  wrote (the fixer's gate is lint + affected tests, not the project's duplication check) and on new
  files the fixer or a person made outside the tasks' paths (`build commit` refuses to leave out new
  code files). A proposal could keep new files the review run made and give the fixer the static checks.
- The builder's guard blocked feedback-loop/03's builder from
  writing its own task file's Built section (treated as workflow state); builders should be able to.
- The Stop hook counts untracked files another tool created (docs/templates/...)
  as changes after the work file.
- The queue orders proposals by their `date`; there is no explicit order field yet.
- `discipline init` always enables the marketplace plugin; a plugin's own repository (like this one)
  wants it off.
- SPEC §0's users line ("teams … using Claude Code"): the maintainer kept it on 2026-12-30 and asked to
  revisit it after harness-independence phase 2 (docs/assumptions/harness-independence.md#a20).
- `discipline review plan` has no dry run: checking a plan holds its units for 3 h.
- Build loop (2026-12-30): it reviews a closed batch while another task's unverified edits are in the
  tree; it doesn't resume a task still building before committing others; a task's commit takes any new
  file under docs/ present at its verification (16d0326 took docs/proposals/dag-runner.md, written by
  the orchestrator meanwhile); 60a1d11 is labelled harness-independence/05 but holds settled answers.
- `discipline tasks list` shows a committed task as `built`, not `done`, while another task's uncommitted
  edits change its units (done-ness is read from the units' current content; `tasks.committed_reviewed`
  reads the commit's). Seen during the dag-runner build; it clears once the edits are committed.
- dag-runner 07 and 08 left some build-loop and review-loop scenarios unported to the fake runner (the
  usage guard, heartbeats, among others: run 12's problems in `.claude/review/runs.jsonl`).
- Claude Code caches a workflow script per session: a session keeps running the build-loop.js it
  started with until `/reload-plugins`.
- The guard's builder patterns match a command's whole text, so a heredoc that only names
  `discipline run stop` in a string is denied (the first live run's builder). Harmless since 870ff41
  (the agent works around it), but the guard could skip quoted text.
- A run's delivery waits while the target's checkout has an uncommitted `.claude/review/runs.jsonl`
  (the workflows' `build record` leaves it so) because the run's record commit changes it too;
  `discipline run deliver` then merges. The workflows could commit their record, or delivery could
  carry it over.
- accept-to-build and harness-independence have every task done: set their status (a check warning).

## How to resume

1. Read `.agents/README.md` and the files it lists.
2. Check out your branch; `discipline work` prints (or creates) its work file. Continue from its
   continuation point.
3. Install the tools (see `ENVIRONMENT.md`), run the gate to confirm the tree is green, and check the
   review state.
