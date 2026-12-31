---
title: Tasks cover their own new files, and the loop widens a task's paths it can't finish inside
status: building             # proposal | accepted | building | built | dropped
date: 2026-12-30
accepted-by: [maintainer]    # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2026-12-30         # the date it was accepted
area: [build]
decisions: [docs/decisions/2026-12-31-a-new-file-goes-to-the-unit-with-most-files-in-its-nearest-f.md] # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The build loop stopped twice on 2026-12-30 for the same reason:
- configs-in-yaml/01 added `yamlconf.py`, its tests and its test cases;
- configs-in-yaml/02 added `config.py` and its tests.

None of those files was in a review unit, so `discipline check`, and with it the gate, failed. Each
builder and its repair named the fix, adding the paths to a unit in `.claude/review/units.json`. But the
guard refused the edit, because units.json isn't in the task's paths, so the loop waited for a person
both times. The maintainer asked for this proposal the same day: "write the proposal for tasks adding
their own files to units". Answering its §Q 2, they widened it to the two other gaps the
same build hit:
- configs-in-yaml/03 had to rewrite three tests in a file task /04 owned, with no order between the two
  tasks;
- configs-in-yaml/05 changed what `init` writes, which broke tests in modules it didn't own.

Each time, a person widened the task's paths, or added a task.

## Summary

- **One rule for which unit covers a new file:**
  - the unit that covers most of the existing files in the file's folder;
  - failing that, the unit covering the nearest parent folder;
  - when the folders tie or no unit is found, the CLI asks for the unit.
- **One command, `discipline review cover [FILE...] [--unit ID] [--dry-run]`.** With no files it covers
  every file `discipline check` reports uncovered. It adds the exact path to the chosen unit's `include`,
  or `<folder>/**` when the folder is new and holds only new files. It edits units.yaml or units.json in
  place, so a person's comments and layout are kept.
- **`discipline tasks built` runs it first,** for the files the task added that no unit covers, before
  the gate. It prints what it added. The change already passes the existing rule for pure additions
  (SPEC §6.1, "New files and units.json"), so nothing about what is accepted changes.
- **Where the rule can't choose,** verification fails, names the files and the candidate units, and
  says to run `discipline review cover <file> --unit <id>`. The builder's guard allows builders and
  repairers that one command, so the repair can finish without a person.
- **Paths a repair names are widened by the loop.** When a builder or repairer reports that the task
  can't be finished inside its paths, and names the files (`needsPaths`), the loop widens the task's
  `owns` by them and builds again, under rules (§3.6):
  - never into the gate's own definition or the review state;
  - never into the paths of a task that is building, or built and waiting for review;
  - a ready task that also owns them is ordered after this one.
  Each widening is listed as an assumption for a person to confirm.
- **Two tasks owning one path must be ordered.** `discipline check` and the slicer's confinement refuse two unfinished tasks of one proposal that own the same path with no
  dependency between them (§3.7).
- About 8 h over 5 steps, in 0.9.0.

## Assumptions

None beyond §Q: the questions there are the open points.

## Purpose fit

SPEC §0: teams let agents work unattended for long stretches. A stop that only a person can clear, for an
edit the spec already accepts, is the kind of stop the loop should not make. It touches no non-goal.

## 1. Current state

- **Acceptance exists:** SPEC §6.1, "New files and units.json" (docs/proposals/gate-speed.md §3.7, task
  gate-speed/09). `tasks.units_change_refusal` (`plugins/discipline/src/discipline/tasks.py:1092`)
  accepts a units change outside the task's paths when it only adds paths covering files the task added.
- **Nothing makes the edit:** the builder's guard
  (`plugins/discipline/hooks/readonly_guard.py:235`, `builder_reason`) denies edits outside the task's
  `owns`, units.json included. The builder prompt doesn't say how a new file gets into a unit.
- **The failure:** `check.py:89` reports "files under the roots that no unit covers". That makes the
  affected gate fail, the repair can't fix it, and the loop stops (runs wf_e821512e-7cf and
  wf_fe326a16-3d0, 2026-12-30).
- **Editing in place:** configs-in-yaml/03 (built 2026-12-30, being reviewed) adds edits by path to
  units.yaml and units.json that keep a person's bytes (docs/proposals/configs-in-yaml.md §3.4).

## 2. Requirements and sources

- **Users' repositories are someone else's (CLAUDE.md):** the command adds paths and never removes or
  reorders anything. A person's comments and layout are kept (configs-in-yaml §3.4, Q3).
