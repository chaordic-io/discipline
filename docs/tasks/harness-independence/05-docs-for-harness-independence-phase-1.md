---
title: Docs for harness independence phase 1
proposal: docs/proposals/harness-independence.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [README.md, CHANGELOG.md, .agents/STATUS.md, plugins/discipline/skills/, plugins/discipline/README.md, plugins/discipline/tests/test_plugin.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [harness-independence/01, harness-independence/02, harness-independence/03, harness-independence/04] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [§0, §6, §6.1]         # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_plugin.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-29T13:43:11.451Z'
base: 550222278a10a441ea6a7302a410e096845ae942
built: '2026-12-29T13:53:58.557Z'
built-tree: 486e09098bfbc25b190a6c1396dd8d4a2d63b97d
units: [cli, feedback, gate, method, records, review-loop]
blocked-by:
---

## Brief

<!-- What to build, precisely enough for an agent that knows nothing else: the proposal's build step,
the spec sections and decisions it rests on, and what done looks like (the acceptance tests). -->
Build step 5 of docs/proposals/harness-independence.md (§3.1, §3.3, §3.9, §3.10, §3.12, §7). Tasks
01-04 each updated the spec for their own behaviour; this one makes the docs whole and consistent.
- **docs/SPEC.md §6:** a short subsection on the boundary (§3.1: discipline orchestrates and
  verifies, harnesses act; no model API, no agent tool loop; citing decision
  docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md and §0),
  and one place that ties together what phase 1 built: `discipline prompt` (01), the per-step evidence
  (02), the lens registry (03), the `Fixes:` trailer and the escaped-defect signal (04). Link rather
  than repeat what 01-04 wrote; fix any contradiction between them.
- **README.md:** the command table and the method text name `discipline prompt`, the step evidence in
  retro and report, the lens registry and `Fixes:`, claiming only what is built. Check `§0`'s users
  line still reads true for what is built (Claude Code is still the only harness the loops run on in
  this phase; say so plainly, and that the other harnesses come with later phases).
- **CHANGELOG.md:** an "Unreleased" section (no version or tag: releasing is the maintainer's) with
  each change and its migration note: the runs log's new step records (older logs still read), the
  lens registry (profiles unchanged; the new `when` and override keys optional), the `Fixes:` trailer
  (new commits only), and whatever 01's way of calling `discipline prompt` changes for a project that
  copied or overlaid the workflows. Name what `/discipline:upgrade` applies, if anything.
- **Skills:** `plugins/discipline/skills/` consistent with the CLI and README for these changes (the
  retro skill reads the new signals; the working skill names `Fixes:`), E10: say in Built what
  behaviour each prompt change makes.
- **.agents/STATUS.md:** a roadmap item for harness independence with phase 1 done and the follow-up
  proposals of the proposal's §7 listed as next, in that order (phases 2-8, each a proposal of its
  own: the DAG runner with the Claude Code adapter; the benchmark; the Codex, Copilot and Pi adapters;
  worktrees and delivery; `AGENTS.md` and `.discipline/`; the retro's triggers and autonomy; starting
  on acceptance), within the file's 150-line budget (`discipline handover`).
- Fill in the proposal's "## Built" section with what phase 1 built, pointing at the tasks.

## Tests

<!-- How this task proves it works: the acceptance tests (named in `acceptance:`, which must exist and
change with the task), and the kinds it needs: property or fuzz tests for parsers, conversions and
invariants; tests against the real service for code that talks to one (E5); a regression test that
fails without the fix. `discipline tasks built` refuses code changed without a test, unless waived
with the reason (`--no-tests "<reason>"`). -->
- `tests/test_plugin.py`: the existing pins (every command and flag the README and skills name exists;
  the command table covers the CLI) pass; add a pin where a new claim can be tied to the code (e.g. the
  README's or CHANGELOG's mention of `Fixes:` matches the trailer `trace` reads, the registry's lens
  names match the README's lens list). If nothing new can be pinned, waive with the reason.
- `discipline handover` (STATUS within budget) and `make check`.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->
- **SPEC:** a new §6.8 (the boundary, where things stand, what phase 1 built), linking §6.1, §6.6 and
  §6.7 rather than repeating them, appended rather than inserted so the decisions citing "6.6" and
  "6.7" keep their numbers; §6 intro points to it; a sentence of §6.1's step lines that repeated what the
  same bullet said (the prompt hash, the role `command`) removed. No contradiction found between 01-04.
  §0 is unchanged: its users line ("teams ... using Claude Code") still reads true for what is built.
- **README:** "Not included" no longer says "hosting or scheduling agents outside Claude Code" (§0's
  non-goal changed); a "Which agents run it." paragraph says plainly that Claude Code is the only
  harness the loops run on and that the CLI runner and the Codex, Copilot and Pi harnesses are later
  phases, not built; the `Fixes:` trailer under Traceability; "The rules are data." (the registry, the
  rule operators, an `overrides.rules` example) and `when` for custom lenses; the runs log's step lines;
  the Cost row and the `retro`/`lenses` command rows; "Changing the method" names `lenses.json`
  instead of `CATALOGUE` and `decide`. The plugin README lists every command, `prompt` among them.
- **Prompt change (E10):** the retro skill's `cost` row now tells the retro agent to read `cost.steps`
  (a role whose `failed`, `medianSeconds` or `p90Seconds` stand out), to propose a `builder` or lens
  overlay for such a role or an upstream lesson where the role has no overlay, and never to treat
  `untimed`, `noTokens` or `noCost` as a cost to cut. The working skill already names `Fixes:` (task 04).
- **CHANGELOG:** "## Unreleased" (no version or tag) with the four changes and their migration notes.
- **STATUS:** roadmap item 10 with phase 1 done and phases 2-8 next, in §7's order (122 lines).
- **Tests:** `tests/test_plugin.py` `HarnessIndependenceDocsTest`: the Unreleased section (above the
  current release, every prompt role, each migration note, every command and flag it names exists, the
  `.claude/build/` ignore line); the README's harness paragraph and `Fixes:` claims (the workflows call
  `discipline prompt`, `build.message` writes the trailer); the README's lens table equals the
  registry's lenses, its operator list equals `lenses.OPERATORS`, and its `overrides.rules` example
  decides as it says; the retro guide's per-step keys are the ones `signals.steps_signal` returns; SPEC
  §6.8 links the decision and the sections it ties together.
