# Assumptions: Configs in YAML - the files people edit in YAML, read by a strict standard-library subset parser

Proposal: [docs/proposals/configs-in-yaml.md](../proposals/configs-in-yaml.md) · its tasks: `discipline tasks list --proposal configs-in-yaml`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. Is a scalar continued over several lines (a wrapped plain value, a quoted string with a line break in it) refused, or folded as YAML does?** — built (task configs-in-yaml/01 · plugins/discipline/src/discipline/yamlconf.py (_Parser.map, _Parser.quoted); docs/SPEC.md §5 'Refused')
  The brief lists only single-line scalars and text blocks, and says anything else is an error. Refusing means a value wrapped by accident is an error instead of a value the person didn't mean.
  - [x] Refused, with its line: multi-line text goes in a `|` or `>` block _(recommended, built)_
  - [ ] Accepted and folded by YAML 1.2's rules
  - [ ] Other:

- [ ] **A2. Are tabs refused in all leading whitespace (blank and comment lines included) and right after `-`, or only where YAML forbids them?** — built (task configs-in-yaml/01 · plugins/discipline/src/discipline/yamlconf.py (_Parser.next, _Parser.seq, _Parser.block); docs/SPEC.md §5)
  YAML allows tabs in some of these places (yaml-test-suite DK95, Y79Y), and the parsers disagree there: differential fuzzing found a tab-only blank line that npm `yaml` rejects and we had read as null.
  - [x] Refused everywhere in leading whitespace, and after `-` _(recommended, built)_
  - [ ] Follow YAML 1.2's tab rules exactly
  - [ ] Other:

- [ ] **A3. Which plain (unquoted) keys are accepted?** — built (task configs-in-yaml/01 · plugins/discipline/src/discipline/yamlconf.py (_IDENT, _Parser.plain_key); docs/SPEC.md §5)
  The brief says plain identifiers or quoted strings. Every key in today's profile, project, units and lens catalogue fits the identifier rule, which I checked.
  - [x] Identifiers only: a letter or `_`, then letters, digits, `_`, `-`, `.`, `/`; any other key must be quoted _(recommended, built)_
  - [ ] Any one-line plain scalar that reads as a string (so `A null:` or `Mark McGwire:` work unquoted)
  - [ ] Other:

- [ ] **A4. For a `|` or `>` block at the very end of a file with no final newline, does the value still end in a line break?** — built (task configs-in-yaml/01 · plugins/discipline/src/discipline/yamlconf.py (_Parser.block); docs/SPEC.md §5 'Accepted')
  A literal reading of the spec text could give no newline; the suite and the parsers it checks give one.
  - [x] Yes: the end of the file counts as a line break, as the yaml-test-suite expects (L24T/01, JEF9/02) _(recommended, built)_
  - [ ] No: no line break at the end of the file
  - [ ] Other:

- [ ] **A5. How does the canonical writer write a null value?** — built (task configs-in-yaml/01 · plugins/discipline/src/discipline/yamlconf.py (_scalar))
  Both read back as None. Tasks 04 and 05 write new files with it, so this sets what migrated configs look like.
  - [x] `key: null` _(recommended, built)_
  - [ ] `key:` (empty)
  - [ ] Other:

- [ ] **A6. Should the checks `discipline check` already failed on become load errors now that they are in the schema?** — built (task configs-in-yaml/02 · plugins/discipline/src/discipline/config.py (PROJECT, UNITS schemas, level PROBLEM))
  The brief says settings whose readers fall back stay warnings; these readers fall back too, but the check has always failed on them, and making them load errors would break every command for projects that only failed the check before.
  - [x] No: they stay check problems with the same messages (plus the line for YAML); their readers keep falling back _(recommended, built)_
  - [ ] Yes: a wrong value stops every command
  - [ ] Other:

- [ ] **A7. Are keys the schema doesn't know refused or warned about?** — built (task configs-in-yaml/02 · plugins/discipline/src/discipline/config.py (_Walk.mapping, Field.unknown))
  Refusing would break projects with keys from a newer discipline or keys of their own; a warning still names a misspelt key.
  - [x] A `discipline check` warning ("has unknown fields ..."), except inside customLenses entries and overrides.rules entries, where they are refused as before _(recommended, built)_
  - [ ] Refused on load
  - [ ] Other:

