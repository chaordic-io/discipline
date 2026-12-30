---
title: Configs in YAML - the files people edit in YAML, read by a strict standard-library subset parser
status: building             # proposal | accepted | building | built | dropped
date: 2026-12-30
accepted-by: [maintainer]    # who accepted it (names or roles); set by `discipline proposals accept`
accepted: 2026-12-30         # the date it was accepted
area: [method]
decisions: [docs/decisions/2026-12-30-configs-people-edit-are-yaml-read-by-our-own-strict-subset-p.md] # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer answered project-owned-lenses §Q 1 on 2026-12-29: they "would prefer yaml for human
readability, unless it has significant drawbacks I am unaware of. Same for other configs." I listed the
drawbacks: Python's standard library has no YAML parser, YAML 1.1's implicit typing, keeping comments when
the CLI writes, and strict indentation. I recommended YAML for the configs people edit, read by a strict
subset parser of our own, with machine state staying JSON. I also recommended building it as its own
proposal, before project-owned-lenses, so the new lens file is YAML from the start. The maintainer agreed
on 2026-12-30 ("yes write the YAML proposal").

## Summary

- **The files people edit become YAML:**
  - the product profile (`.agents/profile.json` becomes `profile.yaml`);
  - the project's settings (`.claude/review/project.json` becomes `project.yaml`);
  - the review units (`units.json` becomes `units.yaml`);
  - and, when they are built, project-owned lenses and harness-independence's pipeline files.
- **What machines write stays JSON or JSONL.** That covers the ledger, history, runs, trees, run state, a
  task's `task.json`, `--json` output, and the files whose format Claude Code fixes (`plugin.json`,
  `settings.json`).
- **A strict subset parser, `yamlconf.py`, with no dependency.** It handles block mappings and lists,
  flow lists, `|` and `>` text blocks and comments, with YAML 1.2 core typing, so `no`, `on` and `NO`
  stay strings. Anchors, tags, merge keys and several documents in one file are refused, each with its
  line number. Every file it accepts means the same under a full YAML 1.2 parser.
