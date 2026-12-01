---
title: Defects nobody refuted are fixed; a verifier without a verdict is a flake to investigate
date: 2026-12-01
kind: product                # product | technical
decided-by: together         # agent | together | people
people: [maintainer]         # who decided (names or roles); empty when an agent decided alone
area: [review]               # one or two of the spec's areas, e.g. invoicing
spec: []                     # the docs/SPEC.md section(s)
tests: []                    # the tests that pin it
superseded-by:               # set later: the file of the decision that replaced it
---

## Trigger

docs/assumptions/general.md A1 (raised by the first self-review run): unverified questions were built
while unverified defects were left open. The maintainer answered (2026-12-01, "Other:"): "Defects should
be fixed, always, if we believe it is a defect. Flakes need to be investigated until they are not
flakey." The agent's reading below is recorded as decided together; the maintainer may correct it.

## Decision

- A defect a reviewer reported and no verifier refuted is fixed, including one whose verifier gave no
  verdict (it is no longer recorded open and deferred).
- A verifier that gives no verdict is a flake: the loop verifies again once; if it still gives none, the
  run reports it as a failure to investigate (in its result and the log), not as a quiet deferral.
- Unverified *questions* are unchanged: verified again next run before anything is built, since
  building one decides product behaviour.

## Alternatives turned down

- **Leave unverified defects open for the next run** (the behaviour built by the review): a defect
  believed real waits for a verifier's failure to clear.
- **Build unverified questions too:** a product choice no verifier checked against the spec.
