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

- [x] **A13. In a diff review, what counts as a skipped file?** — built (task harness-independence/01 · plugins/discipline/src/discipline/prompt.py reviewer_prompt (step 3 and the skipped line))
  The reviewer prompt said to review the changes, then to list any unit file not read in full. Reviewers of large changed files read only the diff and listed them, so the units stayed unmarked and the batch commit failed (build loop run 2026-12-28). The spec only says a changed unit is reviewed as a diff.
  - [x] A changed file whose changes weren't all read; unchanged parts of changed files aren't skips _(recommended, built)_
  - [ ] Any changed file not read in full (diff reviews of large files then read them whole)
  - [ ] Nothing in a diff review counts as skipped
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
