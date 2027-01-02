---
name: upgrade
description: Move a repository that was set up with an older discipline version to the current one - read the changelog, apply its migration notes, add new template files, update the gate's pinned version and the profile's version stamp, and verify. Use when the user asks to upgrade, or when `discipline check` warns that the project was set up with an older version.
disable-model-invocation: true
---
# Upgrade a repository to the current discipline version

1. **Versions.** `discipline --version` is the plugin's version. The project's is `discipline` in
   `.agents/profile.yaml` (`.agents/profile.json` in a project set up before 0.9.0; missing means it
   was set up before versions were stamped: treat it as the oldest). If they are equal, say so and stop.
2. **Read the changelog** between the two versions: `CHANGELOG.md` at the root of the plugin's
   repository (https://github.com/chaordic-io/discipline). Each release lists its migration notes:
   renamed or moved files, new profile fields, changed `units.yaml` or `project.yaml` formats
   (`units.json` and `project.json` before 0.9.0), new lenses.
3. **New files:** `discipline init --dry-run` lists templates the project doesn't have yet; run
   `discipline init` to add them (it never overwrites). For each existing file that a migration note
   says changed in the templates, compare it with the plugin's
   `skills/bootstrap/templates/` version and merge the change by hand, keeping the project's own text.
   **Overlays are the project's:** never edit, move or delete anything in `.agents/overlays/`; they add
   to the plugin's checklists, the builder's brief and the skills, and the new version's text is the
   base they add to. Where a migration note changes a lens, the builder's brief or a skill that has an
   overlay (`discipline overlays` lists them), tell the user, so they can check it still fits.
   **The runner's files** (the release that adds the CLI's DAG runner): `discipline init` above writes
   them; without it, run `discipline pipelines init`, which writes `.discipline/pipelines/build.yaml`
   and `review.yaml` from the project's settings and keeps a file that exists (`discipline pipelines
   diff --default` shows how a kept one differs), and add `.discipline/runs/` and
   `.discipline/worktrees/` to `.gitignore`. The pipeline files are committed; the two folders never
   are. The gate cache's move to git's common directory needs nothing: the old
   `.claude/review/gate.jsonl` is read while the new `discipline/gate.jsonl` in git's common directory
   (`git rev-parse --git-common-dir`) is missing, unless git tracks it (a committed cache is never read,
   so the first gate runs in full), and once the new one exists the old one may be deleted (it only saves
   time). A tracked old file is removed with `git rm .claude/review/gate.jsonl`, and the removal committed.
4. **Apply the migration notes** in order, one release at a time. Show the user any note that needs a
   decision (a new lens, a new profile question) as one batch, with a recommendation each.
   **Configs in YAML** (0.9.0, where its migration note asks for it): while `.agents/profile.json`,
   `.claude/review/project.json` or `.claude/review/units.json` is there (`discipline check` warns
   "is the old format"), run `discipline config migrate --dry-run` and show the user what it prints: the
   YAML it would write and the JSON files it would delete. Check `git status` for those JSON files too:
   git keeps only a file committed as it is, so tell the user which ones have uncommitted changes or were
   never committed (or commit them first). With their go-ahead, run `discipline config migrate`: it
   writes each YAML file, checks it loads to the JSON's value, then deletes the JSON file and names it,
   saying whether git still has it. A config it kept (exit 1) says why: both files present (delete the
   one the user doesn't want, then run it again), a JSON file that doesn't parse or fails the schema (fix it, then
   run it again). Do this before the steps below, which edit the configs.
   **Delivery** (0.9.0): a project whose `.claude/review/project.yaml` has no `delivery:` block keeps
   phase 2's behaviour (a run merges into its target) until this step asks; a block that is there is the
   project's: never change it unasked (show it next to what detection says when they differ). Run
   `discipline delivery detect` and show what it found, each with its file and line: "deploys on every
   push to <target>", "releases on tags", or "can't tell". Ask "Does every commit on <target> reach
   users?" only when it says "can't tell"; otherwise show the block it gives for the user to confirm or
   correct. This is bootstrap's question 1c (`skills/bootstrap/SKILL.md`), asked and recorded the same
   way. Write `delivery:` only with the user's answer: every commit ships: `unit: proposal`, `via:
   pr`; tags ship (or releases by hand): `unit: run`, `via: merge`; no answer: `unit: proposal`, `via: pr`, with a YAML comment
   above the block saying why (no answer, so the safe side: unfinished work never reaches the target).
   `via: pr` pushes the run's branch: it needs `commits.push: agent` and a git remote, so when either is
   missing say so and let the user choose between agents pushing (`commits.push: agent`) and `unit:
   proposal`, `via: merge`. Set `commits.granularity` to match the unit (`proposal` with `unit: proposal`,
   `task` with `unit: run`); `discipline check` warns when they disagree. Record the answer, dated, in
   `.agents/WORKING.md` "Git", and a change of granularity or of who pushes as a dated entry there.
5. **Profile and lenses:** answer any new profile fields, then `discipline lenses apply`; add newly
   enabled lenses to the units where they apply and fill their sections of
   `.agents/review-context.md`. **Reserved lens names:** a custom lens may not be named `builder` or
   after a plugin skill, and a release that adds a skill reserves its name (0.7.0 the existing skills,
   0.8.0 `tasks`). Check `customLenses` in `.agents/profile.yaml` for one (`discipline check` fails on
   it and lists the reserved names); propose a new name to the user, then rename it with the steps the
   release's migration note gives (the profile key and `overrides`, the checklist file, the
   review-context section, the units). An overlay named after the old lens is the project's: ask the
   user to move it to the new name.
6. **Accepted proposals** (0.8.0): for each proposal `discipline proposals list` shows as `accepted`
   with no tasks, ask the user whether it is already built (set `status: built`, never `accepted-by`)
   or still to build, and who accepted it (add `accepted-by` and `accepted`, as the migration note
   says, to be committed on its own, apart from the rest of the upgrade). Never record an acceptance
   on your own judgement.
7. **Pin the new version** in the gate (the `uvx --from "git+…@v<version>…"` line) and set
   `discipline` in `.agents/profile.yaml` to the new version.
8. **Verify:** `discipline check`, then the full gate. Fix what fails.
9. **Record** a decision in `docs/decisions/` ("Upgraded discipline from <old> to <new>") with what changed
   for this project and the decisions taken; update this branch's work file and, if the roadmap
   changed, `.agents/STATUS.md`. Tell the user which files
   changed, for them to commit.

Project overlay: if `.agents/overlays/upgrade.md` exists, read it and apply it on top of this guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking questions), the fixed rules win.
