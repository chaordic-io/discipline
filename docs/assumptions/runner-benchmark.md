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

## Settled
