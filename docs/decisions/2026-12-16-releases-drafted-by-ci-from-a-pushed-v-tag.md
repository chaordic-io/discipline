---
title: Releases drafted by CI from a pushed v* tag
date: 2026-12-16
kind: technical              # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [method]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [plugins/discipline/tests/test_plugin.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from:                        # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

The maintainer, after tagging 0.7.0 by hand and asking for release notes to paste: "Could we create a
release pipeline that automatically creates a release draft for a tag v*?"

## Decision

`.github/workflows/release.yml` runs on every pushed `v*` tag. It runs `.github/release.py <tag>`,
which refuses (exit 1, the reason in the log) unless the tag is `v<major>.<minor>.<patch>`, the
versioned files (`plugin.json`, `__init__.py`, both READMEs' uvx pins) carry that version, and
`CHANGELOG.md` has exactly one non-empty, dated `## <version> (YYYY-MM-DD)` section. Then it creates a
**draft** release titled with the tag whose notes are that CHANGELOG section without its heading (`gh release create --draft --verify-tag`). The
maintainer reviews and publishes the draft; nothing publishes automatically, as the maintainer pushes
(`.agents/WORKING.md`). Only that job gets `contents: write`. The script is standard library only and
compiled by `make lint`.

## Alternatives turned down

- A third-party release action (softprops/action-gh-release and the like): a new dependency with write
  access (E6), when the runner's `gh` does the same.
- Publishing the release directly: publishing is outward-facing and the maintainer's call.
- Generated notes (`--generate-notes`, from commits): the CHANGELOG is the release notes users read,
  with its migration steps; commit lists would duplicate it less clearly.
- Running the gate in the release job: the tagged commit was already gated when `main` was pushed, and
  `check.yml` (on every push, tags included) gates the tag again; a third run cost about 4 minutes for
  nothing. The draft may appear before or despite a red check; the maintainer sees it before
  publishing. (Built first, removed the same day at the maintainer's question.)
- Checking the versions only in the gate: the gate runs between releases, when the CHANGELOG heading is
  rightly "unreleased"; the tag is the moment they must agree.

## Conventions taken during the build

- The draft's title is the tag (`v0.7.1`).
