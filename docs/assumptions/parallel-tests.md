# Assumptions: Parallel tests - this repository's gate runs its test modules in parallel processes

Proposal: [docs/proposals/parallel-tests.md](../proposals/parallel-tests.md) · its tasks: `discipline tasks list --proposal parallel-tests`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. How is each module started?** — built (task parallel-tests/01 · .github/run_tests.py run(); docs/decisions/2027-01-01-the-parallel-test-runner-runs-each-module-as-a-one-module-di.md)
  The brief says `python -m unittest <module>` 'from its folder'. The proposal says the working directory should be the one make test uses today, and only the one-module discover gives exactly that.
  - [x] `python -m unittest discover -s <folder> -p <module>.py` from the folder's parent (same working directory, sys.path and module name as make test's discover) _(recommended, built)_
  - [ ] `python -m unittest <module>` from the tests folder
  - [ ] `python -m unittest tests.<module>` from the plugin folder (as affected.py does)
  - [ ] Other:

- [ ] **A2. Does a test_*.py module with no tests fail the run?** — built (task parallel-tests/01 · .github/run_tests.py main() `empty`)
  Keeps the parallel result the same as the serial discover.
  - [x] No: it passes when it loads none and runs none (Python 3.12+ exits 5 there) _(recommended, built)_
  - [ ] Yes: exit 5 counts as a failure
  - [ ] Other:

- [ ] **A3. What does the script accept on its command line, and how does a partial run treat the durations file?** — built (task parallel-tests/01 · .github/run_tests.py main(), save_durations())
  Lets affected.py pass its chosen modules in step 2, and lets the tests use a temporary durations file.
  - [x] Optional positional folders or test files (default: the two test folders) and `--durations FILE`; a partial run keeps the other modules' durations _(recommended, built)_
  - [ ] No positional arguments; every run rewrites the whole file
  - [ ] Other:

- [ ] **A4. Should the affected gate run bench/'s tests in the same run_tests.py run as the plugin's, or in a second run after them?** — built (task parallel-tests/02 · .github/affected.py command()/main())
  §3.2 only says the chosen modules (and bench/'s) go to run_tests.py. One run is faster, and a failure no longer stops the other suite from running.
  - [x] One run_tests.py run with both (paths plus bench/tests) _(recommended, built)_
  - [ ] Two runs, the plugin's then bench/'s, as before
  - [ ] Other:

- [ ] **A5. Does a change to .github/run_tests.py run the full gate in the affected gate?** — built (task parallel-tests/02 · .github/affected.py FULL)
  make test is now that script, so a change to it should check the whole suite through the changed runner.
  - [x] Yes: it is added to FULL, the gate's own definition _(recommended, built)_
  - [ ] No: it falls back to test_plugin, like any other file
  - [ ] Other:

- [ ] **A6. Does make test pass -j explicitly?** — built (task parallel-tests/02 · Makefile test target)
  §Q-a 1 settles min(cores, 8), and the script already defaults to it; a second copy in the Makefile could drift from it.
  - [x] No: it uses run_tests.py's default, min(cores, 8) _(recommended, built)_
  - [ ] Make passes -j $(nproc capped at 8)
  - [ ] Other:

- [ ] **A7. Task parallel-tests/02 could not be finished inside its paths: the build loop widened them by plugins/discipline/tests/test_plugin.py. Does the widening stand?** — built (task parallel-tests/02 · plugins/discipline/tests/test_plugin.py)
  Why: plugins/discipline/tests/test_plugin.py: The task's Tests section asks for a test of affected.py's change. affected.py's existing tests are AffectedGateScriptTest in this file: it needs a test that command() gives one run_tests.py command (plugin module paths, plus bench/tests when bench is true), and `.github/run_tests.py` added to the full-gate files in test_the_gates_definition_and_the_entry_points_run_the_full_gate.
  - [x] Confirmed: the task needed these paths, and the widening stands _(recommended, built)_
  - [ ] It should have been a task of its own
  - [ ] Other:

## Settled
