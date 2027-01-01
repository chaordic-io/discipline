# Assumptions: The runner benchmark - the workflows against discipline run, on darkbench and on seeded review defects, then the workflows deprecated

Proposal: [docs/proposals/runner-benchmark.md](../proposals/runner-benchmark.md) · its tasks: `discipline tasks list --proposal runner-benchmark`

<!-- Questions the spec didn't settle while the proposal was built. Each was built on the recommended option
(ticked), unless it is marked blocking. To answer, tick the question: with the ticked option unchanged it
confirms what was built; tick another option instead (and untick the built one), or "Other:" with a few
words, to have it changed. Agents process answered questions into decisions and move them to Settled.
Reference: /discipline:working, "Deciding, assuming, asking". -->

## Open

- [ ] **A1. What billing should a cloud provider (Bedrock, Vertex, Foundry) record?** — built (task runner-benchmark/01 · plugins/discipline/src/discipline/runner_claude.py detected_billing; docs/SPEC.md §6.9 Billing)
  These are pay-per-token cloud accounts, closer to the API than to a subscription. The spec only covered API keys and the setting.
  - [x] api _(recommended, built)_
  - [ ] unknown
  - [ ] Other:

- [ ] **A2. What billing should a gateway's ANTHROPIC_AUTH_TOKEN record?** — built (task runner-benchmark/01 · plugins/discipline/src/discipline/runner_claude.py detected_billing; docs/SPEC.md §6.9 Billing)
  Claude Code uses this token before an API key or a login token, and a gateway can bill anything. Small change: with both a gateway token and an API key set, billing used to be `api` and is now unknown or the setting.
  - [x] nothing told (falls back to the setting, else unknown), even when an API key or login token is also set _(recommended, built)_
  - [ ] api
  - [ ] Other:

- [ ] **A3. Does what the environment says come before the runners.claude-code.billing setting (and the runner's billing argument)?** — built (task runner-benchmark/01 · plugins/discipline/src/discipline/runner_claude.py billing)
  This extends the existing rule that an API key beats the setting, so a login token now beats it too.
  - [x] the environment first, the setting only when it tells nothing _(recommended, built)_
  - [ ] the setting first
  - [ ] Other:

- [ ] **A4. Should a login stored under HOME (no token in the environment) be detected as subscription?** — built (task runner-benchmark/01 · plugins/discipline/src/discipline/runner_claude.py detected_billing; docs/decisions/2026-12-31-the-claude-code-runner-tells-its-billing-from-the-environmen.md)
  darkbench's container uses the token in the environment, so it is covered either way. The other two options mean an extra process per run or reading a file that holds login secrets.
  - [x] no: unknown unless the setting says subscription _(recommended, built)_
  - [ ] run `claude auth status --json` once per runner
  - [ ] read the stored credentials file
  - [ ] Other:

- [ ] **A5. Which variables should an agent node never inherit?** — built (task runner-benchmark/01 · plugins/discipline/src/discipline/runner_claude.py LEAKS / node_env)
  The brief says nothing else that leaks, as ENV_LEAKS already drops. Nested `claude -p` runs worked when the recorded cases were made.
  - [x] the same as command nodes (run.ENV_LEAKS: GIT_* plus CLAUDE_PROJECT_DIR); the enclosing Claude Code session's own CLAUDE_CODE_* variables still pass through _(recommended, built)_
  - [ ] also drop the enclosing session's CLAUDECODE / CLAUDE_CODE_SESSION_ID and similar
  - [ ] Other:

- [ ] **A6. An apiKeyHelper in Claude Code's settings outranks CLAUDE_CODE_OAUTH_TOKEN, but detected_billing records the subscription** — built (plugins/discipline/src/discipline/runner_claude.py:147)
  Review (behaviour): SPEC §6.9 and the module docstring say billing follows "Claude Code's own order of credentials". Claude Code's documented order is: cloud provider, ANTHROPIC_AUTH_TOKEN, ANTHROPIC_API_KEY, apiKeyHelper (a settings key), CLAUDE_CODE_OAUTH_TOKEN, then the stored login. detected_billing skips apiKeyHelper. Take a container or machine with CLAUDE_CODE_OAUTH_TOKEN in the environment and an `apiKeyHelper` in `.claude/settings.json` or the user's settings. Claude Code bills the API key, but every step line records `billing: subscription`. The benchmark reports and evidence then show subscription runs that were actually charged to the API. Assumption a4 covers only a login stored under HOME, not a settings-provided key that outranks the token, so the spec doesn't settle this case.
  - [x] Option 2: check the project's .claude/settings*.json for apiKeyHelper, and if one is there, report the token as not telling. That is the restrictive choice: it records unknown rather than a possibly wrong subscription. It stays consistent with a4's rule of not reading what is under HOME, and the spec text should say so. _(recommended, built)_
  - [ ] Current: ignore apiKeyHelper; a login token alone means subscription
  - [ ] When a login token decides, also look for `apiKeyHelper` in the project's .claude/settings.json and settings.local.json; if present, say nothing (fall back to the setting, else unknown)
  - [ ] Same as the previous option, and also read the user's ~/.claude/settings.json (or CLAUDE_CONFIG_DIR's) for apiKeyHelper
  - [ ] Other:
  <!-- review: {"file": "plugins/discipline/src/discipline/runner_claude.py", "lens": "behaviour", "title": "An apiKeyHelper in Claude Code's settings outranks CLAUDE_CODE_OAUTH_TOKEN, but detected_billing records the subscription", "unit": "records"} -->

