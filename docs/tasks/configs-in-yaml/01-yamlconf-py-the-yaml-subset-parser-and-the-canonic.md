---
title: 'yamlconf.py: the YAML subset parser and the canonical writer'
proposal: docs/proposals/configs-in-yaml.md
status: built                # draft | ready | building | built | blocked | dropped
owns: [plugins/discipline/src/discipline/yamlconf.py, plugins/discipline/tests/test_yamlconf.py, plugins/discipline/tests/yaml_cases/] # the paths this task changes; nobody else edits them meanwhile
depends-on: []               # task ids (<proposal>/<NN>) that must be done first
exclusive: no                # yes: runs alone (renames across the code, dependency upgrades)
spec: [5]                    # the docs/SPEC.md section(s)
acceptance: [plugins/discipline/tests/test_yamlconf.py] # the tests or spec rules that show it works
tracker:                     # the issue in the team's tracker, if any (e.g. LIN-412)
started: '2026-12-30T14:55:59.272Z'
base: 98a61069d662e586448c1c6cd6f9a4beaacc7053
built: '2026-12-30T15:33:47.446Z'
built-tree: 5d6a1ceabbe86135625fe599d104f96b2740760a
units: [records, review-loop]
blocked-by:
---

## Brief

Build step 1 of docs/proposals/configs-in-yaml.md (§3.2 the subset, §3.4 "A new file", §5 Parser and
Round trip; answers Q1 (a), Q2 (a)): a new standard-library module
`plugins/discipline/src/discipline/yamlconf.py` that reads and writes the YAML subset the configs use.
Nothing reads configs through it yet (task 02 does that); this task is the module and its tests only.

**Reading:** `loads(text: str, source: str = "<string>")` returns plain Python values (dict, list, str,
int, bool, None). It accepts exactly the subset of proposal §3.2:
- block mappings (keys: plain identifiers, or `'single'`/`"double"` quoted strings), nested by
  indentation of spaces;
- block lists, including lists of mappings (`- id: core` with the rest of the mapping indented under it);
- flow lists of scalars on one line (`[a, b, 'c d']`, `[]`), and the empty flow mapping `{}`;
- scalars: plain, single-quoted (`''` escapes a quote), double-quoted (the YAML 1.2 escapes: `\\`, `\"`,
  `\n`, `\t`, `\uXXXX`, ...), and `|` literal and `>` folded text blocks with the default (clip) chomping;
- comments on their own line and after ` #` (a `#` not preceded by a space is part of a plain scalar);
- an optional `---` on the first line only.

Typing is the YAML 1.2.2 core schema (https://yaml.org/spec/1.2.2/ §10.3; the proposal marks it
**(verify)**: check the table against the spec text before relying on it, and cite the section in the
module docstring): `true`/`True`/`TRUE`/`false`/`False`/`FALSE` are booleans; `null`/`Null`/`NULL`/`~` and an
empty value are None; decimal integers (and `0o`/`0x` forms if the core schema says so) are int; every
other plain scalar is a string. Floats (`0.10`, `1e3`, `.inf`) are part of the core schema but no
config has a float field: read them so that the value is what YAML 1.2 says it is (a float), and leave
rejecting them where a string is wanted to task 02's schemas, so the parser's meaning never departs from
YAML 1.2. `yes`, `no`, `on`, `off`, `NO`, `y` stay strings. `loads_with_lines(text, source)` returns `(value, lines)` where `lines`
maps each key path (a tuple of keys and list indexes, e.g. `("units", 2, "lenses")`) to the 1-based line
its value starts on, so task 02's schema errors and task 03's edits can name the line.

**Refusing:** each of these raises `YamlError` (a ValueError subclass) with the message
`<source>:<line>: <what> is not supported in discipline's YAML`: tabs used for indentation; anchors
(`&`) and aliases (`*`); tags (`!`); merge keys (`<<`); `---` after the first line and `...`; complex keys
(`?`); nested flow collections (`[a, [b]]`, `{a: 1}` other than `{}`); a duplicate key in one mapping.
Anything else the parser doesn't understand (bad indentation, an unclosed quote) is also a `YamlError`
with its line, never a silently wrong value. Model the error style on `frontmatter.py`.

