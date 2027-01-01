# Assumptions: Parallel tests - this repository's gate runs its test modules in parallel processes

Proposal: [docs/proposals/parallel-tests.md](../proposals/parallel-tests.md) · its tasks: `discipline tasks list --proposal parallel-tests`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

## Settled

- A1. How is each module started? → `python -m unittest discover -s <folder> -p <module>.py` from the folder's parent (same working directory, sys.path and module name as make test's discover) (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/01)
- A2. Does a test_*.py module with no tests fail the run? → No: it passes when it loads none and runs none (Python 3.12+ exits 5 there) (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/01)
- A3. What does the script accept on its command line, and how does a partial run treat the durations file? → Optional positional folders or test files (default: the two test folders) and `--durations FILE`; a partial run keeps the other modules' durations (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/01)
- A4. Should the affected gate run bench/'s tests in the same run_tests.py run as the plugin's, or in a second run after them? → One run_tests.py run with both (paths plus bench/tests) (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/02)
- A5. Does a change to .github/run_tests.py run the full gate in the affected gate? → Yes: it is added to FULL, the gate's own definition (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/02)
- A6. Does make test pass -j explicitly? → No: it uses run_tests.py's default, min(cores, 8) (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/02)
- A7. Task parallel-tests/02 could not be finished inside its paths: the build loop widened them by plugins/discipline/tests/test_plugin.py. Does the widening stand? → Confirmed: the task needed these paths, and the widening stands (Wille Faler, 2027-01-01) → docs/decisions/2027-01-01-the-maintainer-confirms-the-parallel-tests-assumptions-as-bu.md (task parallel-tests/02)
