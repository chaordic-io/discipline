---
title: 'The benchmark''s pre-registration: a TOML subset read and written in bench/prereg.py, hashed as canonical JSON'
date: 2027-01-01
kind: technical              # product | technical
decided-by: agent            # agent | together | people
people: []                   # who decided (names or roles); empty when an agent decided alone
area: [bench]                # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: [bench/tests/test_prereg.py]  # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
from: runner-benchmark/05    # where it came from: docs/proposals/<name>.md, a task <proposal>/<NN>, an assumption <name>#aN; empty otherwise
---

## Trigger

Task runner-benchmark/05 (docs/proposals/runner-benchmark.md §3.6) names the file `bench/preregistration.toml`
and asks for its hash over a canonical form. `bench/` runs on Python 3.10 (CI's oldest), which has no
`tomllib` (3.11+), and the plugin and its tools take no dependencies.

## Decision

- `bench/prereg.py` reads and writes the subset of TOML the file needs: comments, `[table]` and `[a.b]`
  headers, bare and quoted keys, basic and literal one-line strings, integers, floats, booleans and arrays
  (over several lines). Inline tables, arrays of tables, dotted keys, dates and multi-line strings are
  refused with the line number, never guessed. Where Python has `tomllib`, the tests check the subset
  against it (every written file is read the same by both, and the committed file too).
- The hash is `sha256:` and the hex SHA-256 of the parsed values as JSON with sorted keys, no whitespace,
  UTF-8: comments, key order, quoting and spacing don't change it; any value does, types included (`7`
  and `7.0` differ).
- `bench.py review` refuses to run without a readable pre-registration and writes its hash into every
  results line; `bench.py report` reads only lines with its hash, at the commit it registers for their
  arm and on a registered case (while those are empty, any), and counts the rest by why, each other hash
  by how many lines carry it. The report's window, resamples, seed and level default to its `[analysis]`;
  a flag that differs is reported as a departure.

## Alternatives turned down

- **`tomllib` on 3.11+, with 3.10 unsupported for `bench/`:** splits the gate's Python floor for one file.
- **A JSON file instead of TOML:** no comments, and the brief names the file; JSON stays the canonical form.
- **Hashing the file's bytes:** a comment or re-indentation would change the hash and void collected data.
- **Checking the registered commit in `bench.py review` (refusing to run):** turned down for now: refusing
  at report time covers it without a second place to keep in step; the pilot runs on a draft anyway.
