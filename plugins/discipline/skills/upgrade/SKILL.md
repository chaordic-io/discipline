---
name: upgrade
description: Move a repository that was set up with an older discipline version to the current one - read the changelog, apply its migration notes, add new template files, update the gate's pinned version and the profile's version stamp, and verify. Use when the user asks to upgrade, or when `discipline check` warns that the project was set up with an older version.
disable-model-invocation: true
---
# Upgrade a repository to the current discipline version

1. **Versions.** `discipline --version` is the plugin's version. The project's is `discipline` in
   `.agents/profile.json` (missing means it was set up before versions were stamped: treat it as the
   oldest). If they are equal, say so and stop.
2. **Read the changelog** between the two versions: `CHANGELOG.md` at the root of the plugin's
   repository (https://github.com/chaordic-io/discipline). Each release lists its migration notes:
   renamed or moved files, new profile fields, changed `units.json` or `project.json` formats, new
   lenses.
3. **New files:** `discipline init --dry-run` lists templates the project doesn't have yet; run
   `discipline init` to add them (it never overwrites). For each existing file that a migration note
   says changed in the templates, compare it with the plugin's
   `skills/bootstrap/templates/` version and merge the change by hand, keeping the project's own text.
   **Overlays are the project's:** never edit, move or delete anything in `.agents/overlays/`; they add
   to the plugin's checklists, the builder's brief and the skills, and the new version's text is the
   base they add to. Where a migration note changes a lens, the builder's brief or a skill that has an
   overlay (`discipline overlays` lists them), tell the user, so they can check it still fits.
4. **Apply the migration notes** in order, one release at a time. Show the user any note that needs a
   decision (a new lens, a new profile question) as one batch, with a recommendation each.
5. **Profile and lenses:** answer any new profile fields, then `discipline lenses apply`; add newly
   enabled lenses to the units where they apply and fill their sections of
   `.agents/review-context.md`. **Reserved lens names:** a custom lens may not be named `builder` or
   after a plugin skill, and a release that adds a skill reserves its name (0.7.0 the existing skills,
   0.8.0 `tasks`). Check `customLenses` in `.agents/profile.json` for one (`discipline check` fails on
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
   `discipline` in `.agents/profile.json` to the new version.
8. **Verify:** `discipline check`, then the full gate. Fix what fails.
9. **Record** a decision in `docs/decisions/` ("Upgraded discipline from <old> to <new>") with what changed
   for this project and the decisions taken; update this branch's work file and, if the roadmap
   changed, `.agents/STATUS.md`. Tell the user which files
   changed, for them to commit.

Project overlay: if `.agents/overlays/upgrade.md` exists, read it and apply it on top of this guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking questions), the fixed rules win.
