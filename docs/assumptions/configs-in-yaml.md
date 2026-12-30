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

## Settled