**Writing (canonical):** `dumps(value, comments: dict[tuple, str] | None = None) -> str` writes a new
file: two-space indentation; block style for mappings and lists, except a list of short scalars on one
line as a flow list (pick and document a width limit, e.g. 80 columns); a string is quoted (single
quotes, double quotes when it needs escapes) whenever it would read back as something else: a boolean,
null, a number of any core-schema form, a leading indicator character (`-?:,[]{}#&*!|>'"%@` and the
backtick), a leading or trailing space, a ` #` or `: ` inside, an empty string, or a newline (multi-line
strings are written as `|` blocks when that round-trips, else double-quoted). `comments` maps a key path
to a comment written on the line(s) before that key (task 04 and 05 use it for the templates' per-key
comments and `_comment` keys); a `()` path is a comment at the top of the file. Mapping key order is
kept as given. The invariant: `loads(dumps(v)) == v` for every value made of dicts with string keys,
lists, strings, ints, bools and None.

Rests on: docs/SPEC.md §5 (Conventions; this task adds the config-format paragraph there: what the
subset accepts, the typing, what it refuses; task 06 writes the full config-files section), CLAUDE.md
"Tests for everything" (parsers get tests over tricky inputs and round-trip tests, no third-party test
libraries), E6 (no dependency). The `tests/yaml_cases/` folder holds the golden cases as data files.

Done: `python3 -m unittest tests.test_yamlconf` passes with the tests below, and `make lint` passes.

## Tests

`plugins/discipline/tests/test_yamlconf.py` (acceptance), with data in `plugins/discipline/tests/yaml_cases/`:
- **Golden cases:** examples from the YAML 1.2.2 spec (chapter 2) and from the yaml-test-suite
  (https://github.com/yaml/yaml-test-suite) that fall inside the subset, each copied in as a `.yaml` file
  with its expected value as a `.json` file beside it (cite the example or test id in the file); each
  loads to its expected value. Cases from the same sources that use refused constructs are checked to be
  refused. Verify these sources (the proposal marks them **(verify)**); if the suite can't be fetched,
  write the cases from the spec's examples and report it under assumptions.
- **Refusals:** one test per refused construct, asserting the `YamlError`, its line number and the
  "is not supported" wording; plus unclosed quotes and bad indentation.
- **Typing table:** `no`, `on`, `NO`, `yes`, `off` -> strings; `true`, `False` -> bools; `~`, `null`,
  empty -> None; `0.10`, `1e3` -> floats; `12` -> int; `'true'`, `"12"` -> strings; `a#b` -> `"a#b"`;
  `a #b` -> `"a"`.
- **Lines:** `loads_with_lines` gives the right line for nested keys, list items and text blocks.
- **Text blocks:** `|` and `>` with the default chomping, indentation kept inside `|`, trailing blank lines.
- **Round trip (property-style, seeded `random`, no third-party library):** a loop over a few hundred
  generated values (nested mappings and lists, empty ones, strings that need quoting: every indicator,
  reserved words in all cases, numeric-looking strings, leading/trailing spaces, ` #`, unicode,
  multi-line) asserting `loads(dumps(v)) == v`; plus `dumps` of a given value equals a pinned canonical
  text, and comments passed to `dumps` appear before their keys and are ignored on load.

## Built

<!-- Filled in while building: conventions taken without asking, and each assumption made where the
spec was silent (its item in docs/assumptions/), so they can be confirmed or changed. -->

- `plugins/discipline/src/discipline/yamlconf.py`: `loads`, `loads_with_lines`, `dumps`, `resolve`,
  `YamlError`; SPEC §5 gains the config-format paragraph. The core-schema table was checked against
  YAML 1.2.2 §10.3.2; the yaml-test-suite was fetched (tag data-2022-01-17): 63 cases the subset
  accepts are golden files, the other 339 (245 valid YAML outside the subset, 94 invalid) must be
  refused at their line (`tests/yaml_cases/cases.json`).
- Conventions and the tab, multi-line and end-of-file choices:
  docs/decisions/2026-12-30-yamlconf-refuses-tabs-in-leading-whitespace-and-multi-line-s.md.
- Assumptions reported to the workflow: a scalar continued over several lines is refused rather than
  folded; tabs in leading whitespace are refused on blank and comment lines too.
