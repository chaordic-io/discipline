---
title: The lens rules are a small JSON rule language in a registry
date: 2026-12-28
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: ["6.7"]                # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_lenses.py]
superseded-by:               # set later: the file of the decision that replaced it
from: harness-independence/03 # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Build step 3 of docs/proposals/harness-independence.md (§3.10, "Lenses fully configurable"): the rules
that turn the built-in lenses on were code (`decide` in `lenses.py`); they move into data the plugin
ships, which a project can extend or override. The task asked for the format to be recorded.

## Decision

- The built-in lenses are `plugins/discipline/src/discipline/lenses.json`, inside the package (the wheel
  packages `src/discipline` whole, so it travels with it): `sets` (named value sets, today `ui-kinds`)
  and `lenses`, in catalogue order, each `{name, checklist, secondOpinion?, cases}`. `cases` is a list of
  `{when, on, why}`: the first whose `when` holds decides the lens, and the last must be `"always"`. A
  simple lens has two cases (its rule, then `always` off); localisation's three cases are three.
- A rule is `"always"` or one operator: `{"nonEmpty": F}`, `{"notEqual": [F, VALUE]}`,
  `{"intersects": [F, SET]}` (a set name or a list), `{"countAbove": [F, N]}`, `{"allOf": [RULE, ...]}`,
  over the profile fields `kinds`, `interfaces`, `languages`, `ai` (lists) and `performance` (a single
  value). The operators' field types and the fields' allowed values are checked when the rule is read.
- A built-in reason may name the profile's values: `{F}` (a list joined with ", "), `{F.count}`,
  `{F.about}` (the value's description, `performance` only) and `{F&SET}` (the list's entries in SET,
  sorted). Placeholders are checked on load. Reasons the project writes (`why`) are never filled in, so
  braces in them stay as written.
- `parse_registry` validates on load (a ValueError naming the lens and the case); `dump_registry`
  writes it back, and the two round-trip. `CATALOGUE` and `SECOND_OPINION` are derived from it.
- The project extends it through the profile: a `customLenses` entry may carry `when` (on without one,
  as before), and `overrides.rules` replaces a built-in lens's rule, `{lens: {when, why}}`; `overrides.add`
  and `overrides.remove` still win. Kept under `overrides` so that a change to it is one of the profile's
  lens settings the checks from before a change already cover (`review.PROFILE_LENS_KEYS`, §6.3).

## Alternatives turned down

- **Python expressions** in the registry (`"len(languages) > 1 and kinds & UI"`), evaluated with `eval`
  or a restricted parser: code again, and a project's profile would run code in every session.
- **A per-lens `when`/`on`/`off` with a separate `firstMatching` form** for localisation: two shapes for
  one thing; `cases` is one shape that covers both.
- **A general expression language** (`anyOf`, `not`, comparisons, arbitrary fields): more than today's
  rules need; operators can be added when a rule needs one.
- **A top-level `lensRules` profile key** for overriding a built-in rule: it would not be among the
  profile settings that judge a change from before it (§6.3) without changing `review.py`, and an override
  of a rule is an override.
- **Templated reasons via `str.format`**: a stray brace in a reason would crash `decide`; the own
  placeholder syntax is checked on load.

## Conventions taken during the build

- A custom lens whose `when` does not hold is off with `custom: <why> (its rule does not hold)`; a lens
  whose `overrides.rules` entry holds is on with `project rule: <why>`, and off with
  `project rule: <why> (its rule does not hold)`.
- `overrides.rules` names built-in lenses only; for a custom lens the profile says to set its `when`.
- Custom rules may use the registry's named sets (`ui-kinds`).
