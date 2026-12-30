---
title: Project-owned lenses - the plugin's lenses as starter templates, the project's lens config as the truth
status: proposal             # proposal | accepted | building | built | dropped
date: 2026-12-28
accepted-by:                 # who accepted it (names or roles); set by `discipline proposals accept`
accepted:                    # the date it was accepted
area: [review]
decisions: []                # the docs/decisions/ files this proposal led to
---

> Points marked *(convention)* are settled here without asking. The
> questions in §Q are the user's call. Statements about laws, standards or third-party behaviour cite a
> source; those marked **(verify)** must be checked against the primary source before the step that
> implements them. The spec and `docs/decisions/` are updated in the build steps, not here.

## Request

The maintainer answered harness-independence assumption A10 ("can `overrides.rules` also replace a custom
lens's rule?") on 2026-12-28 by reframing it: "we view lenses now as templates and starter
recommendations, there is no 'override', just the evolving lenses and lens configs." I agreed, on three
conditions: upstream fixes still reach projects, profile changes suggest lenses instead of switching them
silently, and existing projects migrate without a change in behaviour. The maintainer chose to build it as
its own proposal, after harness-independence phase 1, with task 03 (the lens registry) committed as built
in the meantime (docs/assumptions/harness-independence.md#a10).

## Summary

- The plugin's lens registry (`lenses.json`, SPEC §6.7) becomes a **catalogue of starter lenses**: a rule,
  a reason and a checklist each. It no longer decides a project's lenses at review time.
- A project's lenses live in **one file the project owns**, `.agents/lenses.json` (§Q 1). Each lens has
  its rule, its reason, its checklist and its provenance: the starter it came from, with the plugin version
  and a hash of the starter's content, or `project` for a lens of its own.
- `discipline lenses init` **generates** that file from the catalogue and the profile. `discipline lenses
  apply` writes the selection into `units.json`, as today. There is no `overrides` and no `customLenses`:
  turning a lens off, changing its rule or adding a lens are all edits to the same file.
- **Profile changes suggest, never switch.** When the profile changes so that a starter's rule now holds
  (or no longer holds), `discipline lenses suggest` lists the lens to add or retire, citing the rule.
  Whether a suggestion is applied unattended follows the autonomy setting from harness-independence §3.14
  (`suggest` by default; `auto` never removes a lens).
- **Upstream fixes reach projects.** `/discipline:upgrade` compares each lens's provenance with the
  catalogue. An untouched lens whose starter changed is offered the new version. A lens the project
  edited gets a diff to read, and is never overwritten.
- **Migration.** On upgrade, the file is generated from what the project runs today (the built-in
  selection, `overrides.add/remove/rules`, `customLenses`), so the review loop selects exactly the same
  lenses before and after. `discipline check` warns while a profile still holds the old keys.
- About 9 h over 5 steps. Release: with or after harness-independence phase 1 (§Q 4).

## Assumptions

None beyond §Q: the questions there are the open points.

## Purpose fit

SPEC §0: teams let agents work unattended, and the method adapts to the project (the retro). Lenses that
the project owns are what retro and people can change without fighting a plugin default. Keeping
provenance stops each project from drifting away from the plugin's fixes, which would undo the point of a
shared method. It touches no non-goal.

## 1. Current state

- `plugins/discipline/src/discipline/lenses.py` (643 lines): `decide` (line 466) works out each lens from
  the registry's `cases`, then `customLenses` (`custom`, line 313), `overrides.rules`, and last
  `overrides.add/remove`. `apply` (line 505) writes the result into `.claude/review/units.json`, and
  `check` (line 527) fails when the two disagree.
- `plugins/discipline/src/discipline/lenses.json` (44 lines): the built-in catalogue and its rules (task
  harness-independence/03, not yet released).
- `.agents/profile.json` (template:
  `plugins/discipline/skills/bootstrap/templates/agents-folder/profile.json`) carries `overrides` and
  `customLenses` beside the product's description.
- Checklists: the plugin's `agents/*-reviewer.md`. Project additions are overlays,
  `.agents/overlays/<lens>.md` (`overlays.py`). A custom lens names its own checklist file.
- The review loop's checks read lens settings from before a change (`review.PROFILE_LENS_KEYS`, SPEC
  §6.3).
- Missing: the provenance of a project's lenses, an upgrade path for lens fixes, and suggestions when the
  profile changes.

## 2. Requirements and sources

- **Users' repositories are someone else's (CLAUDE.md):** generation never overwrites what a project
  wrote. A format change comes with a migration note in `CHANGELOG.md` that `/discipline:upgrade` applies.
- **Autonomy:** harness-independence §3.14. Suggest-and-approve, or auto until told otherwise, with
  approvals and revocations recorded.
- **Checks read from before a change:** SPEC §6.3. The new file joins the keys whose earlier version
  judges a change.

## 3. Design

### 3.1 The file

`.agents/lenses.json` *(location: §Q 1)*:

```json
{
  "lenses": {
    "security": {"from": {"starter": "security", "plugin": "0.9.0", "hash": "<sha256 of the starter>"},
                 "when": "always", "why": "every project", "checklist": "plugin:security",
                 "secondOpinion": true},
    "localisation": {"from": {"starter": "localisation", "plugin": "0.9.0", "hash": "..."},
                     "on": false, "why": "one language only (en)"},
    "billing-rules": {"from": "project", "when": "always", "why": "money math",
                      "checklist": ".agents/lenses/billing-rules.md"}
  }
}
```

- `when` uses the rule language of SPEC §6.7, unchanged. `on: false` keeps a lens listed but off, so a
  later suggestion doesn't offer it again without saying so.
- `checklist` is `plugin:<starter>` (the plugin's file plus the project's overlay, as today) or a project
  path *(§Q 2)*.
- The `hash` covers the starter's rule, reason and checklist text, so a change to any of them is
  "upstream changed".

### 3.2 Commands

- `discipline lenses init`: generate the file from the catalogue and the profile. It refuses when the file
  exists.
- `discipline lenses show / apply / check`: as today, reading the file instead of the profile's keys.
- `discipline lenses suggest [--json]`: the starters whose rule now holds and that the file doesn't list,
  and the listed lenses whose rule no longer holds, each with the rule and the profile values behind it.
- `discipline lenses adopt <lens>`: take the catalogue's current version of an untouched lens. It refuses
  when the lens differs from its recorded starter.
- `discipline lenses new`: as today, writing into the file.

### 3.3 Upgrade

`/discipline:upgrade` gets a step. Run `lenses suggest` and compare provenance:
- for an untouched lens whose starter changed, offer `adopt`;
- for an edited one, show the starter's diff since the recorded hash and leave it alone;
- for a starter that is new to the catalogue, offer it as a suggestion.

### 3.4 Migration

`discipline lenses init --from-profile` writes the file so that `show` prints the same selection as
before:
- the built-in lenses as starters with their current rules;
- `overrides.rules` as edited rules;
- `overrides.remove` as `on: false` with its reason;
- `overrides.add` as `when: "always"` with its reason;
- `customLenses` as project lenses.

Then it tells the user to delete the old keys. It never deletes them itself. The test is that `show`
prints the same before and after, over every profile shape in the tests.

## 4. Options considered

- **Keep overrides on top of plugin defaults** (today, task harness-independence/03). Upstream changes
  flow in automatically, but the project's lens config is spread over three keys and a registry it can't
  see, and "override" says the plugin is the truth. The maintainer turned it down (A10).
- **Copy lenses with no provenance.** This is simplest, but plugin fixes never reach a project again.
  Turned down: it gives up the shared method.
- **Lenses inside `profile.json`.** One file fewer, but the profile describes the product, while lens
  config is the method's own state. Mixing them makes it harder for the earlier-checks rule (SPEC §6.3) to
  key on lens changes alone. This is §Q 1's alternative.

## 5. Tests and verification

- **Generation, as a table over profiles:** `init` then `show` matches today's `decide` for every profile
  in `tests/test_lenses.py`.
- **Migration round trip:** every combination of `overrides.add/remove/rules` and `customLenses` gives the
  same selection after `init --from-profile`.
- **`suggest`:** a profile change that turns a starter's rule on or off is listed with its reason, and an
  `on: false` lens is not re-offered.
- **`adopt`:** taken when untouched, refused when edited. The diff is shown for an edited lens.
- **Earlier checks (SPEC §6.3):** a change to `.agents/lenses.json` is judged by its version from before
  the change.
- **The upgrade skill:** a claims test pins the commands it names (E10).

## 6. Build steps

| # | Step | Estimate |
|---|---|---|
| 1 | `.agents/lenses.json`: format, parser and validator, `init` and `init --from-profile`, with `show`/`apply`/`check` reading it (the profile's keys still read when the file is missing) | 3 h |
| 2 | `lenses suggest` and `lenses adopt`, with provenance hashing | 2 h |
| 3 | The earlier-checks rule (SPEC §6.3) and the review loop key on the new file | 1 h |
| 4 | `/discipline:upgrade` step, bootstrap generating the file, `lenses new` writing to it | 1.5 h |
| 5 | Docs: SPEC §6.7 rewritten, README, CHANGELOG migration note, decision superseding `overrides.rules` | 1.5 h |

## Q. Questions for the user

1. **Where does the project's lens config live?** Options: (a) `.agents/lenses.json` *(recommended: the
   method's own state, beside the other `.agents/` handover files; the profile stays a description of the
   product)*, (b) inside `.agents/profile.json` under `lenses`, (c) `.claude/review/units.json`, beside the
   units (turned down: the move away from `.claude/`).
2. **Does the project own the checklists too, or only the rules?** Options: (a) rules and reasons are
   owned; checklists stay the plugin's plus the project's overlay, and `discipline lenses eject <lens>`
   copies one into `.agents/lenses/<lens>.md` when the project wants to own it *(recommended: overlays
   already cover most needs, and plugin checklist fixes keep flowing in)*, (b) every checklist is copied
   at `init`.
3. **Does `auto` autonomy apply lens suggestions unattended?** Options: (a) it may add a suggested lens,
   never remove one, each change recorded *(recommended: adding a review can't weaken a check)*, (b)
   suggestions always wait for a person.
4. **Release.** Options: (a) with harness-independence phase 1 in 0.9.0, so `overrides.rules` never ships
   *(recommended)*, (b) after it, in 0.10.0, with `overrides.rules` shipped and then migrated.

## Q-a. Answers

- Q1: (a) its own file under `.agents/`, beside the profile, not in `.claude/`. The maintainer prefers YAML
  for human readability, for this and the other human-edited configs, unless it has significant drawbacks:
  the format is open, pending the trade-off (no YAML parser in Python's standard library). 2026-12-30:
  YAML, `.agents/lenses.yaml`, read by the parser of docs/proposals/configs-in-yaml.md, which is built first.
- Q2: (a) the project owns rules and reasons. Checklists stay the plugin's (plus overlays) so they keep
  getting updates; the starters are templates, and a project edits a checklist after `lenses eject`.
- Q3: (a) under `auto`, add suggested lenses, never remove one, each change recorded.
- Q4: no intermediate releases: the next release is 0.9.0, whenever the work is where the maintainer wants
  it, with a migration path from earlier plugin versions. `overrides.rules` therefore never ships.
- Answered by maintainer, 2026-12-29.

## Built
