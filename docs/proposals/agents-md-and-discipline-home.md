---
title: AGENTS.md and .discipline/ - the method's home out of Claude Code's places, with the migration (harness-independence phase 6)
status: building             # proposal | accepted | building | built | dropped
date: 2027-01-01
accepted-by: [Wille Faler]   # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2027-01-01         # the date it was accepted
area: [method, build]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

Wille Faler, 2027-01-01: "write the phase 5-8 proposals while the pilot runs". This is phase 6 of
docs/proposals/harness-independence.md §7: "`AGENTS.md` and `.discipline/`, with the migration". The
direction is settled there: §3.11 ("`AGENTS.md` becomes the instruction file `init` writes, with a
`CLAUDE.md` that imports it; `.claude/review/` and `.claude/build/` move to `.discipline/`.
`/discipline:upgrade` moves the files with a migration note; for one release the CLI reads the old paths
when the new ones are missing and `discipline check` warns"), and its §Q-a 7, the maintainer's answer:
"Names: move from `CLAUDE.md` and `.claude/`". 0.9.0 is released once phase 8 is done (decision
2027-01-01-phase-4-is-copilot-and-pi-codex-and-antigravity-move-to-phas), so this phase ships in 0.9.0.

## Summary

- **`AGENTS.md` is the project's instruction file.** It holds what `CLAUDE.md` holds today (the
  method's rules for agents); `CLAUDE.md` becomes a one-line `@AGENTS.md` import plus anything only
  Claude Code needs. Copilot, Codex and Pi read `AGENTS.md` themselves, so phase 4's stopgap (Copilot
  gets `CLAUDE.md` in its prompt) only serves projects not yet migrated (§Q 1, §Q 2).
- **`.discipline/` holds the method's configs and state:** `project.yaml` and `units.yaml` at its top,
  the review records (ledger, history, trees, runs log) in `.discipline/review/`, the loops' scratch
  files in `.discipline/build/` (git-ignored), beside the `pipelines/`, `runs/` and `worktrees/` that
  are there already. `.claude/` keeps only Claude Code's own files (§Q 3).
- **`.agents/` stays where it is:** the handover files people read (STATUS, work files, USER, WORKING,
  ENGINEERING), the profile and the overlays. Its name is already harness-neutral (§Q 4).
- **One table of locations** (`paths.py`): every reader and writer asks it, not a literal; it reads the
  new place, else the old one, and writes where the file is; a new repository gets the new places.
  Both places at once is a `discipline check` problem.
- **`discipline migrate [--dry-run]`** moves a repository with `git mv` (history follows), runs `config
  migrate` first, rewrites `.gitignore`, `.gitattributes` and the units' globs that name old paths, and
  refuses while a run is live. It never overwrites or deletes what a person wrote; `/discipline:upgrade`
  runs it, and `CHANGELOG.md` carries the migration note.
- **Old places are read through 0.9.x** with a `discipline check` warning; the next minor release stops
  (§Q 5). This repository migrates itself in the last step (§Q 6).
- **Effort:** about 22 h in six steps.

## Assumptions

- That the layout of `.discipline/` is for people too: the two configs people edit sit at its top, the
  records a level down (§Q 3).
- That nothing under `.agents/` moves in this phase, so the profile keeps marking a discipline
  repository for the session hooks (`plugins/discipline/hooks/session_hooks.py:9`) (§Q 4).
- That Antigravity's own use of `.agents/` (rules, skills, agents, hooks:
  docs/proposals/harness-independence.md §2) is checked in phase 9, when its adapter is built; today's
  `.agents/` holds none of those folder names *(verify in phase 9)*.
- That the not-yet-accepted docs/proposals/project-owned-lenses.md, which puts the project's lenses in
  `.agents/lenses`, is unaffected: it stays under `.agents/` with the profile.

## Purpose fit