- **Validated by a schema per file.** A wrong type is an error that names the key and the fix ("quote
  it"). Values are never coerced silently.
- **The CLI edits a file a person wrote line by line** (`lenses apply`, `init` and the profile writes).
  It replaces only the value it changes and keeps comments, order and layout byte for byte. It refuses
  where it can't edit in place (§Q 3).
- **Migration.** `discipline config migrate` converts each JSON config to YAML, turning `_comment` keys
  into comments. `/discipline:upgrade` runs it. Until 1.0, a JSON file is still read when its YAML file
  is missing, and `discipline check` warns about it (§Q 4).
- **One loader (E2).** Every reader goes through `config.load(name)`, so there is one place for the
  name, the format and the old-format fallback. The workflows already get the settings from the CLI, so
  they don't change.
- About 13 h over 6 steps, built before project-owned-lenses, in 0.9.0.

## Assumptions

None beyond §Q: the questions there are the open points.

## Purpose fit

SPEC §0: teams let agents work unattended, and people steer the method through a few files they read
and edit: the profile, the settings, the units, and soon the lenses and pipelines. Comments explain a
choice where it is made. JSON's `_comment` keys are a workaround, and one comment per file is all they
give. Readable config makes the "the project owns it" direction of project-owned-lenses practical. It
adds no dependency (E6), so it touches no non-goal.

## 1. Current state

- **Configs people edit, all JSON:**
  - `.agents/profile.json`: the product (kinds, languages, interfaces, overrides, customLenses). It is
    read by `lenses.py:301` `load_profile` and by the session hooks, which test it exists
    (`hooks/session_hooks.py:9`). It is written by `lenses.py:574`.
  - `.claude/review/project.json`: the gate, affected gate, build and commit policy. It is read in
    `review.py` and `build.py` through `review.load` (`review.py:236`).
  - `.claude/review/units.json`: the units, globs and context, with the lens lists that `lenses apply`
    writes (`lenses.py:585`, `lenses.py:636`). It is read at import, `review.py:122`.
  - Templates: `skills/bootstrap/templates/agents-folder/profile.json` and the `.claude/review` templates.
    `init.py:273` writes them stamped.
- **Explanations in `_comment` keys:** one per file (`project.json`, `units.json`). Explaining a
  particular setting has no other place.
- **A YAML precedent:** `frontmatter.py` (176 lines) reads and writes the flat YAML subset of the
  front matter in decisions, proposals, tasks and work files. It is strict and reports errors with line
  numbers. Values are strings or lists of strings; there is no nesting.
- **Coming:** project-owned-lenses adds a lens file under `.agents/` (format open, pending this
  proposal). harness-independence phase 2 adds `.discipline/pipelines/build.json` and `review.json`
  (§3.12), and phase 6 moves `.claude/review/` to `.discipline/`.
- **Missing:** a parser for nested YAML, a writer that keeps a person's comments, and a migration.

## 2. Requirements and sources

- **No dependencies (CLAUDE.md, E6).** PyYAML and ruamel.yaml are out. The parser is ours, and so are
  its tests, with no third-party test libraries.
- **YAML 1.2.2, core schema** (https://yaml.org/spec/1.2.2/, §10.3) **(verify)**:
  - only `true`/`false` (with `True`, `TRUE`, `False`, `FALSE`) are booleans;
  - `null`, `~` and an empty value are null;
  - `yes`, `no`, `on` and `off` are plain strings.
  YAML 1.1 (https://yaml.org/type/bool.html) read those as booleans. That is the "Norway problem":
  `NO` read as false.
- **Floats:** `0.10` is a number under the core schema, so a version written bare would lose its zero.
  Our schemas have no float fields, so a bare number where a string is expected is an error naming the
  key, never a coercion.
- **Users' repositories are someone else's (CLAUDE.md):** migration never deletes a file a person wrote
  without saying so. Every format change has a migration note in `CHANGELOG.md` that
  `/discipline:upgrade` applies.
- **Quiet, safe hooks:** the session hook reads the profile's presence at every start, so the check
  stays a file test and parses nothing.
- **Tests (CLAUDE.md):** a parser gets tests over the tricky inputs, and round-trip tests.

## 3. Design

### 3.1 Which files

| File today | Becomes | Why |
|---|---|---|
| `.agents/profile.json` | `.agents/profile.yaml` | a person describes the product |
| `.claude/review/project.json` | `project.yaml` (same folder, moving with phase 6) | a person sets the gate and policies |
| `.claude/review/units.json` | `units.yaml` (same) | a person draws the units |
| the project's lens file (project-owned-lenses) | `.agents/lenses.yaml` | born YAML |
| `.discipline/pipelines/*.json` (harness-independence phase 2) | `*.yaml` | born YAML |
| the plugin's `lenses.json` catalogue | `lenses.yaml` | read when a project ejects or diffs a starter *(convention)* |

Everything else stays JSON or JSONL *(convention)*: append-only logs, run state, a task's `task.json`,
the `--json` outputs, and the manifests Claude Code reads.

### 3.2 The subset

The parser reads:
- block mappings, with keys as plain identifiers or quoted strings;
- block lists, including lists of mappings;
- flow lists of scalars (`[a, b]`), and the empty `{}`;
- scalars:
  - plain, `'single'` or `"double"` quoted (with the usual escapes);
  - `|` (literal) and `>` (folded) text blocks, with the default chomping;
- comments, on a line of their own or after ` #`.

Typing follows the core schema: booleans, null, integers. Every other plain scalar is a string.

It refuses each of these with `file:line: <what> is not supported in discipline's YAML`:
- tabs used for indentation;
- anchors (`&`) and aliases (`*`);
- tags (`!`);
- merge keys (`<<`);
- `---` beyond the first line, and `...`;
- complex keys (`?`);
- nested flow collections;
- a key that appears twice.

The property the tests hold it to is that every document it accepts means the same as it does under
YAML 1.2. The golden cases come from the YAML spec's examples and from the yaml-test-suite
(https://github.com/yaml/yaml-test-suite) **(verify)**. The cases inside the subset are copied in as test
data, and the cases outside it are checked to be refused.

### 3.3 Schemas

Each file has a small schema in code: its keys, types, required fields and allowed values. It is checked
on load and by `discipline check`. The checks that exist today (`build.py:990`, the profile's
placeholders, `lenses check`) move into it. An error names the file, the line, the key, what was expected
and what to write, for example: "`plugin` must be a string: write `'0.10'`".

### 3.4 Writing

There are two cases:
- **A new file** (`init`, `config migrate`, `lenses init`): the writer puts out a canonical form.
  - Two-space indentation, and block style for everything except short lists of scalars.
  - A string is quoted whenever it would read as something else: a boolean, a null, a number,
    something starting with an indicator, a leading or trailing space, or a ` #`.
  - Comments come from the template.
  - It round-trips: write, then read, gives back the same value.
- **A file a person has edited** (`lenses apply` writing the units' lens lists, the profile writes):
  edits by path.
  - `set(path, value)` replaces the lines of exactly that value, at its indentation, and appends a key
    that is missing at the end of its mapping.
  - Every other byte, including comments, stays as it was.
  - Where the value is in a form the editor doesn't rewrite (a flow list spread over several lines, a
    text block with a comment inside), it refuses and names the line. It never rewrites the whole file.

### 3.5 Loading and migration

- `config.load(name)` reads `<name>.yaml`. When that is missing, it reads `<name>.json`, and `discipline
  check` warns: "`.agents/profile.json` is the old format: run `discipline config migrate`". When both
  exist, it is an error (two sources of truth, E2).
- `discipline config migrate [--dry-run]` writes each YAML file from its JSON one and checks that the two
  load to the same value. Then it deletes the JSON file and says so, listing what it deleted (git still
  has them). `_comment` keys become a comment at the top, and the template's per-key comments are added
  where the key exists.
- `/discipline:upgrade` runs `config migrate`, using the CHANGELOG migration note.
- If phase 6 (`.claude/review/` moving to `.discipline/`) ships in the same release, one upgrade step does
  both, so a project migrates once.

### 3.6 What reads the configs

- The CLI, through `config.load`. `review.py:122`'s import-time read becomes a lazy one, so an error is
  reported by the command rather than at import.
- **The workflows:** no change. They get settings through `discipline review plan` and `build plan`.
- **The session hook:** it tests that `profile.yaml` or `profile.json` exists.
- **The docs and prompts:** the skills, the README, SPEC and templates name the new files. A claims test
  pins every config path a prompt names to a file `config.load` knows (E10).

## 4. Options considered

- **Stay with JSON.** Nothing to build, but no comments, and noisy to read and edit by hand. The
  maintainer prefers YAML.
- **TOML.** Python reads it with `tomllib`, but only from 3.11, and the CLI supports 3.10. The standard
  library has no TOML writer, and deep nesting such as units or lens rules reads poorly as tables.
  Turned down.
- **Vendor a YAML library.** PyYAML's pure-Python part is large, it is YAML 1.1 (the Norway problem), and
  it is a dependency in all but name (E6). Turned down.
- **JSON with comments (JSONC or JSON5).** A small parser would do, and it is closer to today. But it is
  still braces and quotes, editors and tools disagree on the dialect, and it isn't what the maintainer
  asked for.
- **Full YAML 1.2 ourselves.** That is a large surface (anchors, tags, complex keys) for features configs
  don't need, and each one is a way for a file to mean something unexpected. Turned down in favour of the
  subset.
- **Split generated lists out of `units.yaml`** (for example the lens lists into a generated file) instead
  of editing in place. This is §Q 3's alternative.

## 5. Tests and verification

- **Parser:**
  - golden cases from the YAML 1.2.2 examples and yaml-test-suite that fall inside the subset, each
    loading to its expected value;
  - every refused construct with its line number;
  - the typing table: `no`, `on`, `NO`, `0.10`, `1e3`, `~`, empty, `'true'`.
- **Round trip:** a property-style loop over generated values (nested mappings and lists, strings that
  need quoting, unicode, multi-line strings). Each is written, read back and compared.
- **Edits:** `set` on every value form keeps every other byte, checked by diffing to exactly the changed
  lines. It refuses the forms it doesn't edit, and leaves the file untouched.
- **Migration:**
  - every JSON config in the tests and in the bootstrap templates migrates to YAML that loads to the
    same value;
  - this repository's own configs migrate, run in a temporary copy;
  - `_comment` keys become comments;
  - JSON and YAML both present is an error.
- **Loader:** the JSON fallback and its warning, and errors reported by the command, not at import.
- **Claims (E10):** every config path named in the skills, prompts, README and templates exists in
  `config.load`'s table.

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `yamlconf.py`: the subset parser and the canonical writer, with the golden, refusal, typing and round-trip tests | 4 h |
| 2 | `config.py`: `load(name)` with the JSON fallback, a schema per file, and every reader switched to it (`review.py`, `build.py`, `lenses.py`, `check.py`, `init.py`, the session hook) | 3 h |
| 3 | Edits by path (`set`) that keep a person's bytes; `lenses apply`, `init` and the profile writes use them | 2 h |
| 4 | `discipline config migrate [--dry-run]` and the `/discipline:upgrade` step; this repository's configs migrated | 1.5 h |
| 5 | Bootstrap templates as YAML with per-key comments; the plugin's lens catalogue as YAML | 1 h |
| 6 | Docs: SPEC (config files), README, skills and prompts naming the new paths, the claims test, the CHANGELOG migration note, a decision | 1.5 h |

## Q. Questions for the user

1. **Which files become YAML?**
   - (a) The files people edit: profile, project settings, units, project lenses and pipelines, with
     machine state staying JSON/JSONL *(recommended: comments where people choose, and the logs stay fast
     and append-safe)*.
   - (b) As (a), plus the small state files people sometimes read (`run.json`, `task.json`).
   - (c) Only the new files (lenses, pipelines), with the existing configs staying JSON.
2. **How much of YAML?**
   - (a) The subset of §3.2: block structure, flow lists, text blocks, comments, core typing. Anchors,
     tags and merge keys are refused *(recommended: everything a config needs; each feature left out is
     one less way to surprise)*.
   - (b) Smaller: no text blocks, so long strings stay on one line.
   - (c) Larger: anchors and aliases too, for repeated globs in units.
3. **How does the CLI write into a file a person edited?**
   - (a) In place, by path: only the changed value's lines change, and comments and layout are kept. It
     refuses with the line number where it can't *(recommended)*.
   - (b) Generated parts move to their own generated file (the units' lens lists into
     `units.lenses.yaml`), so the CLI never writes a file a person edits.
   - (c) Rewrite the whole file canonically, losing the person's comments.
4. **How long are the JSON files still read?**
   - (a) Until 1.0. A JSON file is read when its YAML file is missing, with a `discipline check` warning,
     and `/discipline:upgrade` migrates *(recommended: a project that hasn't upgraded keeps working)*.
   - (b) Only in 0.9.0, and removed in the next minor.
   - (c) Not at all: 0.9.0 reads YAML only, and the upgrade must run first.
5. **Order.**
   - (a) Build it next, before project-owned-lenses, so the lens file is YAML from the start, all in
     0.9.0 *(recommended)*.
   - (b) After project-owned-lenses, converting its file then.

## Q-a. Answers

- Q1: (a) the files people edit; machine state stays JSON/JSONL.
- Q2: (a) the subset of §3.2.
- Q3: (a) edits in place, by path.
- Q4: (a) JSON still read until 1.0, with a check warning.
- Q5: (a) built next, before project-owned-lenses, in 0.9.0.
- Answered by maintainer, 2026-12-30.
- Accepted by maintainer, 2026-12-30.

## Built