- **Checks read from before a change (SPEC §6.3):** only adding paths, as today. A change to a unit's
  lenses or context still needs the task to own the file.
- **Prompts are code (E10):** the builder and repairer prompts name the command only once it exists, and
  a claims test pins it.

## 3. Design

### 3.1 Choosing the unit

For each uncovered file `f`, where "existing files" means files in the working tree that a unit covers:
1. Count the existing files in `f`'s folder by the unit that covers them. If one unit has the most,
   choose it.
2. When the folder has no covered files, repeat for its parent folder, up to the root.
3. A tie at the first level that has covered files, or no covered files up to a `roots` entry, means
   no unit is chosen.

Examples from this repository:
- `plugins/discipline/src/discipline/yamlconf.py`: its folder's 27 covered modules are spread over five
  units by explicit paths, and `records` has the most (11). The rule picks `records`, which is where I
  put it by hand, beside `frontmatter.py`. `config.py` gets the same pick.
- `plugins/discipline/tests/yaml_cases/case.yaml`: a new folder, so its parent `tests/` decides:
  `records` again (10 of 24 test modules), and the folder is added as `yaml_cases/**`.

### 3.2 What is added

- A new file in a folder that already exists: the file's exact path *(convention)*. A glob could match a
  file the task didn't add, which the acceptance rule refuses.
- A new folder whose files are all new: `<folder>/**`, once, when the same unit covers all of them
  *(convention)*.
- Paths are appended at the end of the unit's `include`, by an edit in place (configs-in-yaml §3.4). The
  same code handles units.json while that format is still read.

### 3.3 The command

```
discipline review cover [FILE...] [--unit ID] [--dry-run] [--json]
```

- **No files:** every uncovered file.
- **`--unit`:** chooses for the files that the rule left open, or overrides the rule.
- **Output:** one line per file, with the path added and the unit, and with what decided it, for
  example "3 of 4 files in plugins/discipline/src/discipline/ are in records". It exits 1 when a file is
  left without a unit, naming the candidates.
- **Refusals:** a file that is already covered, a file outside `roots`, and a file the global exclude
  leaves out.

### 3.4 In `tasks built`

- **Order:** before the checks and the gate, `built` runs the cover step for the files the task added
  (absent from its base) that no unit covers. That holds with and without `--strict`.
- **What it reports:** what it added, which goes into the build loop's verify output and the task's
  Built section.
- **No new acceptance rule:** the units change then goes through `units_change_refusal` as it does
  today.
- **When the rule can't choose:** `built` fails with the command to run, and the repairer runs it.

### 3.5 The guard and the prompts

- `builder_reason` allows `discipline review cover` (and only that) for the builder and the repairer
  *(convention)*. Any other edit of the units by a task that doesn't own them is still denied.
- The builder and repairer prompts say: new files are covered when the task is verified; when
  verification asks for a unit, run the command it names.

### 3.6 Widening a task's paths

- **What the agent reports:** the builder's and repairer's results get `needsPaths`, a list of
  `{path, why}` for the files the task must change and doesn't own. Examples: tests that pin the old
  behaviour, or a link to a renamed file. The prompts ask for it only after the agent has tried inside
  the task's paths.
- **The command:** `discipline build widen <id> <path>... --why TEXT` checks the paths and writes them.
  The loop runs it, then builds the task once more, with the brief saying what was widened and why.
  That happens once per task *(convention)*. A second request stops the loop, as today.
- **Refused paths:**
  - the gate's own definition: the files whose earlier version judges a change, SPEC §6.3;
  - `.claude/review/` state (§3.4 covers units);
  - a path owned by a task that is building, or built and not yet reviewed;
  - a path outside the repository's roots.
  The refusal stops the loop with the reason, as a failed verification does now.
- **Ordering:** a ready or draft task of the same proposal that owns a widened path gets this task added
  to its `depends-on`, unless that would make a cycle, in which case it is refused.
- **The record:** each widening is an assumption in `docs/assumptions/<proposal>.md`, with the task, the
  paths, the reason and the options. The options are: confirmed; "should have been a task of its own";
  other. This is the follow-up STATUS already lists ("the loop could offer to widen `owns` (recorded as
  an assumption)").

### 3.7 Ordering tasks that share a path

