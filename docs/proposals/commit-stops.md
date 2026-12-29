---
title: Fewer build-loop commit stops - the review run's new files, the fixer's static checks, paths that fit
status: proposal             # proposal | accepted | building | built | dropped
date: 2026-12-15
area: [build, review]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

A user reported (2026-12-15, via the maintainer) that the build loop's commit step stopped four ways in
their project, each needing a person for 20-40 minutes: duplicated code the gate refuses (often test setup
the builders or the review fixer wrote twice), a new file just outside a task's paths, review bookkeeping
for a generated API client (fixed in 0.7.1), and real failures of the full gate (working as intended). A
task also stopped at verification because its paths left out the API contract file. The maintainer asked
for an analysis, then: "Take your recommendations", which included writing this proposal after 0.7.1.

## Summary

- **The commit keeps the new files the review run made.** A new file the review loop's fixer creates
  (a shared test helper, say) is reviewed by the delta reviewer, yet `discipline build commit` leaves it
  out as nobody's, and refuses when it is code. The review loop records the new files its fixer made, and
  the commit keeps them like the tasks' own.
- **The batch repair may add a new file outside the tasks' paths** when the gate's failure asks for it
  (a shared helper to remove a duplicate), recorded as an assumption and reviewed with the repair.
- **The fixer's gate covers every static check of the full gate.** The fixer runs `fixGate` (prose) or
  the affected gate; a project whose `fixGate` leaves out a static check of the full gate (duplication,
  types, audits) meets it only at the commit. Bootstrap and `/discipline:upgrade` ask for `fixGate` as
  "every static check of the gate", and the retro gets a signal: commit gates that failed after a clean
  verification and review, by the check that failed, proposing to add it to `fixGate`.
- **Paths that fit.** A builder that needs one file just outside its paths reports it; the loop widens
  the task's `owns` by that file, records it as an assumption, and verifies again, instead of failing.
- About three days, in five build steps; a minor release (0.8.0), as it changes what the loops do.

## Assumptions

- Files the review run made are trusted to the same degree as the fixer's other changes: the delta
  reviewer saw them. (Q1)
- Widening `owns` by a file is reversible and visible (an assumption item and the task file), so the
  loop may do it without asking; a widening into a unit that needs a person (`human: true`) is never
  automatic. (Q3)

## Purpose fit

Section 0: "agents work unattended for days on accepted proposals without drift". Each stop here is a
person's time on bookkeeping, not on a defect; none of the changes lets unreviewed or failing code in.

## 1. Current state

- `build.new_files_for` (`plugins/discipline/src/discipline/build.py`) keeps new files under the tasks'
  paths, the records, and those their verification saw; others are left out, and a left-out code file
  refuses the commit.
- The review loop's fixer runs `fixGate` plus the affected tests, or `discipline gate --affected`
  (`workflows/review-loop.js` `fixerGate`); the full gate runs only at the commit.
- `discipline build repair` confines the batch repair to the tasks' joint paths.
- A builder that needs a path outside its `owns` can only fail (`.agents/STATUS.md`, follow-ups).

## 3. Design

1. **Review-made files.** After the fixer (and each delta round), the review loop lists the files new
   since the plan snapshot within the fix (`discipline review touched`), and `discipline review record`
   writes them to the run's history line as `made`. `build commit --reviewed` keeps a new file that a
   review run finished after the task was built lists as `made`, and that the run's ledger rows cover
   (its unit was marked) *(convention)*.
2. **Repair files.** `build repair` lets the repair builder add new files anywhere outside `human` units;
   `build repair --end` lists them, adds them to the tasks' `owns` with an assumption each, and the
   review of the repair covers their units.
3. **fixGate.** Bootstrap's question and the template text say "every static check of the gate (lint,
   types, duplication, audits)"; `/discipline:upgrade` points a project at it when its `fixGate` names
   fewer checks than its gate (prose: a hint, never a rewrite). Retro signal `commitGate`: commit gate
   runs that failed after the same tasks' verification passed, with the first failing line, and the share
   of tasks it costs.
4. **Owns widening.** The builder's report gains `needs: [path]` (a file, never a directory); the loop
   runs `discipline tasks widen <task> <file> --reason R` (new: refuses paths in `human` units, another
   task's `owns`, or under the records), lists the assumption, and verifies again.

## 4. Options considered

- **Run the full gate in the fixer.** Turned down: the gate-speed decisions keep the full gate to once per
  commit (docs/decisions/2026-12-14-one-commit-per-batch-every-commit-passes-the-full-gate.md).
- **Keep every new file at commit.** Turned down in 0.7.0: it committed people's notes and other tools'
  files (CHANGELOG 0.7.0, the fix to `build commit`).
- **Let builders own their test directory by default.** Simple, but it widens every task and hides the
  paths a task really touches; the widening above stays per file and on record.

## 5. Tests and verification

Real git repositories for each: a fixer-made helper is committed with the task, a stranger's new file
still isn't; a repair's new file outside the paths is reviewed and committed; the retro's `commitGate`
counts a commit failure after a clean verification; `tasks widen` refuses `human` units and other tasks'
paths. Workflow tests (`tests/run_workflow.js`) for the loop's widening and the repair's new files.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | Review-made files: the review loop records them, `build commit` keeps them | 0.75 d |
| 2 | Repair files outside the joint paths, added to `owns` with assumptions | 0.5 d |
| 3 | `fixGate` wording in bootstrap, templates and upgrade; retro signal `commitGate` | 0.75 d |
| 4 | `discipline tasks widen` and the builder's `needs` in the build loop | 0.75 d |
| 5 | Spec, README, CHANGELOG (0.8.0), skills | 0.25 d |

## Q. Questions for the user

1. **Keep the new files a review run made at commit?** Options: (a) yes, when the run's delta reviewer
   saw them and their unit was marked *(recommended)*; (b) only test files; (c) no, a person adds them.
2. **May the batch repair add files outside the tasks' paths?** Options: (a) yes, outside `human` units,
   each recorded as an assumption *(recommended)*; (b) no, as now.
3. **May the build loop widen a task's paths by a file the builder needs?** Options: (a) yes, one file at
   a time, never into `human` units, another task's paths or the records, each an assumption
   *(recommended)*; (b) only for new files next to owned ones; (c) no, as now.
4. **Release:** (a) 0.8.0 *(recommended: it changes what the loops do)*; (b) 0.7.x.

## Q-a. Answers

- Q1: (a) keep the new files a review run made, when its delta reviewer saw them and their unit was marked.
- Q2: (a) the batch repair may add files outside the tasks' paths, outside `human` units, each recorded as an assumption.
- Q3: (a) the build loop may widen a task's paths one file at a time, never into `human` units, another task's paths or the records, each an assumption.
- Q4: the next minor release, 0.9.0 (0.8.0 and 0.8.1 have since shipped accept-to-build).
- Answered by maintainer, 2026-12-28.