- [ ] **A8. What does `discipline lenses apply` / `lenses new` do when the file to change is YAML, before the in-place edits of step 3 exist?** — built (task configs-in-yaml/02 · plugins/discipline/src/discipline/lenses.py (_write))
  CLAUDE.md: never overwrite what a user wrote; no released version has YAML configs yet, and task 03 replaces this.
  - [x] Refuse with the change to make by hand, leaving the file untouched (no write when nothing changes) _(recommended, built)_
  - [ ] Rewrite it canonically with yamlconf.dumps, losing the person's comments
  - [ ] Other:

- [ ] **A9. Is the "what to write" part of a schema message given for JSON sources too?** — built (task configs-in-yaml/02 · plugins/discipline/src/discipline/config.py (_Walk.wrong))
  Existing tests pin the exact JSON messages (e.g. commits.pushDefault), and the fix text (quoting) is mostly about YAML.
  - [x] Only for YAML sources; JSON messages stay word for word as before _(recommended, built)_
  - [ ] For both
  - [ ] Other:

- [ ] **A10. Which wrong types stop the load, rather than only failing `discipline check`?** — built (task configs-in-yaml/02 · plugins/discipline/src/discipline/config.py (PROFILE, PROJECT, UNITS))
  Existing behaviour: a unit with malformed `lenses` still reaches the units-change refusal in `tasks built`, and profile types were always reported as 'profile: invalid: ...'.
  - [x] Load errors: the file not being a mapping, the units' structure (roots, globalExclude, units[].id/include/exclude/context, handoverBudgets), the project's prompt strings and `gate`, and the profile's `discipline`/`product`/`data`. A unit's `lenses` and the profile's lens settings are check problems, reported through lenses.validate _(recommended, built)_
  - [ ] Every wrong type stops the load
  - [ ] Other:

- [ ] **A11. When the checks are read at a git tree, does the schema apply?** — built (task configs-in-yaml/02 · plugins/discipline/src/discipline/review.py (value_at))
  SPEC §6.3: an absent or unreadable file at the base means the working tree's checks apply. A schema-invalid earlier file still says what the checks were.
  - [x] No: review.value_at compares the values as written, and only an unreadable or non-mapping file counts as absent _(recommended, built)_
  - [ ] Yes: a base the schema refuses counts as absent
  - [ ] Other:

- [ ] **A12. When the project's config is still the old JSON file, what do `lenses apply`, `lenses new` and `init` write?** — built (task configs-in-yaml/03 · plugins/discipline/src/discipline/lenses.py (_write_json, _main, new_lens); plugins/discipline/src/discipline/init.py (stamp_profile))
  The proposal doesn't say. The brief recommends the first option, following CLAUDE.md's rule that users' repositories are someone else's.
  - [x] Keep writing it as JSON exactly as before, and never migrate it as a side effect (migration is `discipline config migrate`, task 04) _(recommended, built)_
  - [ ] Write a YAML file in its place on the first write
  - [ ] Other:

- [ ] **A13. What does `set` do when the value it has to replace has a comment inside it (between its key line and its last line)?** — built (task configs-in-yaml/03 · plugins/discipline/src/discipline/yamlconf.py (set); docs/SPEC.md §5 'Editing a file a person wrote')
  The proposal requires every other byte to be kept but doesn't cover comments inside the value being replaced. A text-block line starting with `#` is refused the same way, as the brief asks.
  - [x] Refuse with a YamlError naming the comment's line and saying to move the comment above the key or make the change by hand; nothing is written (setting the value the file already has is not refused) _(recommended, built)_
  - [ ] Rewrite the value and drop the comment
  - [ ] Try to keep the comment next to the item it seems to belong to
  - [ ] Other:

