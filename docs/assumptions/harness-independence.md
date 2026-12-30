# Assumptions: Harness independence - a DAG runner in the CLI, any agent CLI as a runner, evidence and cost at every step

Proposal: [docs/proposals/harness-independence.md](../proposals/harness-independence.md) · its tasks: `discipline tasks list --proposal harness-independence`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [x] **A10. Can `overrides.rules` also replace a custom lens's rule?** — built (task harness-independence/03 · plugins/discipline/src/discipline/lenses.py validate)
  With built-in lenses only, each lens has exactly one place where its rule lives.
  - [ ] No, built-in lenses only; for a custom lens the error says to set `customLenses.<name>.when` _(recommended, built)_
  - [ ] Yes, and it wins over the lens's own `when`
  - [x] Other: neither; lenses become project-owned config generated from the plugin's starter templates, with no overrides. Commit task 03 as built; a separate proposal (after phase 1) replaces `overrides.rules`, with provenance and an upgrade diff, profile changes suggesting lenses, and a migration from today's config

- [x] **A14. Which tasks count as fix tasks, and what does their `Fixes:` line name?** — built (task harness-independence/04 · plugins/discipline/src/discipline/trace.py fix_of; docs/SPEC.md §6.1 (#a14))
  The brief says to count tasks built from an answer that asks for a change. A blocking question's task builds something new rather than fixing anything, so it isn't counted.
  - [x] A task with `fixes:` in its front matter (those values), or one built from an answered assumption or review question (`from:`) whose settled line says "changed from what was built". The line names the task that built the guess, and is left out when the checklist names no task. _(recommended, built)_
  - [ ] Every task with `from:`, including answers to blocking questions where nothing was built
  - [ ] Only tasks with an explicit `fixes:` field
  - [ ] Other:

- [x] **A15. What window limits escaped defects?** — built (task harness-independence/04 · plugins/discipline/src/discipline/signals.py escaped_fixes / escaped_findings; docs/SPEC.md §6.1 (#a15))
  The brief asks that a fix of lines from outside the window not count, but names no window. Defects found later than two weeks after the work are missed with the default.
  - [ ] The rework window, `retro.reworkDays` (14 days by default), for both kinds of event _(recommended, built)_
  - [x] A setting of its own (e.g. `retro.escapedDays`) with a longer default such as 90 days
  - [ ] No window at all
  - [ ] Other:

- [x] **A16. How is a finding placed in code the lens passed before?** — built (task harness-independence/04 · plugins/discipline/src/discipline/signals.py escaped_findings; docs/SPEC.md §6.1 (#a16))
  The records hold the finding's file, line and tree, and a tree per fully reviewed unit. A finding about new code that points at an unchanged line counts.
  - [x] By line position: the latest real pass of the same unit and lens before the finding, whose tree is the trees.jsonl row written at the same time, must hold the line. That means the line is not among those changed between that tree and the tree the finding was raised on. Confirmed defects only (fixed, or rejected by the fixer). _(recommended, built)_
  - [ ] By the line's text appearing anywhere in that file in the passed tree
  - [ ] Any earlier pass of the unit, whatever lens
  - [ ] Other:

- [x] **A17. When does a `Fixes:` value count as a task id?** — built (task harness-independence/04 · plugins/discipline/src/discipline/trace.py resolve_fix; docs/SPEC.md §6.1 (#a17))
  Tasks can be dropped or moved later. A commit counts only when it resolves in the repository.
  - [x] When it has the form `<proposal>/<NN>`, whether or not the task file still exists _(recommended, built)_
  - [ ] Only when a task file with that id exists, otherwise unresolved
  - [ ] Other:

- [x] **A18. Does a fix that only adds lines count against the commit its `Fixes:` names?** — built (task harness-independence/04 · plugins/discipline/src/discipline/signals.py escaped_fixes; docs/SPEC.md §6.1 (#a18))
  The brief defines the event by blame. A fix that adds a missing check changes no old lines.
  - [x] No: only lines the fix changes or deletes are blamed, so a fix that only adds lines counts against nothing _(recommended, built)_
  - [ ] Yes: a named commit that was reviewed counts even when no changed line blames to it
  - [ ] Other:

- [x] **A19. A batch commit with one fix task counts as a fix for every line the other tasks in the batch changed** — built (plugins/discipline/src/discipline/signals.py:895)
  Review (behaviour): `build commit` writes one commit per batch (build.batch is 3 here), with a `Task:` line per task and a `Fixes:` line for each fix task (build.py `message`). In `escaped_fixes`, `is_fix` is true for the whole commit if any of its tasks is a fix task or any `Fixes:` is present. Every changed or deleted line in the commit is then blamed, including lines rewritten by the non-fix tasks. In the build loop, task commits usually carry `Verified: ..., review`, and later tasks of a proposal often edit the files earlier tasks wrote. So a batch [fix task, feature task, feature task] reports the feature tasks' ordinary edits of reviewed code within 14 days as escaped defects. SPEC §6.1 says 'a commit ... whose Task: trailer names a fix task' and does not say what happens to batches.
  - [x] Blame only the files matching the fix tasks' `paths` when a commit names tasks that are not fix tasks (a commit with a hand-written `Fixes:` and no Task: stays whole). Record it as an assumption and in SPEC §6.1. _(recommended, built)_
  - [ ] Current: the whole batch commit counts as the fix
  - [ ] Blame only the files matching the fix tasks' `paths` in a batch commit that also names non-fix tasks
  - [ ] Skip batch commits that mix fix and non-fix tasks (counted apart as untold)
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/signals.py", "lens": "behaviour", "title": "A batch commit with one fix task counts as a fix for every line the other tasks in the batch changed", "unit": "feedback"} -->

- [x] **A20. Should SPEC §0's users line, "teams (and solo developers) using Claude Code", change with this phase?** — built (task harness-independence/05 · docs/SPEC.md §0; README.md "Which agents run it.")
  The brief asked whether the line still reads true. It does, so the README says plainly that Claude Code is the only harness for now.
  - [x] Leave §0 unchanged: it still reads true while Claude Code is the only harness, and §0 changes only with the user _(recommended, built)_
  - [ ] Widen it to any agent CLI now
  - [ ] Other:

- [x] **A21. Where does the new SPEC subsection go?** — built (task harness-independence/05 · docs/SPEC.md §6.8)
  Decisions and tests cite "6.6" and "6.7"; renumbering would break those references.
  - [x] Append it as §6.8, so §6.6 and §6.7 keep their numbers _(recommended, built)_
  - [ ] Insert it before §6.6 and renumber
  - [ ] Other:

- [x] **A22. What does the migration promise a project that runs its own copy of a workflow?** — built (task harness-independence/05 · CHANGELOG.md Unreleased, Migration, "The prompts.")
  Checked in the code: `review.step_rows` returns nothing when `steps` is absent, and `build plan` still gives the briefs.
  - [x] Its copy keeps working (the commands take what they took before; steps are optional), but its agents keep the copy's prompts and its runs log no steps; to get the CLI's prompts and step records, take the plugin's new workflow again _(recommended, built)_
  - [ ] Require such projects to re-copy the workflow
  - [ ] Other:

- [x] **A23. Should the CHANGELOG say that `overrides.rules` may be replaced before release?** — built (task harness-independence/05 · CHANGELOG.md Unreleased, "The lens registry.")
  Decision 2026-12-29-the-next-release-is-0-9-0-with-no-intermediate-releases says a feature replaced before 0.9.0 never ships.
  - [x] Yes, one line: docs/proposals/project-owned-lenses.md may still replace it, and that proposal is not yet accepted _(recommended, built)_
  - [ ] Leave it out
  - [ ] Other:

- [x] **A24. Is the STATUS roadmap item marked "phase 1 done" before this task is reviewed and committed?** — built (task harness-independence/05 · .agents/STATUS.md roadmap item 10)
  STATUS is a snapshot meant to be right once this change is committed.
  - [x] Mark it done now, since this task completes phase 1 and the loop commits it _(recommended, built)_
  - [ ] Write "in review" and leave it for a later handover
  - [ ] Other:

## Settled

- A1. How do read-only agents (skeptic, second verifier, delta reviewer) get the inputs only the workflow has? → An `input:<step>` low-effort agent writes a JSON file before each read-only agent, which then runs `discipline prompt <role> --input FILE` (about one extra cheap agent per verifier or delta call) (maintainer, 2026-12-28) → docs/decisions/2026-12-28-read-only-agents-get-their-inputs-from-an-input-writer-step.md (task harness-independence/01)
- A2. The builder's brief is now read when the agent starts, so its front matter shows the task as building (with started and base) instead of ready, as the plan's brief did. Is that acceptable? → Read the brief when the agent starts (the task already shows building, started and base) (maintainer, 2026-12-28) → docs/decisions/2026-12-28-the-builder-s-brief-is-read-when-the-agent-starts.md (task harness-independence/01)
- A3. What are the role names of `discipline prompt`? → builder, repairer, batch-repairer, slicer, reviewer, skeptic, second-verifier, fixer, delta-reviewer (maintainer, 2026-12-28) → docs/decisions/2026-12-28-the-prompt-command-s-roles-are-agent-nouns.md (task harness-independence/01)
- A4. Is the record step itself left out of the recorded steps? → Leave it out: it writes the steps, so its own result and time aren't known yet (`agents` still counts it, so steps = agents - 1) (maintainer, 2026-12-28) → docs/decisions/2026-12-28-the-record-step-is-left-out-of-the-recorded-steps.md (task harness-independence/02)
- A5. How does the workflow get each agent's prompt hash? → The agent returns `promptHash` from `discipline prompt … --json | grep -o '"hash": "…"'` after following the plain command (maintainer, 2026-12-28) → docs/decisions/2026-12-28-each-agent-returns-the-hash-of-its-own-prompt.md (task harness-independence/02)
- A6. Where do the per-step figures go in `retro --json`? → `signals.cost.steps`: a judged block inside the cost signal (maintainer, 2026-12-28) → docs/decisions/2026-12-28-the-per-step-figures-go-inside-the-cost-signal-of-retro-json.md (task harness-independence/02)
- A7. What role do bookkeeping steps (plan, prepare, integrate, commit, input steps, quota) get? → `command`, after the proposal's §3.2 node type (maintainer, 2026-12-28) → docs/decisions/2026-12-28-bookkeeping-steps-get-the-role-command-in-the-step-log.md (task harness-independence/02)
- A8. Which profile key lets a project replace a built-in lens's rule? → `overrides.rules: {lens: {when, why}}` (maintainer, 2026-12-28) → docs/decisions/2026-12-28-overrides-rules-replaces-a-built-in-lens-s-rule.md (task harness-independence/03)
- A9. What reasons does `discipline lenses show` print for lenses decided by the project's own rules? → Custom lens off by its `when`: `custom: <why> (its rule does not hold)`. Built-in lens under `overrides.rules`: `project rule: <why>`, and when off the same text plus ` (its rule does not hold)` (maintainer, 2026-12-28) → docs/decisions/2026-12-28-lenses-show-gives-a-project-rule-s-why-with-does-not-hold-wh.md (task harness-independence/03)
- A11. Does every built-in lens use one shape (`cases`), or a simple `when`/`on`/`off` shape plus a separate first-match form for localisation? → One shape, `cases: [{when, on, why}]`, where the first rule that holds decides and the last is `always` (maintainer, 2026-12-28) → docs/decisions/2026-12-28-the-built-in-lens-rules-take-one-shape-cases.md (task harness-independence/03)
- A12. How does a Claude Code workflow time its agent steps, when its runtime gives a script no clock? → Leave them untimed: started is the run's start, seconds null (unknown, never estimated) until the phase 2 runner times its own nodes (maintainer, 2026-12-28) → docs/decisions/2026-12-28-agent-steps-in-claude-code-workflows-stay-untimed-until-the-.md (task harness-independence/02)
- A13. In a diff review, what counts as a skipped file? → A changed file whose changes weren't all read; unchanged parts of changed files aren't skips (maintainer, 2026-12-29) → docs/decisions/2026-12-29-a-diff-review-s-skips-are-only-changed-files-whose-changes-w.md (task harness-independence/01)
