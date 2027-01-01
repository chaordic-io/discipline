"""The Claude Code adapter of the DAG runner (docs/proposals/dag-runner.md §2 "Claude Code headless", §3.3
"The Claude Code adapter", "Permissions"; docs/SPEC.md §6.9): the runner `claude-code`, which has `claude
-p` answer one role's prompt. discipline calls no model API and runs no tool loop (docs/SPEC.md §6.8): it
starts `claude` through its command line, watches it (`runners.supervise`) and reads the one JSON object it
prints.

- **The command line** (`command`): `claude -p --output-format json [--json-schema <schema>] [--agent
  <the role's agent>] --plugin-dir <this plugin> [--model M] [--resume <session>]
  --dangerously-skip-permissions`, run in the node's directory, the prompt on standard input (never in an
  argument). Read-only roles (`READ_ONLY_ROLES`) run as `discipline:review-reader` and add
  `--disallowedTools Edit Write MultiEdit NotebookEdit`; the writing roles get the agent the workflows
  give them today (`WRITING_ROLES`; none: no `--agent`). A role in neither is refused. The plugin is
  `plugin_folder()`: `plugin.root()` (`DISCIPLINE_PLUGIN_ROOT`, the checkout, the wheel's bundled files),
  and a folder Claude Code can't load as a plugin (no `.claude-plugin/plugin.json` or `hooks/`) ends the
  attempt as an `error` naming it, before claude starts.
- **Reading the output** (`read_output`): `structured_output` is the answer (else `result` is parsed as
  text); `is_error` or an `error_*` subtype is a failure the harness reports; `error_max_budget_usd` is the
  `budget` limit; `permission_denials` are the denials, each its tool and input; `session_id` is the
  session a nudge resumes (`--resume`); `total_cost_usd`, `usage` and `modelUsage` give the cost, the
  tokens and the model. `runners.classify` decides the ending, as for every adapter.
- **The environment** (`node_env`): each `claude -p` gets the environment it runs with (this process's,
  or the one given) less `LEAKS`, the variables that would point it at another checkout (the GIT_* a
  hook exports, `CLAUDE_PROJECT_DIR`; `run.ENV_LEAKS`). Everything else reaches every node: the login
  (`CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`, or the credentials under `HOME` or
  `CLAUDE_CONFIG_DIR`), `HOME` wherever it is, the API key. No TTY is needed: standard input, output and
  error are pipes and each attempt runs in a session of its own (`runners.supervise`).
- **Billing** (`billing`, `detected_billing`): what the environment says Claude Code bills to, in Claude
  Code's own order of credentials: `api` for a cloud provider (`CLAUDE_CODE_USE_BEDROCK`, `_VERTEX`,
  `_FOUNDRY`); nothing told for a gateway's `ANTHROPIC_AUTH_TOKEN`; `api` for `ANTHROPIC_API_KEY`;
  `subscription` for a login token (`CLAUDE_CODE_OAUTH_TOKEN`), unless the project's `.claude/settings.json`
  or `settings.local.json` sets an `apiKeyHelper`, which Claude Code takes before the token: then nothing is
  told (the user's own settings under `HOME` aren't read). When the environment doesn't tell (a gateway, a
  helper, or a login stored under `HOME`, which discipline doesn't read), the runner's `billing` setting
  (`runners.claude-code.billing` in the project settings), else `unknown`. The cost is `total_cost_usd`
  whatever the billing: the API list-price equivalent, not what a subscription is charged.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from . import config, plugin, runners, worktrees
from .runners import Attempt, Capabilities, Limits, RunnerError, register, usage

NAME = "claude-code"
EXECUTABLE = "claude"
READER = "discipline:review-reader"
BUILDER = "discipline:builder"
# The roles' agents, as workflows/build-loop.js and review-loop.js give them (`agentType`); None: no
# `--agent`. `answers` is the build loop's step that processes answered assumptions.
WRITING_ROLES: dict[str, str | None] = {
    "builder": BUILDER, "repairer": BUILDER, "batch-repairer": BUILDER, "slicer": BUILDER,
    "fixer": None, "answers": None,
}
READ_ONLY_ROLES = runners.READ_ONLY_ROLES
DISALLOWED = ("Edit", "Write", "MultiEdit", "NotebookEdit")
API_KEY_ENV = "ANTHROPIC_API_KEY"
GATEWAY_ENV = "ANTHROPIC_AUTH_TOKEN"   # a gateway's bearer token: what it bills to can't be told
LOGIN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"  # `claude setup-token`'s long-lived login token: the subscription
CLOUD_ENV = ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")
FALSE_WORDS = ("", "0", "false", "no", "off")
# What a node's claude never inherits: it would point it at another checkout (the same tuple as run.ENV_LEAKS).
LEAKS = worktrees.ENV_LEAKS
# Claude Code's settings files in a project; an `apiKeyHelper` in one outranks the login token.
CLAUDE_SETTINGS = (Path(".claude") / "settings.json", Path(".claude") / "settings.local.json")
HELPER_KEY = "apiKeyHelper"
BUDGET_SUBTYPE = "error_max_budget_usd"


def plugin_folder(env: dict | None = None, folder: Path | str | None = None) -> Path:
    """The plugin `--plugin-dir` loads: `folder` when given, else `plugin.root()` (`DISCIPLINE_PLUGIN_ROOT`
    in `env`, the checkout, the wheel's bundled files). Raises RunnerError naming the folder when it isn't
    a plugin Claude Code can load (no `.claude-plugin/plugin.json` or no `hooks/`), so a node never runs
    without the role's agent and the plugin's guard hooks."""
    try:
        found = Path(folder) if folder is not None else plugin.root(env)
    except FileNotFoundError as e:
        raise RunnerError(f"{e}: set DISCIPLINE_PLUGIN_ROOT to the discipline plugin's folder") from e
    missing = [part for part in (".claude-plugin/plugin.json", "hooks") if not (found / part).exists()]
    if missing:
        raise RunnerError(f"{found} is not a plugin Claude Code can load (no {' or '.join(missing)}): set "
                          f"DISCIPLINE_PLUGIN_ROOT to the discipline plugin's folder (the one with "
                          f".claude-plugin/plugin.json and hooks/)")
    return found


def __getattr__(name: str) -> Path:
    """`PLUGIN_DIR`: the default plugin (`plugin_folder()`), worked out when read, not at import."""
    if name == "PLUGIN_DIR":
        return plugin_folder()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def agent_for(role: str) -> tuple[str | None, bool]:
    """The agent `role` runs as and whether it is read-only. Raises RunnerError for a role neither loop has."""
    if role in READ_ONLY_ROLES:
        return READER, True
    if role in WRITING_ROLES:
        return WRITING_ROLES[role], False
    known = ", ".join(sorted((*READ_ONLY_ROLES, *WRITING_ROLES)))
    raise RunnerError(f"the {NAME} runner has no agent for the role {role!r} (known: {known})")


def command(role: str, schema: dict | None, model: str | None = None, session: str | None = None,
            executable: str = EXECUTABLE, plugin_dir: Path | str | None = None) -> list[str]:
    """The command line for one attempt of `role` (module docstring); the prompt goes on standard input.
    `plugin_dir` is the folder `--plugin-dir` loads (default `plugin_folder()`). `--disallowedTools` comes
    last, as it takes every argument after it."""
    agent, read_only = agent_for(role)
    folder = plugin_dir if plugin_dir is not None else plugin_folder()
    argv = [executable, "-p", "--output-format", "json"]
    if schema is not None:
        argv += ["--json-schema", json.dumps(schema, separators=(",", ":"), sort_keys=True)]
    if agent:
        argv += ["--agent", agent]
    argv += ["--plugin-dir", str(folder)]
    if model:
        argv += ["--model", model]
    if session:
        argv += ["--resume", session]
    argv.append("--dangerously-skip-permissions")
    if read_only:
        argv += ["--disallowedTools", *DISALLOWED]
    return argv


def setting_billing(root: Path | str | None) -> str | None:
    """`runners.claude-code.billing` in the project settings under `root`, when it is one of
    `runners.BILLING`; None when there is none or the settings can't be read."""
    try:
        settings = config.load("project", root=root, default={}, validate=False)
    except (ValueError, OSError):  # config.ConfigError is a ValueError: an unreadable file is no setting
        return None
    entry = (settings.get("runners") or {}).get(NAME) if isinstance(settings, dict) and isinstance(settings.get("runners"), dict) else None
    value = entry.get("billing") if isinstance(entry, dict) else None
    return value if value in runners.BILLING else None


def node_env(env: dict) -> dict:
    """The environment a node's `claude -p` runs with: `env` less `LEAKS` (module docstring)."""
    return {k: v for k, v in env.items() if k not in LEAKS}


def _on(value) -> bool:
    return isinstance(value, str) and value.strip().lower() not in FALSE_WORDS


def has_key_helper(root: Path | str | None) -> bool:
    """Whether the project's Claude Code settings under `root` (`CLAUDE_SETTINGS`) set an `apiKeyHelper`.
    False without a root; a file that is missing or isn't a JSON object sets nothing."""
    if root is None:
        return False
    for name in CLAUDE_SETTINGS:
        try:
            data = json.loads((Path(root) / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):  # a missing or unreadable file sets no helper
            continue
        if isinstance(data, dict) and data.get(HELPER_KEY):
            return True
    return False


def detected_billing(env: dict, root: Path | str | None = None) -> str | None:
    """What `env` says Claude Code bills to, in its order of credentials (module docstring): `api`,
    `subscription`, or None when it doesn't tell. `root` is the project whose `.claude/settings*.json` may
    set an `apiKeyHelper`, which outranks the login token."""
    if any(_on(env.get(name)) for name in CLOUD_ENV):
        return "api"
    if env.get(GATEWAY_ENV):
        return None
    if env.get(API_KEY_ENV):
        return "api"
    if env.get(LOGIN_ENV):
        return None if has_key_helper(root) else "subscription"
    return None


def billing(env: dict, setting: str | None, root: Path | str | None = None) -> str:
    """What the environment says (`detected_billing`, with the project at `root`), else the setting, else
    `unknown`."""
    found = detected_billing(env, root)
    if found:
        return found
    return setting if setting in runners.BILLING else "unknown"


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _number(value) -> float | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def tokens(u) -> tuple[int | None, int | None, int | None]:
    """(input, output, cache) from claude's `usage`: cache is cache creation plus cache reads; None for what
    it doesn't report."""
    if not isinstance(u, dict):
        return None, None, None
    created, read = _int(u.get("cache_creation_input_tokens")), _int(u.get("cache_read_input_tokens"))
    cache = None if created is None and read is None else (created or 0) + (read or 0)
    return _int(u.get("input_tokens")), _int(u.get("output_tokens")), cache


def model_of(model_usage) -> str | None:
    """The model that did the work, from `modelUsage`: the one that cost the most (the first of equals);
    None when there is none."""
    if not isinstance(model_usage, dict) or not model_usage:
        return None
    best, cost = None, -1.0
    for name, entry in model_usage.items():
        c = _number(entry.get("costUSD")) if isinstance(entry, dict) else None
        if (c or 0.0) > cost:
            best, cost = name, c or 0.0
    return best


def parse_output(stdout: str) -> dict | None:
    """The result object claude printed: the whole output as one JSON object, else the last line that is a
    `type: result` object; None when there is none."""
    text = stdout.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("type") == "result":
            return data
    return None


def _tail(text: str, size: int = 400) -> str:
    text = " ".join(text.split())
    return text if len(text) <= size else "..." + text[-size:]


def read_output(stdout: str, stderr: str = "", limit: str | None = None, seconds: float | None = None,
                billed: str = "unknown", events: list | None = None) -> Attempt:
    """One attempt as `runners.classify` reads it, from what `claude -p --output-format json` printed (module
    docstring). `limit` is the supervisor's (idle, ceiling); `seconds` how long it ran."""
    data = parse_output(stdout)
    att = Attempt(limit=limit, events=list(events or []))
    if data is None:
        att.usage = usage(seconds, billing=billed)
        if limit is None:
            att.error = "claude printed no JSON result" + (f": {_tail(stderr)}" if stderr.strip() else "")
        return att
    inp, out, cache = tokens(data.get("usage"))
    att.usage = usage(seconds, inp, out, cache, _number(data.get("total_cost_usd")),
                      model_of(data.get("modelUsage")), billed)
    session = data.get("session_id")
    att.session = session if isinstance(session, str) and session else None
    subtype = data.get("subtype") if isinstance(data.get("subtype"), str) else ""
    if att.limit is None and (subtype == BUDGET_SUBTYPE or data.get("terminal_reason") == "budget_exhausted"):
        att.limit = "budget"
    denials = data.get("permission_denials")
    if isinstance(denials, list):
        att.denied = [{"tool": d.get("tool_name", "?"), "input": d.get("tool_input")}
                      for d in denials if isinstance(d, dict)]
    if data.get("structured_output") is not None:
        att.answer = data["structured_output"]
    result = data.get("result")
    att.text = result if isinstance(result, str) else ""
    if data.get("is_error") is True or subtype.startswith("error"):
        errors = data.get("errors")
        detail = att.text or ("; ".join(str(e) for e in errors) if isinstance(errors, list) and errors else "")
        reason = data.get("terminal_reason") if isinstance(data.get("terminal_reason"), str) else ""
        what = ", ".join(w for w in (subtype if subtype.startswith("error") else "", reason) if w) or "is_error"
        att.error = f"claude reported an error ({what})" + (f": {_tail(detail)}" if detail else "")
    return att


@register
class ClaudeCodeRunner(runners.Runner):
    """`claude -p` as a runner (module docstring). `executable` is the `claude` to run (looked up on the
    environment's PATH), `billing` overrides the setting, `env` the environment it runs with (default:
    this process's; less `LEAKS`, `node_env`), `plugin_dir` the plugin it loads (default: `plugin_folder()`; checked before each
    attempt), `root` where the project settings are read (default: the node's directory). `calls` records each command line it ran."""
    name = NAME
    capabilities = Capabilities(schema=True, read_only=True, resume=True, tokens=True, cost=True)

    def __init__(self, executable: str = EXECUTABLE, billing: str | None = None, env: dict | None = None,
                 plugin_dir: Path | str | None = None, root: Path | str | None = None):
        if billing is not None and billing not in runners.BILLING:
            raise RunnerError(f"billing must be one of {', '.join(runners.BILLING)}, not {billing!r}")
        self.executable, self.billing, self.env = executable, billing, env
        self.plugin_dir, self.root = plugin_dir, root
        self.calls: list[list[str]] = []

    def attempt(self, role: str, prompt: str, schema: dict | None, cwd: Path, model: str | None,
                limits: Limits, session: str | None) -> Attempt:
        env = node_env(os.environ if self.env is None else self.env)
        root = self.root or cwd
        billed = billing(env, self.billing or setting_billing(root), root)
        try:
            agent_for(role)  # an unknown role is named before anything else
            argv = command(role, schema, model, session, self.executable, plugin_folder(env, self.plugin_dir))
        except RunnerError as e:
            return Attempt(error=str(e), usage=usage(billing=billed))
        found = shutil.which(self.executable, path=env.get("PATH"))
        if found is None:
            return Attempt(error=f"the {self.executable} executable was not found (on PATH): install Claude Code "
                                 f"or map the role to another runner", usage=usage(billing=billed))
        argv[0] = found
        self.calls.append(argv)
        try:
            ran = runners.supervise(argv, cwd, stdin=prompt, limits=limits, env=env)
        except OSError as e:
            return Attempt(error=f"{self.executable} could not be started: {e}", usage=usage(billing=billed))
        return read_output(ran.stdout, ran.stderr, ran.limit, ran.seconds, billed, ran.events)
