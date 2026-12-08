---
title: Evals for the method's prompts
status: proposal             # proposal | accepted | building | built | dropped
date: 2026-12-08
area: [method, review]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The questions in §Q are the user's
> call. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer (2026-12-08) asked how evals could play a role once the feedback loop is in, and after
reading the ideas chose to make them their own proposal: "I think we do another Eval proposal?" The
feedback loop's retro and overlays change prompts that steer every later run; evals are how such a
change is shown to help before it is accepted.

## Summary

- **What is evaluated:** discipline's own prompts: the lens checklists (with any project overlays), the
  verifier, the bar for blocking questions, answer reading, and later the builder. Not the product a
  project builds (that is roadmap item 7, holdout scenarios) and not a project's AI features (the
  `ai-evals` check covers those already).
- **Cases are harvested, not written.** The review history is a labelled set: findings fixed are true
  positives, findings refuted (with the reason) are known non-issues, each tied to the exact code
  reviewed (`refs/review/trees/`). `discipline evals harvest` turns them into case files.
- **Matching without a judge where possible:** a finding matches a case by file, nearby line and `kind`
  (from the feedback loop); a model judges only when that is ambiguous, and the report says how many
  needed one.
- **Rates, not exact answers:** each case runs several times; results are recall and false-positive
  rate per lens, against thresholds.
- **`/discipline:eval-loop`**, a workflow (agents need Claude Code), runs a set against the current
  prompts, or a candidate change against the baseline; results go to `evals/results.jsonl` and an
  "Evals" section of `discipline report`.
- **Never in the gate:** evals spend tokens and vary between runs. They run before a release, when a
  prompt or overlay changes, when the model changes, and before accepting a retro proposal.
- About five days in five build steps; lens reviewers and the verifier first, the rest after.

## Assumptions

None yet: the open points are in §Q.

## Purpose fit

Serves "agents work unattended for days ... without drift" (`docs/SPEC.md` §0): today a change to a
checklist, a skill or an overlay is checked for consistency with the CLI, not for whether agents behave
better. Without evals, the feedback loop's retro can tune the method toward its own numbers (fewer
refuted findings by reporting less). E10 ("AI engineered like code") asks for eval sets; this is the
plugin meeting its own principle. No non-goal is touched.

## 1. Current state

- E10 and the `ai-evals` check require eval sets for prompts in *users' products*
  (`src/discipline/ai_evals.py`); the plugin's own prompts have none (`.agents/STATUS.md` roadmap 8).
- Prompt changes are tested for consistency only: commands and flags exist, checklists are numbered,
  skills are small (`tests/test_plugin.py`).
- The labels exist: `.claude/review/history.jsonl` (status, scenario, verdict, reason, unit, lens, run),
  reviewed snapshots pinned under `refs/review/trees/`; assumptions and decisions record what people
  answered and whether a question held work back. After the feedback loop: `kind` on findings and
  `runs.jsonl` per run.

## 2. Requirements and sources

- Standard library only for the CLI; agents run in a Claude Code workflow, like the two loops.
- A project's cases stay in that project; the plugin's own set comes from this repository and small
  synthetic fixtures, never from users' code.
- Claims match the code: the report states sample sizes and how many matches needed a judge.

## 3. Design

**Case files** (`evals/<target>/<id>.json`, *(convention)* committed, reviewed like code):
`target` (a lens, `verifier`, `blocking`, `answers`), `tree` (the pinned snapshot) or `fixture` (inline
files for synthetic cases), `unit`, `expect` (findings: file, line range, kind, severity at least),
`notExpect` (known non-issues with the refutation reason), `source` (the history entry it came from).

**`discipline evals harvest [--target T] [--since DATE]`**: proposes cases from the history: fixed and
refuted findings with a recoverable tree; skips cases whose tree is gone. Writes them for a person to
keep or drop *(convention: harvested cases are reviewed before they count)*.

**`discipline evals list · score · check`**: what exists per target; score a run's raw results against
the cases (deterministic matching first, ambiguous pairs flagged for the judge); the gate's `check` only
validates case files (they parse, their trees exist), never runs them.

**`/discipline:eval-loop`** (workflow): for each case, check out its tree in a worktree, run the target
prompt as the loops do (read-only, the same agent type and checklist, overlays included), N times
(default 3); judge ambiguous matches; write `evals/results.jsonl` (prompt version = hash of the
checklist and overlay, model, case, run, matched, missed, extra). `--candidate <path>` runs a changed
checklist or overlay next to the current one and reports the difference.

**Thresholds** in `.claude/review/project.json` `evals` (per target: minimum recall, maximum
false-positive rate). A candidate that lowers recall below the baseline beyond noise is reported as a
regression; the retro's proposal includes the comparison for every prompt it changes.

**Leakage and staleness:** case text never goes into checklists or overlays (a test checks that no
case's `scenario` appears in them); a case expires when its unit has changed beyond a threshold since
its tree, and harvest offers a replacement.

## 4. Options considered

- **Hand-written cases only.** Turned down as the main source: slow, and they test what the author
  thought of, not what happened. Synthetic fixtures stay for the plugin's own set and for rare kinds.
- **A model judges every match.** Turned down: a second source of variance and cost; file, line and
  `kind` settle most matches.
- **Evals in the gate.** Turned down: tokens on every commit, and flaky by nature.
- **An external eval framework or service.** Turned down: a dependency and data leaving the machine.

## 5. Tests and verification

- Case-file parsing and validation, round trip; harvest from a fixture history with real trees in a
  temporary git repository; matching (exact, nearby line, kind mismatch, ambiguous); scoring and
  thresholds; the leakage test; expiry.
- The workflow through the existing harness (`tests/run_workflow.js`) with stubbed agents.
- Dogfood: harvest this repository's history, keep the good cases, run the set on the current
  checklists and record the baseline.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Case files, `evals list · check`, the gate check | 0.5 day |
| 2 | `evals harvest` from history and pinned trees | 1 day |
| 3 | Matching and `evals score`, thresholds | 1 day |
| 4 | `/discipline:eval-loop` workflow, `--candidate`, results log, report section | 1.5 days |
| 5 | This repository's baseline set; docs, CHANGELOG, `/discipline:retro` uses the comparison | 1 day |

## Q. Questions for the user

1. **Targets in the first release.** Options: (a) lens reviewers and the verifier *(recommended)*; (b)
   also the blocking bar and answer reading; (c) also the builder.
2. **Runs per case.** Options: (a) 3 *(recommended)*; (b) 5, steadier rates at higher cost.
3. **Should a regression block a retro proposal's acceptance?** Options: (a) no, it is reported in the
   proposal and the person decides *(recommended)*; (b) yes, the proposal is marked blocked until the
   regression is fixed or waived.
4. **Where cases live.** Options: (a) `evals/` at the repository root *(recommended)*; (b)
   `.claude/review/evals/`, next to the review state.

## Q-a. Answers

## Built