- `tasks.overlaps(tasks)`: the pairs of unfinished tasks of one proposal whose `owns` overlap (a path
  equal to, or under, the other's), where neither depends on the other, directly or through others.
- `discipline check` reports each pair as a problem.
- The slicer's confinement step refuses its tasks until they are ordered, and the slicer prompt says
  so. Tasks of different proposals are left to the plan, which already keeps overlapping tasks apart.

## 4. Options considered

- **Let the guard allow any edit of units.json that only adds paths.** That needs the hook to work out
  what the file would hold after the edit, on every edit, and hooks must stay fast and simple (CLAUDE.md,
  "Quiet, safe hooks"). Every builder would also need to know the unit layout. Turned down.
- **The slicer adds the new files' units to each task.** The slicer doesn't know every file a builder
  will make (yaml_cases/ wasn't foreseen). It could own units.json in each task that adds files, but then
  those tasks conflict with each other. Turned down.
- **Always a person.** That is today's behaviour, and it stops the loop for a change the spec already
  accepts.
- **Widen without asking afterwards.** It's quicker, but a task that grows into other tasks' files is a
  scope change people should see. The assumption costs a tick. Turned down.
- **Test impact at slicing** (the tests that import each owned module). It needs an import graph per
  language, which is project-specific (this repository's `.github/affected.py`), and it still misses
  docs and links. Widening on request catches every kind. Turned down for now.
- **One catch-all unit for new files** (`unassigned`). Nothing stops, but files are reviewed under the
  wrong lenses until someone moves them, and moving them is a change a task can't make. Turned down.

## 5. Tests and verification

- **The rule**, over a table of layouts in a real temporary repository: a clear majority, a tie, an
  empty folder going up to its parent, a new folder, outside the roots, and excluded files.
- **The command:**
  - it adds exactly the expected paths, keeping every other byte of units.yaml and of units.json;
  - `--unit` overrides the rule;
  - `--dry-run` writes nothing;
  - the exit codes and refusals;
  - running it a second time changes nothing.
- **`tasks built`:** a task that adds a module beside others in a unit is covered and verified with
  `--strict`, and its added path passes `units_change_refusal`. A task whose new file has no clear unit
  fails, naming the command, then passes after the command runs.
- **Guard:** a builder may run `discipline review cover` and may not edit units.yaml.
- **Claims (E10):** the builder and repairer prompts name a command that exists.
- **Widening:**
  - it is refused for gate files, review state and a path a building task owns;
  - a ready task owning the path is ordered after this one, and a cycle is refused;
  - it happens once per task;
  - the assumption is written.
- **The loop** (tests/run_workflow.js): a repair reporting `needsPaths` leads to a widening and a second
  build, and a second request stops the loop.
- **Overlaps:** two unordered tasks owning the same path, or one owning a parent folder of the other's
  path, are reported. Order through a third task counts as order.
- **Regression:** the configs-in-yaml/01 shape (a new module, its test and a new case folder) is
  verified by a real-git test with no person involved.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | The rule and `discipline review cover` (in review.py, editing in place through config), with the table tests and the round trip over YAML and JSON units | 2 h |
| 2 | `tasks built` runs it for the task's new files; the guard allows the command to builders and repairers; the builder and repairer prompts | 1 h |
| 3 | Overlapping paths: `tasks.overlaps`, reported by `discipline check`, refused at slicing | 1 h |
| 4 | Widening: `needsPaths` in the builder and repairer results, `discipline build widen`, the loop's second build, the assumption | 3 h |
| 5 | Docs: SPEC §6.1 (who covers new files, widening, overlaps), README command table, CHANGELOG, a decision | 1 h |

## Q. Questions for the user

1. **Which unit gets a new file?**
   - (a) The rule of §3.1, the unit with most files in the nearest folder that has any, and asking only
     on a tie *(recommended: right for most new files, and a wrong pick is one path to move later)*.
   - (b) Always ask, with the rule's pick as the suggestion. The loop stops whenever a task adds a file to
     a folder with more than one unit.
   - (c) As (a), but the project can name a unit per folder in units.yaml (`defaults: {folder: unit}`).
2. **Should the other two slicing gaps from the same build go in this proposal?** These are: two tasks
   owning one file with no order between them (configs-in-yaml/03 and /04), and a task breaking tests it
   doesn't own (configs-in-yaml/05).
   - (a) No: a separate proposal, since those are checks made when the tasks are sliced *(recommended:
     they need a different design, overlap detection and test impact)*.
   - (b) Yes, widening this proposal.

## Q-a. Answers

- Q1: (a) the nearest-folder rule, asking only on a tie or when no unit is found.
- Q2: (b) widen this proposal to the other two gaps (§3.6, §3.7).
- Answered by maintainer, 2026-12-30.
- Accepted by maintainer, 2026-12-30.

## Built
