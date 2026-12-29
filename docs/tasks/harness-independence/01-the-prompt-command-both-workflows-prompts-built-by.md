---
title: 'The prompt command: both workflows'' prompts built by the CLI'
proposal: docs/proposals/harness-independence.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/prompt.py, plugins/discipline/src/discipline/cli.py, plugins/discipline/src/discipline/review.py, plugins/discipline/src/discipline/build.py, plugins/discipline/workflows/build-loop.js, plugins/discipline/workflows/review-loop.js, plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py, plugins/discipline/tests/test_review_context.py, plugins/discipline/tests/test_checks_from_base.py, plugins/discipline/tests/test_plugin.py, README.md, .claude/review/units.json] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§6, §6.2, §6.3]       # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_prompt.py, plugins/discipline/tests/test_build_loop.py, plugins/discipline/tests/test_review.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-28T14:15:27.553Z'
base: 06839bee136c461f92d6aa488de11966ce5d857f
built: '2026-12-28T14:48:14.969Z'
built-tree: 82c7e83a144726946c8e8f8cabe6cdeae99b300d
units: [cli, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 1 of docs/proposals/harness-independence.md (§3.3 "Prompts are the CLI's", §3.1; decision
docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md; E2, E10).
Goal: one prompt per role, built by the CLI, whatever runs it, so the later DAG runner (phase 2) and
every harness adapter give agents the same text the workflows give today.
- New module `plugins/discipline/src/discipline/prompt.py` (standard library only), wired into
  `cli.py` as `discipline prompt <role> [role arguments] [--json]`. Roles are those the two workflows
  spawn today: in `workflows/build-loop.js` the builder (`builderPrompt`), the repairer (the builder
  prompt with the failed check's output), the batch repairer (`batchRepairPrompt`) and the slicer
  (`slicePrompt`); in `workflows/review-loop.js` the reviewer, the skeptic (verify), the second
  verifier (verify2), the fixer (`fixPrompt`, also its delta rounds) and the delta reviewer. The small
  bookkeeping steps (plan, touched, record, commit, push), which only run a command and return its
  output, may stay in the workflows; say in the Built section which you moved and which you left.
- The prompt text moves from the JS templates into the CLI with the same wording and the same parts
  (task brief, settings from `project.json`, review context from the plan, checklists from before the
  change via `discipline review checklist`, overlays, the blocking bar, the schemas' field meanings).
  This step changes no agent's behaviour: the text an agent ends up acting on is the same as before,
  apart from how it gets it.
- The workflows call it. Claude Code's workflow runtime has no shell of its own: every CLI call goes
  through an agent (the `plan` step runs `discipline build plan` and returns its JSON). Pick the way
  the workflows obtain the CLI's prompt and record it as a technical decision with the alternatives
  turned down. Recommended: the pattern `discipline review checklist` already uses, a short prompt
  telling the agent to run `discipline prompt <role> …` first and follow what it prints, with the
  dynamic inputs that only the workflow has (a failed gate's output, the findings to verify or fix)
  written to a file under `.claude/build/` or `.claude/review/` that the command reads (`--input
  FILE`), never pasted into a shell argument. Alternative: the plan step returns the prompts.
- `--json` prints `{role, prompt, hash}` with `hash` the SHA-256 of the prompt text, which step 2
  (harness-independence/02) records as the prompt hash; keep the function that computes it public.
- An unknown role, a missing task or unit, or a malformed input file exits non-zero with a one-line
  message naming what was wrong.
- Add `prompt.py` and `tests/test_prompt.py` to the right unit in `.claude/review/units.json` (the
  `review-loop` or `cli` unit; the gate fails on uncovered files).
- README: a row for `discipline prompt` in the command table (`tests/test_plugin.py` pins the table to
  the CLI); the full docs are harness-independence/05. Update docs/SPEC.md §6 where it says where the
  loops' prompts come from.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
- `tests/test_prompt.py`: for each role, the prompt holds its parts (pin the load-bearing sentences
  and placeholders filled: the task id and title, the owned paths, the gate commands, the blocking bar,
  the lens checklist reference, the review context's "Why this changed"); the hash is stable for the
  same inputs and changes when an input changes; unknown role, missing task, malformed input file each
  exit non-zero with the message; `--json` round-trips. Run against a temporary repository with
  `tests/test_team.py` `Repo` where the role reads tasks or the review state, never this repository.
- `tests/test_build_loop.py` and `tests/test_review.py` (through `tests/run_workflow.js`): each agent
  step's prompt now points at `discipline prompt <role>` with the right arguments, and the dynamic
  inputs reach the command; every existing behaviour test still passes unchanged (an expected prompt
  string that moved may follow the text to where it now lives, cited to this task).
- `make lint` (the workflows still parse) and `make check`.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- `discipline prompt <role>` (`src/discipline/prompt.py`, docs/SPEC.md §6.6): builder, repairer,
  batch-repairer, slicer, reviewer, skeptic, second-verifier, fixer, delta-reviewer; `--json` with the
  SHA-256 (`prompt.prompt_hash`). How the workflows get it: technical decision
  docs/decisions/2026-12-28-the-loops-agents-get-their-prompts-from-discipline-prompt.md.
- **Moved into the CLI:** every agent prompt of both workflows: `builderPrompt` (builder and repairer),
  `batchRepairPrompt`, `slicePrompt`; the reviewer's, skeptic's (`askVerifier`, also its retry), second
  verifier's, `fixPrompt` (also its delta rounds) and the delta reviewer's, with `PROJECT_DEFAULTS`,
  `BLOCKING`, the "Why this changed" section and its fallbacks. **Left in the workflows:** the bookkeeping
  steps that run one command and return its output: in the build loop plan, prepare, integrate, built,
  resume, confine, unconfine, reopen, commit, push, record, answers and listing assumptions (resume and
  confine now also write the repair's input); in the review loop plan, quota, touched and record, plus the
  new `input:<step>` steps that write a read-only agent's input.
- Same wording: before the templates were removed, the CLI's text was compared with theirs on 98 prompts
  (every role, smoke and affected gates, worktrees, repairs, edited checks, carried findings): all
  identical. `tests/test_prompt.py` `TemplateTest` pins two of them in full.
- `review plan` saves the project's settings with the run (`run.json` `project`) and prints `run` (its
  start); `build.loop_settings` is the settings `build plan` gives, shared with the builders' prompts.
- Assumptions (docs/assumptions/harness-independence.md): a1 the input step before each read-only agent
  (one more low-effort agent per verifier and delta call); a2 the builder's brief read when it starts
  (front matter shows `building`, `started`, `base`); a3 the role names.
