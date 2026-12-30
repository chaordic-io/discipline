---
title: 'yamlconf refuses tabs in leading whitespace and multi-line scalars, and takes golden cases from the yaml-test-suite'
date: 2026-12-30
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: ['5']                  # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_yamlconf.py] # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: configs-in-yaml/01     # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Building `yamlconf.py` (configs-in-yaml step 1) meant drawing the subset's edges where YAML 1.2's own
rules are intricate: tabs, scalars over several lines, and the end of a text block. The proposal requires
that every document the parser accepts means the same under YAML 1.2 (§3.2), and the tests had to show
that against outside cases.

## Decision

- **Tabs:** a tab anywhere in a line's leading whitespace is refused, on blank and comment lines too, and
  a tab right after `-`. YAML allows tabs in some of these places (yaml-test-suite DK95, Y79Y), and the
  rules differ between parsers; a refusal can't be misread.
- **Scalars over several lines** (a plain scalar continued on the next line, a quoted string with a line
  break in it) are refused. Text that spans lines goes in a `|` or `>` block, which is all the configs
  need.
- **The end of the file counts as a line break** for a `|` or `>` block's clip chomping, as the
  yaml-test-suite expects (L24T/01, JEF9/02).
- **Golden cases come from the yaml-test-suite** (https://github.com/yaml/yaml-test-suite, tag
  data-2022-01-17, MIT), which carries the YAML spec's examples: the cases the subset accepts are copied
  into `tests/yaml_cases/accepted/` with their expected JSON, and every other case is listed in
  `tests/yaml_cases/cases.json` and must be refused, at its line. The suite's licence is copied beside
  them.

## Alternatives turned down

- **Follow YAML's tab rules exactly:** more code for no config's benefit, and a differential check
  against another YAML 1.2 parser showed the parsers disagree on tab-only lines.
- **Fold multi-line plain and quoted scalars as YAML does:** one more set of folding rules to get right,
  and a person who wraps a long value by accident would get a value they didn't mean without an error.
- **Write the golden cases by hand from the spec's examples only:** fewer cases, and none of the suite's
  invalid documents, which check that nothing invalid is read as a value.

## Tried and abandoned

- While building, the parser was fuzzed against the npm `yaml` package (a YAML 1.2 core-schema parser,
  used only in a scratch folder, never a dependency): mutants of the golden cases and generated
  documents, about 240,000 accepted. Doing so found the tab-only blank line after an empty value, now
  refused. The one remaining difference (`-  `, a blank line, a comment, then the item's value) is that
  parser's error on a valid document; this parser reads it as YAML 1.2.2's productions say.

## Conventions taken during the build

- A flow list is written on one line while the whole line fits in 80 columns (`yamlconf.WIDTH`).
- An empty value is written `null`.
- `loads_with_lines` gives the line a value starts on: the key's own line for a scalar, a flow list and a
  text block's `|`, and the first line of a nested block.
