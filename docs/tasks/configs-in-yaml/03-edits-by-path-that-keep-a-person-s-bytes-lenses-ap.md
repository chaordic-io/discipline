---
title: 'Edits by path that keep a person''s bytes; lenses apply, init and the profile writes use them'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/yamlconf.py, plugins/discipline/tests/test_yamlconf.py, plugins/discipline/src/discipline/lenses.py, plugins/discipline/src/discipline/init.py, plugins/discipline/tests/test_lenses.py, plugins/discipline/tests/test_plugin.py, plugins/discipline/tests/test_config.py] # the paths this task changes; nobody else edits them meanwhile
depends-on: [configs-in-yaml/01, configs-in-yaml/02] # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5, 6.7]               # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_yamlconf.py, plugins/discipline/tests/test_lenses.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T17:23:32.618Z'
base: dc3113b63170fcaf62b8205625e1afaf55386852
built: '2026-12-30T17:40:00.486Z'
built-tree: 7fb80f87b53d5acadb5f4e77d02c24f7254eb0d5
units: [cli, records, review-loop]
blocked-by:
---

## Brief

Build step 3 of docs/proposals/configs-in-yaml.md (§3.4 "A file a person has edited", §5 Edits; answer
Q3 (a): edit in place, by path): the CLI writes into a YAML config a person edited without touching
anything else in it.

**In `yamlconf.py` (task 01's module):** `set(text, path, value, source) -> str`, where `path` is a key
path (a tuple of mapping keys and list indexes, as `loads_with_lines` uses) and `value` any value
`dumps` writes. It replaces exactly the lines of that value, written at its indentation in the
canonical form (task 01's quoting rules; a list of short scalars as a flow list when the old value was
a flow list or absent, else block style), and every other byte of the file stays as it was: comments
(including a trailing ` # comment` on the key's line), blank lines, key order, quoting style of other
values, the final newline or its absence. A key missing from an existing mapping is appended at the end
of that mapping, at the mapping's indentation; a missing parent mapping is created the same way. Where
the old value is in a form `set` doesn't rewrite (a flow list spread over several lines, a text block
with a comment inside, anything else you find ambiguous), it raises `YamlError` naming the line and
saying what to change by hand, and the file is not written. It never rewrites the whole file. The
result must load (`loads`) to the old value with only `path` changed: check that inside `set` and
refuse otherwise, so a bug can never write a file that means something else.

**Callers switched** (they read through `config.load` since task 02):
- `lenses apply` (`lenses.py` `main`): writes each unit's `lenses` list with `set` per unit
  (`("units", i, "lenses")`) instead of dumping the whole units file;
- `lenses new` (`new_lens`): `customLenses.<name>` in the profile and the `globalExclude` addition in
  units, with `set`;
- `init` (`init.py` `stamp_profile`): the `discipline` version stamp in a new profile, with `set`
  (kept first in the mapping: an added key goes at the end, so replace the value of the `discipline:`
  key the template has; task 05 makes the YAML template, so test it here with a YAML fixture).

When the project's config is still the old JSON file (not migrated, read through task 02's fallback),
these commands keep writing it as JSON exactly as today, and never migrate it as a side effect
(migration is explicit, the `config migrate` command of task 04; CLAUDE.md "Users' repositories are
someone else's"). This is the recommended reading of the proposal, which doesn't say: report it under
assumptions.

Rests on: proposal §3.4 and Q3 (a); docs/SPEC.md §6.7 (the lenses commands), §5 (add one paragraph:
commands edit a YAML config in place and keep the rest byte for byte, refusing with the line where they
can't). Depends on configs-in-yaml/01 and /02.

Done: the tests below pass, the existing lenses and init tests pass, `make check` passes.

## Tests

- `plugins/discipline/tests/test_yamlconf.py` (acceptance): `set` on every value form (plain, quoted,
  flow list, block list, block mapping, nested mapping in a list item, `|` block, empty value, missing
  key, missing parent) asserting, by a line diff, that exactly the value's lines changed and every
  other byte is identical (comments, blank lines, trailing comment on the key line, no final newline);
  a property-style loop (seeded `random`) over generated documents with comments: `set` then `loads`
  equals the old value with that path changed, and the untouched lines are byte-identical; the refused
  forms raise `YamlError` with the line and leave the text unchanged.
- `plugins/discipline/tests/test_lenses.py` (acceptance): applying lenses to a commented `units.yaml`
  changes only the `lenses` lines; adding a lens to a commented `profile.yaml`; both on JSON configs
  still write JSON as before (no migration).
- `plugins/discipline/tests/test_plugin.py`: init stamps the version into a YAML profile keeping its
  comments.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `yamlconf.set` uses positions the parser records (key lines and columns, the last line of each value,
  comment lines, text-block lines starting with `#`). It reads its result back and compares it strictly
  with the expected value. Decision:
  docs/decisions/2026-12-30-config-edits-in-place-are-checked-by-reading-the-result-back.md.
- Assumptions (reported to the workflow, which lists them in docs/assumptions/configs-in-yaml.md):
  - an older JSON config stays JSON when the lenses commands write it, and is never migrated as a side
    effect;
  - a value with a comment inside is refused rather than rewritten without the comment;
  - `lenses apply` sets a unit's `context` that no longer has any lens to `{}` instead of deleting the key.
