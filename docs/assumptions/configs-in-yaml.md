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

## Settled