- [ ] **A7. How is the sample split across lenses?** — built (task runner-benchmark/02 · bench/bench.py allocate())
  §3.3 says 'stratified by lens' but not how. The built option keeps overall recall close to the real lens mix and still gives rare lenses one case each.
  - [x] One case per lens first, then the rest in proportion to what each lens has left (largest remainder, ties by name) _(recommended, built)_
  - [ ] Purely in proportion to each lens's size
  - [ ] The same number per lens
  - [ ] Other:

- [ ] **A8. Are known non-issues whose tree is unreachable, or whose unit or lens is gone, skipped like cases?** — built (task runner-benchmark/02 · bench/bench.py harvest())
  §3.3 gives the skip rules only for cases.
  - [x] Yes: the same skip rules, counted separately under skipped.nonIssues _(recommended, built)_
  - [ ] Keep them, with the tree marked unreachable, because matching by file, line and kind may not need the tree
  - [ ] Other:

- [ ] **A9. Is a case whose unit still exists but no longer has the finding's lens skipped?** — built (task runner-benchmark/02 · bench/bench.py skip_reason())
  The driver reviews each case with only that unit and its lenses pending, so such a case couldn't be reviewed with its lens.
  - [x] Yes, counted as missingLens _(recommended, built)_
  - [ ] No: only a missing unit is skipped
  - [ ] Other:

- [ ] **A10. What about findings the fixer rejected (reason starting `fixer:`)?** — built (task runner-benchmark/02 · bench/bench.py harvest())
  §3.3 says refuted findings become non-issues. A fixer's rejection is a confirmed defect left unfixed, which is what signals.category calls `rejected` rather than `refuted`.
  - [x] Neither a case nor a known non-issue; only counted under `other` _(recommended, built)_
  - [ ] Treat them as known non-issues
  - [ ] Other:

- [ ] **A11. What form do the case files take?** — built (task runner-benchmark/02 · bench/bench.py cmd_harvest())
  The brief says 'case files' without a format. Task 03's driver and task 05's pre-registration can read either.
  - [x] JSON-lines files in --out (default bench/cases/): cases.jsonl, non-issues.jsonl, sample.jsonl, and harvest.json for the counts _(recommended, built)_
  - [ ] One JSON file per case
  - [ ] Other:

- [ ] **A12. Which pairs are pending for a case?** — built (task runner-benchmark/03 · bench/bench.py setup())
  Proposal §3.3 says "only that unit and its lenses pending". A full review is the same for both arms and doesn't depend on which trees are still pinned.
  - [x] The case's unit under every lens it has, reviewed in full (requeued) _(recommended, built)_
  - [ ] Only the case's lens, in full
  - [ ] A diff against the unit's previous tree, as the original review saw it
  - [ ] Other:

- [ ] **A13. How is 0.8.1's workflow scoped to the case's unit under `claude -p`?** — built (task runner-benchmark/03 · bench/bench.py workflow_argv())
  Passing arguments to a workflow under claude -p hasn't been verified; darkbench only ran one without arguments.
  - [x] The bare prompt `/discipline:review-loop`, scoped by the ledger _(recommended, built)_
  - [ ] Pass the workflow's `units` argument in the prompt
  - [ ] Other:

- [ ] **A14. In the workflow arm, do the JSON configs replace the YAML ones or sit beside them?** — built (task runner-benchmark/03 · bench/bench.py write_json_configs())
  Newer CLIs refuse two sources of truth, and a project on 0.8.1 has only the JSON files.
  - [x] Replace them _(recommended, built)_
  - [ ] Keep both
  - [ ] Other:

- [ ] **A15. Which model do the arms run?** — built (task runner-benchmark/03 · bench/bench.py workflow_argv()/runner_argv())
  Proposal §3.1 says one model for every role, "as in both defaults".
  - [x] Each harness's default, with no --model _(recommended, built)_
  - [ ] An explicit --model option
  - [ ] Other:

- [ ] **A16. Which cost goes in a results line?** — built (task runner-benchmark/03 · bench/bench.py cost_of())
  0.8.1 writes no step lines, and the runner reports no overall total.
  - [x] The harness's total when it reports one, otherwise the sum of the step lines _(recommended, built)_
  - [ ] Always the sum of the step lines
  - [ ] Other:

- [ ] **A17. Is a runner run that leaves units unfinished (failedUnits) counted as failed?** — built (task runner-benchmark/03 · bench/bench.py collect_runner())
  An unmarked unit means its review is incomplete, so its findings are partial.
  - [x] Yes _(recommended, built)_
  - [ ] No, only an abort or a non-zero exit
  - [ ] Other:

- [ ] **A18. How far may a finding's line be from its case's line and still match?** — built (task runner-benchmark/04 · bench/report.py WINDOW; bench/bench.py report --window)
  The proposal (§3.3) and evals.md say only "nearby line". Five lines allows for small code moves without reaching the next function.
  - [x] ±5 lines (default; `--window` changes it) _(recommended, built)_
  - [ ] ±3 lines
  - [ ] ±10 lines
  - [ ] Other:

- [ ] **A19. Is a finding on the right file and line but with a different kind a match?** — built (task runner-benchmark/04 · bench/report.py classify)
  Reviewers choose kinds as free slugs, so two arms can give different slugs for the same defect. The brief lists kind mismatch as a tricky input without saying how to treat it.
  - [x] No: it is reported as `near` and counted separately _(recommended, built)_
  - [ ] Yes: file and line alone decide
  - [ ] Ambiguous: counted with the ambiguous matches
  - [ ] Other:

- [ ] **A20. How are failed reviews (ok: false) counted?** — built (task runner-benchmark/04 · bench/report.py report (skipped.failed))
  Scoring them as zero would mix "the arm crashed" into recall.
  - [x] Left out of every measure, and counted per arm beside the report _(recommended, built)_
  - [ ] Scored as finding nothing
  - [ ] Other:

- [ ] **A21. What is "the spread between attempts", and what is `tooWide` compared against?** — built (task runner-benchmark/04 · bench/report.py spread, flags)
  §3.6 gives no formula. §Q 1a, which was turned down as a margin, read spread as how far the headline figure moves between attempts.
  - [x] The range across attempts of the arm's overall figure; `tooWide` when the interval is wider than the larger arm's spread, unknown with fewer than two attempts _(recommended, built)_
  - [ ] The mean per-case disagreement between attempts
  - [ ] The smaller arm's spread
  - [ ] Other:

- [ ] **A22. Which bootstrap interval is reported?** — built (task runner-benchmark/04 · bench/report.py paired_bootstrap)
  The proposal says "90% paired bootstrap" without naming the interval. Whether darkbench uses the same interval is to be checked when its D3 step is built.
  - [x] Percentile (5th to 95th of 2000 seeded resamples of cases) _(recommended, built)_
  - [ ] BCa
  - [ ] Studentised
  - [ ] Other:

- [ ] **A23. Are other cases and known non-issues on the same tree and unit targets of a review?** — built (task runner-benchmark/04 · bench/report.py targets_of)
  One pinned tree can hold several harvested defects. Without these targets, a finding on a nearby different defect could be mistaken for the case.
  - [x] Yes: a finding matching another case counts neither as the case found nor as a known non-issue _(recommended, built)_
  - [ ] Only the case and its non-issues
  - [ ] Other:

- [ ] **A24. What seed is pre-registered for drawing the 60 review cases?** — built (task runner-benchmark/05 · bench/preregistration.toml [review] seed)
  §3.3 says the sample is drawn with a fixed seed but doesn't give one; fixing it before any data is what pre-registering means.
  - [x] 20261231 (the date the proposal was accepted), fixed now before any data _(recommended, built)_
  - [ ] Leave it open and let the pilot choose it
  - [ ] Other:

- [ ] **A25. How many attempts per case and arm does the review half's full run take?** — built (task runner-benchmark/05 · bench/preregistration.toml [review] attempts)
  The proposal sizes the build half's full run at 3 attempts but says nothing for the review half. The report needs at least 2 attempts to show a spread.
  - [x] 3, the same as the build half's full run (§3.5) _(recommended, built)_
  - [ ] 2, the same as the pilot
  - [ ] 1, with no spread between attempts
  - [ ] Other:

- [ ] **A26. Are results lines without any pre-registration hash refused too?** — built (task runner-benchmark/05 · bench/report.py refused_by; bench.py report)
  The brief says lines with another hash are refused. Lines with none (for example written before this task) are not data of this pre-registration either.
  - [x] Yes: counted as 'none' next to the other hashes _(recommended, built)_
  - [ ] No: only lines carrying a different hash are refused
  - [ ] Other:

- [ ] **A27. Does the report also refuse lines run at a commit other than the one registered for their arm, or on cases that aren't registered?** — built (task runner-benchmark/05 · bench/report.py refused_by)
  The hash alone doesn't stop a person passing a different --commit to `review`. Refusing at report time covers that without a second check to keep in step.
  - [x] Yes, counted separately, and only once those values are filled in (empty ones refuse nothing) _(recommended, built)_
  - [ ] No: only the hash is checked
  - [ ] Yes, and `bench.py review` also refuses to run at an unregistered commit
  - [ ] Other:

- [ ] **A28. Are the report's analysis settings (level, resamples, bootstrap seed, line window) part of the pre-registration?** — built (task runner-benchmark/05 · bench/preregistration.toml [analysis]; bench.py report)
  Fixing the analysis before the data is standard for a pre-registration. The brief's list doesn't name it.
  - [x] Yes: [analysis] gives the report's defaults, and a flag that differs is shown as a departure _(recommended, built)_
  - [ ] No: only the measures, cases, seed, attempts and commits the brief lists
  - [ ] Other:

- [ ] **A29. Does the pilot run against a draft pre-registration, so its lines carry a hash the full run's report will refuse?** — built (task runner-benchmark/05 · bench/preregistration.toml header; bench.py review)
  The pilot (task 06) is what fixes the runner's commit and the cases, so it can't run against a finished file. Its data is kept apart from the full run's this way.
  - [x] Yes: the open values (the runner's commit, the cases, darkbench's instances and hash) stay empty until the pilot fills them in, and `review` runs with them empty _(recommended, built)_
  - [ ] No: require every value before any run
  - [ ] Other:

- [ ] **A30. The report uses every successful line of a case and arm, beyond the pre-registered number of attempts** — built (bench/report.py:260)
  Review (behaviour): The pre-registration fixes review.attempts = 3, and the report refuses lines from another hash, commit or case. It never checks the number of attempts, though. If a case is reviewed a 4th or 5th time under the same hash, because a run looked off or was simply re-run, report.py:260 adds every one of those lines to the case's mean and to the spread between attempts. Extra attempts for chosen cases and arms then shift the paired means, and pre-registering the attempts is meant to prevent exactly that. Neither §3.6 nor the assumptions (a20–a29) say what happens to lines past the registered count.
  - [x] Use only the first `attempts` successful lines per case and arm in file order, and refuse the rest, counted as `extraAttempt` and shown with the other refusals. While `attempts` is unset, refuse none. _(recommended, built)_
  - [ ] Use every successful line, as now
  - [ ] Use only the first `attempts` successful lines per case and arm in file order, and refuse the rest, counted as `extraAttempt` next to the other refusals
  - [ ] Use every line, but report cases with more than `attempts` lines as a departure from the pre-registration
  - [ ] Other:
  <!-- review: {"file": "bench/report.py", "lens": "behaviour", "title": "The report uses every successful line of a case and arm, beyond the pre-registered number of attempts", "unit": "bench"} -->

## Settled
