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

## Settled