SPEC §0: discipline is for teams who let agents work unattended, whatever the harness (decision
2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness). A method whose instructions
live in `CLAUDE.md` and whose state lives in `.claude/` tells every other harness, and every person
reading the repository, that it belongs to Claude Code. Copilot, Codex and Pi read `AGENTS.md`
(https://agents.md **(verify)**); moving the instructions there is what lets phase 4's and phase 9's
runners get the project's rules without an adapter stuffing them into prompts. Nothing here touches a
non-goal.

## 1. Current state

- **Instructions:** `init` copies `CLAUDE.template.md` to `CLAUDE.md`
  (`plugins/discipline/src/discipline/init.py:41`); the template is 167 lines. `init` already recognises
  an existing `AGENTS.md` as an instruction file among others (`init.py:101`, `_INSTRUCTIONS`) but never
  writes one. The handover budget counts `CLAUDE.md` (200 lines, `handover.py:26`). Prompts name
  `CLAUDE.md` (`prompt.py:126`, `:279`, `:289`). Phase 4 gives Copilot `CLAUDE.md` in its prompt when a
  project has no `AGENTS.md` (docs/proposals/copilot-and-pi-runners.md §3.2).
- **Configs:** `config.CONFIGS` (`config.py:41-45`) names `.agents/profile`, `.claude/review/project` and
  `.claude/review/units`, each `.yaml` else `.json` (`config.path`, `config.py:90`); `discipline config
  migrate` (`config.py:889`) is the precedent for a migration: checked in memory before writing, the old
  file deleted only after, `--dry-run`, one line per file (decision
  2026-12-30-config-migrate-checks-the-yaml-in-memory-before-writing-and-).
- **Review records:** `review.STATE = ROOT / ".claude" / "review"` (`review.py:131`) with the ledger,
  history, trees and runs log (`review.py:162-167`), committed and merged with `merge=union`
  (`init.py:78-81`); per-run files git-ignored (`init.py:57-60`).
- **Build scratch:** `.claude/build/` (git-ignored, `init.py:61`): prompts' input files (`run.py:63`),
  the builder's `task.json` the guard reads (`hooks/readonly_guard.py:12`), assumptions
  (`run_build.py:495`); `build.LOOP_STATE` (`build.py:823`), `gate.CODE_RECORDS` (`gate.py:65`).
- **Already in `.discipline/`:** `pipelines/` (committed, `pipelines.py:32`), `runs/` and `worktrees/`
  (git-ignored, `runs.py:37`, `worktrees.py:51`).
- **Literal paths everywhere:** `.claude/review` appears 76 times in the CLI's code, 49 in skills,
  agents, workflows and hooks, 193 in tests and 46 in the READMEs and SPEC; `.claude/build` 19/9/79/11;
  `.agents/` 75/101/142/48; `CLAUDE.md` 8/41/16/10. Several modules keep their own lists of record
  folders (`proposals.py:562`, `signals.py:124`, `tasks.py:99`, `:1188-1198`, `work.py:156`).
- **Hooks** import nothing of the CLI, to stay fast, and keep their own copy of the config bases
  (`readonly_guard.py:227`, a test keeps it equal to `config.CONFIGS`).
- **This repository** excludes `.claude/review/**` from its units (`.claude/review/units.yaml`
  `globalExclude`), as the template does.
- **Upgrade:** `/discipline:upgrade` (`plugins/discipline/skills/upgrade/SKILL.md`) reads the
  CHANGELOG's **Migration** notes and applies them; the 0.9.0 section is "Unreleased" in `CHANGELOG.md`.

## 2. Requirements and sources

- **`AGENTS.md`:** a plain Markdown file at the repository root that agent tools read for project
  instructions; Codex, Copilot's coding agent and CLI, Pi and others read it; nested files apply to
  their subtree (https://agents.md **(verify)**; Copilot CLI:
  https://docs.github.com/en/copilot/concepts/agents/about-copilot-cli; Pi:
  https://github.com/earendil-works/pi packages/coding-agent/docs/configuration.md, which also reads
  `CLAUDE.md`).
- **`CLAUDE.md` imports:** Claude Code expands `@path` in `CLAUDE.md` to that file's text, so a
  `CLAUDE.md` of `@AGENTS.md` gives Claude Code the same instructions
  (https://code.claude.com/docs/en/memory **(verify)**, including whether an import counts against the
  same context and how deep imports nest).
- **git:** `git mv` keeps a file's history for `git log --follow`; `.gitattributes` `merge=union` must
  name the new paths for the records to keep merging by union (https://git-scm.com/docs/gitattributes).
- **The project's rules:** users' repositories are someone else's (CLAUDE.md "Non-negotiable rules"):
  a migration note in `CHANGELOG.md`, nothing a person wrote overwritten or deleted, backward compatible
  reading meanwhile.

## 3. Design

### 3.1 One table of locations (`paths.py`)

- A table of named locations, each with its new path and its old one *(convention)*:

  | Name | New | Old |
  |---|---|---|
  | `instructions` | `AGENTS.md` | `CLAUDE.md` |
  | `project` (config) | `.discipline/project` | `.claude/review/project` |
  | `units` (config) | `.discipline/units` | `.claude/review/units` |
  | `review` (records) | `.discipline/review/` | `.claude/review/` |
  | `build` (scratch) | `.discipline/build/` | `.claude/build/` |
  | `profile` (config) | `.agents/profile` | unchanged |

- `paths.get(name, root)`: the new path if it exists, else the old one if it exists, else the new one
  (what a new file gets). `config.CONFIGS` and `review.STATE`, `run.PROMPTS`, `build.LOOP_STATE`,
  `gate.CODE_RECORDS` and the modules' record-folder lists are built from it, so one table is the one
  source of truth (E2). The `.yaml`/`.json` rule of `config.path` applies inside the chosen folder.
- A location present in both places is a `discipline check` problem naming both ("move the rest with
  `discipline migrate`"), as two files for one config are today.
- The hooks keep their own copy (they import nothing of the CLI); a test keeps it equal to `paths`, as
  `readonly_guard.CONFIG_BASES` is kept equal to `config.CONFIGS` today.

### 3.2 The instruction file

- `init` in a new repository writes `AGENTS.md` from the template (today's `CLAUDE.template.md`,
  renamed `AGENTS.template.md`, its Claude Code-only lines moved out) and a `CLAUDE.md` of `@AGENTS.md`
  followed by a short "Claude Code" section: the plugin, its hooks and workflows (§Q 1).
- The texts that say "CLAUDE.md" (prompts, skills, agents, README, SPEC) say "the instruction file
  (`AGENTS.md`)"; a claims test pins that no text names `CLAUDE.md` as where the rules live.
- The handover budget counts `AGENTS.md` (200 lines) and `CLAUDE.md` (20 lines once migrated)
  *(convention)*.
- Phase 4's Copilot stopgap stays for projects not migrated; `discipline check` says nothing about it.

### 3.3 `.discipline/`

- `.discipline/project.yaml`, `.discipline/units.yaml`: the configs people edit, at the top.
- `.discipline/review/`: `ledger.jsonl`, `history.jsonl`, `trees.jsonl`, `runs.jsonl` (committed,
  `merge=union`), `run.json`, `snapshot.index`, `outcomes.tmp.json` (git-ignored).
- `.discipline/build/` (git-ignored), `.discipline/pipelines/` (committed), `.discipline/runs/`,
  `.discipline/worktrees/` (git-ignored) as now.
- `.claude/` keeps only what Claude Code reads: `settings.json`, its own agents or commands if the
  project has any. discipline writes nothing there after migrating.
- `init` writes the `.gitignore` and `.gitattributes` lines for the new places, appended, never
  rewriting a line a person wrote (as today, `init.py:57-82`).

### 3.4 `discipline migrate [--dry-run]`

- One command for a repository set up with an older layout *(convention: `config migrate` stays, and
  `migrate` runs it first)*. In order, each step one line, nothing written with `--dry-run`:
  1. **Refuses while a run is live** (a claim held, `run status`), and with uncommitted changes in the
     files it would move, so a person's work in progress is never moved under them.
  2. `config migrate` (JSON to YAML), as today.
  3. `git mv` of each location whose new place is free: the configs, `.claude/review/` records,
     `.claude/build/` (not tracked: a plain move, or left for the next run to recreate *(convention)*).
  4. **`AGENTS.md`** (§Q 2): when there is none, `CLAUDE.md` is moved to `AGENTS.md` with `git mv` and a
     new `CLAUDE.md` of `@AGENTS.md` is written. When an `AGENTS.md` exists, neither file is touched:
     the command prints what to merge by hand and exits 1.
  5. `.gitignore` and `.gitattributes`: the discipline lines for old paths get their new paths (only the
     lines `init` wrote, recognised by their text; anything else is listed, not changed).
  6. The units' globs naming old paths (`globalExclude: .claude/review/**`, a unit's `include` or
     `context`), rewritten in place with `yamlconf`'s checked edits (decision
     2026-12-30-config-edits-in-place-are-checked-by-reading-the-result-back-); a JSON units file is
     migrated to YAML by step 2 first.
  7. Reads the result back (every location resolves to its new place, `discipline check` has no
     problem) and prints the commit to make; it commits nothing itself.
- Exit 0 when the repository is on the new layout, 1 when something was left for a person, 2 for a
  refusal.
- The review trees pinned under `refs/review/trees/` and the ledger's hashes don't depend on paths and
  stay valid; a unit whose files moved (this repository's units don't cover `.claude/review/`) is
  stale once, as after any move.

### 3.5 Old places, and for how long

- Through 0.9.x every reader falls back to the old place (§3.1) and `discipline check` warns once per
  repository: "this repository uses the pre-0.9 layout: run `discipline migrate`" (§Q 5).
- The next minor release (0.10.0) stops reading old places, with a **Migration** note; `discipline check`
  then fails on an old place still present, naming `discipline migrate`, which 0.10 keeps.
- The hooks read both places through 0.9.x, so a session in an unmigrated repository works as today.
- `/discipline:upgrade`: a step that runs `discipline migrate --dry-run`, shows it, runs it, runs the
  gate and leaves the commit to the person or to the agent as `commits.by` says.

### 3.6 This repository

In the last step this repository migrates itself (§Q 6): `AGENTS.md` with today's `CLAUDE.md` text,
`CLAUDE.md` as the import plus "load the plugin from this checkout", `.discipline/project.yaml`,
`units.yaml`, `.discipline/review/`; the task runs alone (the gate's own files move, SPEC §6.3).

## 4. Options considered

- **Move everything into `.discipline/`, `.agents/` included:** one home, but every handover path people
  and agents know changes, and `.agents/` is already harness-neutral; §Q 4's second option.
- **Keep `CLAUDE.md` as the full file and add an `AGENTS.md` that repeats it:** two copies drift (E2);
  `AGENTS.md` has no import syntax of its own **(verify)**, so the import has to go from `CLAUDE.md` to
  `AGENTS.md`.
- **A symlink `CLAUDE.md -> AGENTS.md`:** breaks on Windows checkouts without symlinks and hides the
  Claude Code-only section; the import is Claude Code's documented way.
- **Moving files automatically on first use (the CLI migrating as a side effect):** turned down for
  configs before (configs-in-yaml#a12: "never migrate as a side effect"); the same reason holds.
- **Reading old places forever:** every module keeps two paths for good and the fallback is never
  tested away; one release is what §3.11 accepted.
- **`.discipline/review/project.yaml`** (mirroring `.claude/review/` exactly): the simplest mapping, but
  the configs people edit end up beside machine records; §Q 3's second option.

## 5. Tests and verification

- `paths`: the fallback for every location (new only, old only, neither, both) in real git repositories
  in temporary folders (`tests/test_team.py` `Repo`), never mocked (E5).
- Every command run against both layouts: the existing suites parameterised by layout where they write
  records (review, build, gate, tasks, run, work, handover, check), so the old layout keeps working.
- `discipline migrate`: golden repositories (a 0.8.1 layout from `init` at v0.8.1's templates, a JSON
  one, one with an `AGENTS.md` already, one with a live run, one with uncommitted changes), each run
  with `--dry-run` (nothing changes) and for real (history follows: `git log --follow` finds the old
  commits; the records still merge by union after a two-branch merge); run twice, the second does
  nothing.
- Hooks: the guard and the session hooks in both layouts; their copies equal to `paths`.
- Claims: no skill, prompt, README or SPEC text names `.claude/review/` or `CLAUDE.md` as the current
  place, except in the migration note and §3.5's fallback text.
- This repository migrated: `make check` passes, `discipline review status` unchanged, a build run and a
  review run afterwards.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `paths.py`: the table, the fallback, the both-places problem; `config.CONFIGS`, `review.STATE` and the record-folder lists built from it; SPEC §5 | 4 h |
| 2 | Every reader and writer through `paths` (review, build, gate, tasks, signals, run, runs, work, handover, prompt, proposals, check), the suites run in both layouts | 5 h |
| 3 | `init` on the new layout: `AGENTS.md` and the importing `CLAUDE.md` from the templates, `.discipline/` configs, `.gitignore` and `.gitattributes` lines; the handover budget | 3 h |
| 4 | `discipline migrate [--dry-run]` (§3.4) with its golden repositories | 4 h |
| 5 | The hooks in both layouts; skills, agents, workflows, prompts, READMEs and SPEC on the new names; the claims test | 4 h |
| 6 | CHANGELOG migration note, `/discipline:upgrade` step; this repository migrated (alone) | 2 h |

## Q. Questions for the user

1. **The instruction file.** `AGENTS.md` is read by Copilot, Codex and Pi; Claude Code reads
   `CLAUDE.md` and can import another file into it. Options: (a) `AGENTS.md` holds the method's rules,
   `CLAUDE.md` is a one-line `@AGENTS.md` import plus a short Claude Code section *(recommended: one
   copy of the rules, every harness reads it, Claude Code's documented import)*; (b) both files kept in
   full, `discipline check` failing when they differ (two copies to edit); (c) `CLAUDE.md` stays the
   file, and the adapters give other harnesses its text (phase 4's stopgap made permanent).
2. **An existing repository's `CLAUDE.md`.** `discipline migrate` must not overwrite what a person
   wrote. Options: (a) when there is no `AGENTS.md`, move `CLAUDE.md` to `AGENTS.md` with `git mv`
   (its text and history kept) and write a new `CLAUDE.md` that imports it; when there is one, touch
   neither and print the merge to do by hand *(recommended: the text moves, nothing is lost, git shows
   it as a rename)*; (b) never touch `CLAUDE.md`: write `AGENTS.md` from the template and leave the
   merge to the person in every case (more hand work, two copies until they do it).
3. **The layout of `.discipline/`.** Options: (a) the configs people edit at its top
   (`.discipline/project.yaml`, `units.yaml`), the records in `.discipline/review/`, scratch in
   `.discipline/build/` *(recommended: what people open is one level deep, machine records a level
   down)*; (b) `.discipline/review/` mirrors `.claude/review/` exactly, configs and records together
   (the simplest mapping, the one §3.11 literally says).
4. **`.agents/`.** It holds the handover files (STATUS, work files, USER, WORKING, ENGINEERING), the
   profile, the review context and the overlays. Options: (a) it stays as it is *(recommended: the
   name is already harness-neutral, people and agents know these paths, and moving them buys nothing
   for other harnesses; Antigravity's own `.agents/` use is checked in phase 9)*; (b) it moves into
   `.discipline/` too (one home for everything, every handover path changes); (c) only `profile.yaml`
   moves to `.discipline/`, the handover stays.
5. **How long the old places are read.** Options: (a) through 0.9.x, with a `discipline check`
   warning; 0.10.0 stops, with a migration note and `discipline migrate` kept *(recommended: §3.11's
   "one release")*; (b) until 1.0; (c) indefinitely.
6. **This repository.** Options: (a) it migrates itself in the last step, so the method is developed
   on the layout users get *(recommended)*; (b) it stays on the old layout until 0.9.0 is out, as a
   standing test of the fallback (the suites test both layouts anyway).

## Q-a. Answers

Wille Faler, 2027-01-01, asked as multiple choice.

1. (a) `AGENTS.md` holds the method's rules; `CLAUDE.md` is a one-line `@AGENTS.md` import plus a short
   Claude Code section.
2. (a) With no `AGENTS.md`, `discipline migrate` moves `CLAUDE.md` to `AGENTS.md` with `git mv` and
   writes a `CLAUDE.md` that imports it; with one, it touches neither and prints the merge to do by hand.
3. (a) The configs people edit at the top of `.discipline/`, the records in `.discipline/review/`,
   scratch in `.discipline/build/`.
4. (a) `.agents/` stays as it is.
5. (a) The old places are read through 0.9.x with a warning; 0.10.0 stops, with a migration note.
6. (a) This repository migrates itself in the last step.
- Accepted by Wille Faler, 2027-01-01. Recommendations accepted.

## Built