- [ ] **A14. When `lenses apply` leaves a unit's `context` with no lens in a YAML units file, what happens to the key?** — built (task configs-in-yaml/03 · plugins/discipline/src/discipline/lenses.py (yaml_edits); docs/SPEC.md §6.7)
  For JSON, `apply` deletes the key. `{}` means the same to every reader and to `lenses check`.
  - [x] Set it to `context: {}`, since `set` replaces values and never deletes keys _(recommended, built)_
  - [ ] Delete the `context` key (needs a delete operation next to `set`)
  - [ ] Other:

- [ ] **A15. When `set` replaces a block value (a block list or mapping), what happens to blank lines inside it?** — built (task configs-in-yaml/03 · plugins/discipline/src/discipline/yamlconf.py (set))
  The brief says to replace exactly the value's lines. I took those to run from the key's line to the value's last content line.
  - [x] They go with the old value; blank lines and comments after its last line stay _(recommended, built)_
  - [ ] Refuse the edit as well
  - [ ] Other:

- [ ] **A16. Which file should the write helper use when the config has no file yet?** — built (task configs-in-yaml/07 · plugins/discipline/tests/test_team.py write_config)
  YAML is the target format (configs-in-yaml §3.1). Only `ConfigHelpersTest` hits this case; `NewFilesInUnitsTest` keeps its chosen file through `write_config_file`.
  - [x] The YAML file (config.path's default for a new config) _(recommended, built)_
  - [ ] Refuse, or write JSON while init still writes JSON
  - [ ] Other:

- [ ] **A17. Should expected messages and paths naming `units.json`/`project.json` (for example the `UNITS`/`PROJECT` constants in test_checks_from_base, the assertions in test_tasks) change in this task?** — built (task configs-in-yaml/07 · plugins/discipline/tests/test_checks_from_base.py:23-24, plugins/discipline/tests/test_tasks.py NewFilesInUnitsTest)
  The brief says no test's expected value changes and limits this task to reads and writes of the configs.
  - [x] Leave them for task 05, which switches init to YAML _(recommended, built)_
  - [ ] Make them format-agnostic now through config.rel
  - [ ] Other:

- [ ] **A18. What does the profile template hold for `discipline:` so it stays the first key before init stamps it?** — built (task configs-in-yaml/05 · plugins/discipline/skills/bootstrap/templates/agents-folder/profile.yaml:8)
  The brief asks for the key to come first so the stamp replaces it in place. The JSON template had no such key, so the YAML template loads to the JSON value plus `discipline: ''`.
  - [x] An empty string, `discipline: ''`: it passes the schema (a string), and `check` asks for no upgrade while it is empty _(recommended, built)_
  - [ ] Leave the key out: the stamp then adds it at the end, not first
  - [ ] A placeholder version such as `'0.0'`: `check` would ask for an upgrade on a copied template
  - [ ] Other:

- [ ] **A19. Does project.json's `_adapt` key become a comment, like `_comment`?** — built (task configs-in-yaml/05 · plugins/discipline/skills/bootstrap/templates/claude/review/project.yaml:5)
  The brief says the template loads like the JSON one minus its `_comment` keys. `_adapt` is another comment-like key, and a YAML file has real comments.
  - [x] Yes: an `ADAPT:` comment at the top of project.yaml, so init still lists the file as to adapt _(recommended, built)_
  - [ ] Keep it as a `_adapt` key, which the schema allows (keys starting with `_`)
  - [ ] Other:

- [ ] **A20. Should init's message for a kept JSON config already name `discipline config migrate`, which task configs-in-yaml/04 hasn't built yet?** — built (task configs-in-yaml/05 · plugins/discipline/src/discipline/init.py (main, the kept line))
  E10: prompts and help texts never claim a command that doesn't exist. The command is planned for the same release, but until task 04 is built it doesn't exist.
  - [x] Name it, as the brief asks and as config.py's old-format warning already does (both ship in the same release) _(recommended, built)_
  - [ ] Say only 'kept (older JSON format)' until task 04 lands
  - [ ] Other:

- [ ] **A21. What should `config migrate --dry-run` print?** — built (task configs-in-yaml/04 · plugins/discipline/src/discipline/config.py migrate(); docs/SPEC.md §5)
  The upgrade guide shows the dry run to the user before anything is deleted, so the content is shown.
  - [x] The full YAML it would write, indented under a 'would write' line, then 'would delete <json>' _(recommended, built)_
  - [ ] Only the names of the files it would write and delete
  - [ ] Other:

- [ ] **A22. When does the 'deleted' line say "git still has it"?** — built (task configs-in-yaml/04 · plugins/discipline/src/discipline/config.py _committed()/migrate())
  Saying it always would be false for an uncommitted or edited JSON file.
  - [x] Only when HEAD has the JSON file byte for byte; otherwise it says git doesn't have it and its value is in the YAML file _(recommended, built)_
  - [ ] Always
  - [ ] Other:

- [ ] **A23. Where does a nested `_comment` go when the template also comments that key?** — built (task configs-in-yaml/04 · plugins/discipline/src/discipline/config.py to_yaml())
  The brief asks for both, but doesn't say in which order.
  - [x] Template comment first, then the file's own `_comment` text _(recommended, built)_
  - [ ] The file's own comment only
  - [ ] The file's own comment first
  - [ ] Other:

- [ ] **A24. How is a long top-level `_comment` string laid out?** — built (task configs-in-yaml/04 · plugins/discipline/src/discipline/config.py _comment_text())
  The old `_comment` values are single lines of 500+ characters; unwrapped they wouldn't read well.
  - [x] Wrapped to 100 columns; each item of a list starts a new line (and is wrapped too) _(recommended, built)_
  - [ ] One line per string, unwrapped
  - [ ] Other:

- [ ] **A25. What does the command print for a config that has no file at all?** — built (task configs-in-yaml/04 · plugins/discipline/src/discipline/config.py migrate())
  Not every project has every config.
  - [x] Nothing; 'no config files: nothing to migrate' when none of the three exists _(recommended, built)_
  - [ ] A line per missing config
  - [ ] Other:

- [ ] **A26. Should this repository's migrated files keep the old `_comment` text as their top comment?** — built (task configs-in-yaml/04 · .agents/profile.yaml, .claude/review/project.yaml, .claude/review/units.yaml (lines 1-3))
  The brief asks for a review of the result so that the comments read well; the values are unchanged (checked).
  - [x] Shortened by hand to a three-line header (the old text repeated the per-key comments and named profile.json), with a comment added before testGlobs _(recommended, built)_
  - [ ] Keep exactly what the command wrote
  - [ ] Other:

- [ ] **A27. How close must words like 'older' or 'migrat' be for the claims test to accept an old JSON config name?** — built (task configs-in-yaml/06 · plugins/discipline/tests/test_plugin.py, config_claims and OLD_CONTEXT)
  The brief says an old name is fine only where the text says older, old format or migration. Line-wrapped prose often puts those words on the line before the name.
  - [x] Within 200 characters before or 80 after, in the text with whitespace collapsed (so a line break doesn't matter) _(recommended, built)_
  - [ ] Only on the same sentence or line
  - [ ] An explicit list of every allowed mention
  - [ ] Other:

- [ ] **A28. Which JSON files under .claude/review/ may the texts name as machine state?** — built (task configs-in-yaml/06 · plugins/discipline/tests/test_plugin.py, MACHINE_STATE)
  Proposal §3.1 lists the ledger, history, runs, trees and run state. outcomes.tmp.json is a per-run temporary file the review loop names.
  - [x] run.json and outcomes.tmp.json (the review loop's outcomes file), plus .jsonl logs, which the path pattern doesn't match _(recommended, built)_
  - [ ] Every *.json under .claude/review/ except the three configs
  - [ ] Other:

- [ ] **A29. How should a rule like `intersects` with a list as its set be shown in YAML, given the subset refuses nested flow lists?** — built (task configs-in-yaml/06 · README.md 'The rules are data'; plugins/discipline/skills/bootstrap/reference/setup.md)
  `intersects: [kinds, [web-app]]` would be refused by the parser, so the docs use the form the canonical writer produces.
  - [x] A block list whose second item is a flow list (`- kinds` / `- [web-app]`), as yamlconf.dumps writes it _(recommended, built)_
  - [ ] Block lists all the way down
  - [ ] Other:

## Settled
