"""The runner layer of the DAG runner (docs/proposals/dag-runner.md §3.3 "The adapter contract", "Endings",
"Liveness"; docs/SPEC.md §6.9): what an agent node calls to have a harness answer one role's prompt.

discipline calls no model API and runs no tool loop (docs/SPEC.md §6.8): a runner starts a harness through
its command line, watches it, and reads what it answered.

- **The contract:** `Runner.run(role, prompt, schema, cwd, model, limits)` returns `{result, usage, events,
  ending, reason}`: `result` the parsed, schema-valid answer or None; `usage` `{seconds, tokens {input,
  output, cache}, costUsd, model, billing}`, unknown values None, never estimated; `events` what happened
  (started, output seen, edited, stalled, nudged, ended); `ending` one of `ENDINGS` and `reason` why, in a
  line. An adapter implements `attempt` (one go in one session) and declares its `Capabilities` as data;
  `RUNNERS` maps runner names to their classes.
- **Endings** (`classify`, the one classification every adapter uses): a schema-valid result is `ok`; a
  limit is `idle`, `ceiling` or `budget`; a failure the harness reports is `error`; a permission denial with no
  schema-valid result after it is `permission-denied`, with the tool and its input named, never nudged (one
  the agent worked around, then answering, is `ok` with the denial in its reason: assumed 2026-12-31, not
  confirmed; docs/assumptions/dag-runner.md#a93); no valid result (a question in
  prose, a parse error, an answer the schema refuses) gets up to `Limits.nudges` nudges in the same
  session when the runner can resume, and then ends as a `flake`. Results are checked by `validate`, a
  validator for the subset of JSON Schema the loops' schemas use. The exit code never decides: the checks
  after the node do.
- **Liveness** (`supervise`): a harness process runs in a process group of its own; it is stalled when its
  idle limit passes with no new output and no CPU time gained by its process tree (`ps -A -o
  pid=,ppid=,time=`), and over its ceiling when it has run longer than that; either way its process group
  is ended (TERM, then KILL after a grace period). `ceiling` gives a node kind's ceiling from the step
  lines of earlier runs (`runs.jsonl`, `review.RUNS`).
- **The fake runner** (`FakeRunner`, `fake`): plays a script per role so the loops' scenarios run without a
  harness; refused unless `DISCIPLINE_FAKE_RUNNER=1`, which only tests set.
- **Roles to runners** (`resolve`, `plan`, `problems`; proposal §3.3 "Mapping"): the project settings'
  `runners: {default: {runner, model, billing}, roles: {<role>: {runner, model, effort}}, <runner>: {billing}}`
  say what each role runs on (no `runners:`: `claude-code`, its default model). `plan` refuses, before any
  node starts, a role whose runner doesn't exist, is refused here (`Runner.refused`) or lacks a capability
  the role needs (`needs`: schema enforcement for every role, read-only tools for the read-only ones), one
  line per role; `problems` is the same for `discipline check`. `run: {idle, ceilingFactor,
  ceilingFallback}` (minutes, a factor, minutes) sets the liveness limits (`run_limits`, `limits_for`).
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable

from . import review

ENDINGS = ("ok", "idle", "ceiling", "budget", "error", "permission-denied", "flake")
LIMITS = ("idle", "ceiling", "budget")
BILLING = review.BILLING  # the step lines' values
# The defaults (the proposal's convention, §3.3 "Liveness"); the project settings' `run:` overrides them
# (`run_limits`).
IDLE_SECONDS = 600.0
CEILING_MULTIPLE = 3.0
CEILING_FALLBACK = 3600.0
MIN_HISTORY = review.TIMED_STEPS_MINIMUM  # fewer timed earlier steps of a kind, and the ceiling is the fallback
NUDGES = 2
GRACE_SECONDS = 10.0      # between TERM and KILL
POLL_SECONDS = 5.0        # how often a running harness's process tree is read
PROSE_NUDGE = "No one can answer: build your recommendation and report it as an assumption."
FAKE_ENV = "DISCIPLINE_FAKE_RUNNER"
FAKE_SCRIPT_ENV = "DISCIPLINE_FAKE_SCRIPT"  # a JSON file {role: [steps]} the fake runner plays when given none


class RunnerError(RuntimeError):
    """A runner that can't be used: an unknown name, the fake runner outside tests, a malformed script."""


# ---- the contract --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Capabilities:
    """What a runner can do, as data, so a role it can't meet is refused before it starts (task 04)."""
    schema: bool      # the harness enforces the answer's JSON schema itself
    read_only: bool   # it can limit a read-only role's tools to reading
    resume: bool      # it can continue a session (a nudge goes to the same session)
    tokens: bool      # it reports the tokens a step used
    cost: bool        # it reports what a step cost

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Limits:
    """A node's limits, in seconds: `idle` (no output and no CPU time for this long is a stall), `ceiling`
    (the longest it may run), `budget_usd` (no nudge once a step has cost this much; None: no budget),
    `nudges` (how many before a flake), `grace` (between TERM and KILL), `poll` (how often the process
    tree is read)."""
    idle: float = IDLE_SECONDS
    ceiling: float = CEILING_FALLBACK
    budget_usd: float | None = None
    nudges: int = NUDGES
    grace: float = GRACE_SECONDS
    poll: float = POLL_SECONDS

    def __post_init__(self):
        for name in ("idle", "ceiling", "grace", "poll"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
                raise ValueError(f"limits: {name} must be a positive number of seconds, not {value!r}")
        if self.budget_usd is not None and (isinstance(self.budget_usd, bool)
                                            or not isinstance(self.budget_usd, (int, float)) or self.budget_usd < 0):
            raise ValueError(f"limits: budget_usd must be a number of dollars or None, not {self.budget_usd!r}")
        if isinstance(self.nudges, bool) or not isinstance(self.nudges, int) or self.nudges < 0:
            raise ValueError(f"limits: nudges must be a whole number, not {self.nudges!r}")


def usage(seconds: float | None = None, input_tokens: int | None = None, output_tokens: int | None = None,
          cache_tokens: int | None = None, cost: float | None = None, model: str | None = None,
          billing: str = "unknown") -> dict:
    """A usage record: what a harness reported, None for what it didn't (never estimated)."""
    if billing not in BILLING:
        raise ValueError(f"billing must be one of {', '.join(BILLING)}, not {billing!r}")
    return {"seconds": seconds, "tokens": {"input": input_tokens, "output": output_tokens, "cache": cache_tokens},
            "costUsd": cost, "model": model, "billing": billing}


def _sum(a, b):
    return None if a is None or b is None else a + b


def add_usage(a: dict | None, b: dict) -> dict:
    """Two attempts' usage as one step's: sums, unknown (None) when either is unknown; the later model and
    billing where it reports one."""
    if a is None:
        return {**b, "tokens": dict(b["tokens"])}
    return {"seconds": _sum(a["seconds"], b["seconds"]),
            "tokens": {k: _sum(a["tokens"][k], b["tokens"][k]) for k in ("input", "output", "cache")},
            "costUsd": _sum(a["costUsd"], b["costUsd"]),
            "model": b["model"] or a["model"],
            "billing": b["billing"] if b["billing"] != "unknown" else a["billing"]}


NO_ANSWER = object()  # an attempt whose harness gave no parsed answer (the text is parsed instead)


@dataclass
class Attempt:
    """One go of a harness in one session, as its adapter read it: `answer` the parsed answer when the
    harness gave one (structured output), else `text`, what it printed as its answer; `error` a failure
    the harness reported; `denied` its permission denials ({tool, input}); `limit` the limit it was ended
    by (idle, ceiling, budget); `session` the session a nudge resumes."""
    text: str = ""
    answer: object = NO_ANSWER
    error: str | None = None
    denied: list = field(default_factory=list)
    limit: str | None = None
    session: str | None = None
    usage: dict = field(default_factory=usage)
    events: list = field(default_factory=list)


@dataclass(frozen=True)
class Ending:
    """How an attempt ended: `ending` (one of `ENDINGS`, or `None` for no valid result yet, which `nudge`
    says how to ask for again), the `result` when ok, and the `reason` in a line."""
    ending: str | None
    result: object = None
    reason: str = ""
    nudge: str | None = None


_JSON_START = re.compile(r"^\s*(\{|\[|```)")
_FENCE = re.compile(r"^\s*```[a-zA-Z]*\s*\n(.*?)\n\s*```\s*$", re.S)


def parse_answer(text: str) -> tuple[object, str | None]:
    """An answer from what an agent printed: the JSON it is (alone, or in one fenced block), and None; or
    NO_ANSWER and why not: `prose` when it isn't JSON at all (often a question), else the parse error."""
    if not text.strip():
        return NO_ANSWER, "no answer was given"
    if not _JSON_START.match(text):
        return NO_ANSWER, "prose"
    fenced = _FENCE.match(text)
    body = fenced.group(1) if fenced else text
    try:
        return json.loads(body), None
    except json.JSONDecodeError as e:
        return NO_ANSWER, f"the answer is not valid JSON: {e}"


def classify(attempt: Attempt, schema: dict | None) -> Ending:
    """The one classification of an attempt's ending, in this order: a limit; a schema-valid answer (`ok`,
    after any permission denials, which its reason names: a denial the agent worked around, as it does the
    guard's in the workflows, doesn't throw its answer away; assumed 2026-12-31, not confirmed;
    docs/assumptions/dag-runner.md#a93); a permission denial without one (the tools and inputs named, never
    nudged); a failure the harness reported (`error`); else no valid result, with the nudge to send:
    `PROSE_NUDGE` for prose, the parse or schema error otherwise. The process's exit code is not looked at."""
    if attempt.limit is not None:
        if attempt.limit not in LIMITS:
            raise ValueError(f"an attempt's limit must be one of {', '.join(LIMITS)}, not {attempt.limit!r}")
        return Ending(attempt.limit, reason=f"ended by its {attempt.limit} limit")
    named = "; ".join(f"{d.get('tool', '?')} {json.dumps(d.get('input'), sort_keys=True)}" for d in attempt.denied or [])
    answer, why = (attempt.answer, None) if attempt.answer is not NO_ANSWER else parse_answer(attempt.text)
    if answer is not NO_ANSWER:
        errors = validate(answer, schema or {})
        if not errors:
            return Ending("ok", result=answer, reason="a schema-valid result" + (f", after permission denied: {named}" if named else ""))
        why = "the answer does not match the schema: " + "; ".join(errors)
    if named:
        return Ending("permission-denied", reason=f"permission denied: {named}")
    if attempt.error:
        return Ending("error", reason=attempt.error)
    if why == "prose":
        return Ending(None, reason="no valid result: prose instead of the JSON answer", nudge=PROSE_NUDGE)
    return Ending(None, reason=f"no valid result: {why}",
                  nudge=f"Your answer could not be used: {why}. Answer again with only the JSON the schema asks for.")


class Runner:
    """A runner: `run` drives an adapter's `attempt`s through the one classification and the nudges.
    Subclasses set `name` and `capabilities` and implement `attempt`."""
    name = ""
    capabilities = Capabilities(schema=False, read_only=False, resume=False, tokens=False, cost=False)

    @classmethod
    def refused(cls) -> str | None:
        """Why this runner can't be used here at all, in a line (None: it can); read without starting it."""
        return None

    def attempt(self, role: str, prompt: str, schema: dict | None, cwd: Path, model: str | None,
                limits: Limits, session: str | None) -> Attempt:
        """One go: `prompt` to the harness for `role` in `cwd`, in a new session, or in `session` (a nudge)."""
        raise NotImplementedError

    def run(self, role: str, prompt: str, schema: dict | None, cwd: Path | str, model: str | None = None,
            limits: Limits | None = None) -> dict:
        """The contract: `{result, usage, events, ending, reason}` for one agent node (module docstring)."""
        limits = limits or Limits()
        events: list[dict] = [{"event": "started", "at": time.time(), "runner": self.name, "role": role}]
        total: dict | None = None
        session, text, nudged = None, prompt, 0
        while True:
            att = self.attempt(role, text, schema, Path(cwd), model, limits, session)
            events.extend(att.events)
            total = add_usage(total, att.usage)
            session = att.session or session
            end = classify(att, schema)
            if end.nudge is None:
                break
            if not self.capabilities.resume or session is None:
                end = Ending("flake", reason=f"{end.reason}, and the runner can't resume to nudge")
                break
            if nudged >= limits.nudges:
                end = Ending("flake", reason=f"{end.reason}, after {nudged} nudge{'s' if nudged != 1 else ''}")
                break
            if limits.budget_usd is not None and total["costUsd"] is not None and total["costUsd"] >= limits.budget_usd:
                end = Ending("budget", reason=f"{end.reason}; its budget of ${limits.budget_usd} is spent, so no nudge")
                break
            nudged += 1
            events.append({"event": "nudged", "at": time.time(), "nudge": nudged, "reason": end.reason})
            text = end.nudge
        events.append({"event": "ended", "at": time.time(), "ending": end.ending, "reason": end.reason})
        return {"result": end.result, "usage": total, "events": events, "ending": end.ending, "reason": end.reason}


RUNNERS: dict[str, type[Runner]] = {}


def register(cls: type[Runner]) -> type[Runner]:
    """Add a runner class to `RUNNERS` under its `name`."""
    if not cls.name or cls.name in RUNNERS:
        raise ValueError(f"a runner needs a name of its own, not {cls.name!r}")
    RUNNERS[cls.name] = cls
    return cls


def known() -> dict[str, type[Runner]]:
    """`RUNNERS` with every adapter the plugin ships registered (an adapter module registers itself when
    imported, and imports this one, so it is imported here, when first needed)."""
    from . import runner_claude  # noqa: F401, PLC0415  (registers claude-code; it imports this module)
    return RUNNERS


def runner_class(name: str) -> type[Runner]:
    """The class of the runner `name` (its capabilities without starting it). Raises RunnerError."""
    try:
        return known()[name]
    except KeyError:
        raise RunnerError(f"no runner named {name!r} (known: {', '.join(sorted(RUNNERS))})") from None


def get_runner(name: str, **kwargs) -> Runner:
    """The runner `name`, made. Raises RunnerError for an unknown name or one refused here."""
    return runner_class(name)(**kwargs)


# ---- roles to runners ----------------------------------------------------------------------------------
# docs/proposals/dag-runner.md §3.3 "Mapping"; docs/SPEC.md §6.9 "Roles to runners". The project settings'
# `runners:` (its types are config.PROJECT's) say which runner and model each role uses, and `run:` the
# liveness limits; a role whose runner can't meet it is refused before any node starts.

DEFAULT_RUNNER = "claude-code"
# The roles that only read: their runner must be able to limit their tools to reading (runner_claude
# runs these read-only: its READ_ONLY_ROLES is this tuple).
READ_ONLY_ROLES = ("reviewer", "skeptic", "second-verifier", "delta-reviewer")
# What each capability is called in a refusal.
CAPABILITY_WORDS = {"schema": "schema enforcement", "read_only": "read-only tools"}


def roles() -> tuple[str, ...]:
    """Every agent role a runner may be given: `discipline prompt`'s (`prompt.ALL_ROLES`)."""
    from . import prompt  # noqa: PLC0415  (prompt reads the repository's records; only the role names are needed)
    return prompt.ALL_ROLES


def needs(role: str) -> tuple[str, ...]:
    """The capabilities `role` needs of its runner: schema enforcement for every role, read-only tools for
    the read-only roles."""
    return ("schema", "read_only") if role in READ_ONLY_ROLES else ("schema",)


@dataclass(frozen=True)
class Resolved:
    """What a role runs on: the runner's name, the model (None: the runner's default), the effort (None:
    the runner's default) and the billing setting for that runner (None: none set)."""
    runner: str
    model: str | None = None
    effort: str | None = None
    billing: str | None = None


def _map(value) -> dict:
    return value if isinstance(value, dict) else {}


def _text(value) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def mapping(settings: dict | None) -> dict:
    """The `runners:` of the project settings, a mapping ({} when absent or malformed: the schema reports
    a malformed one)."""
    return _map(_map(settings).get("runners"))


def resolve(role: str, settings: dict | None = None) -> Resolved:
    """The runner, model and effort `role` runs with under the project settings `settings`: its entry in
    `runners.roles` when it has one, else `runners.default`, else `claude-code` with its default model. A
    role's entry without a model takes the default's when it names the default's runner (another runner's
    model would mean nothing to it). `billing` is `runners.<runner>.billing`, else the default's when the
    role runs on the default's runner. Malformed values are passed over (the schema reports them). Raises
    RunnerError for a role no loop has."""
    if role not in roles():
        raise RunnerError(f"no role named {role!r} (roles: {', '.join(roles())})")
    m = mapping(settings)
    default = _map(m.get("default"))
    base_runner = _text(default.get("runner")) or DEFAULT_RUNNER
    own = _map(_map(m.get("roles")).get(role))
    runner = _text(own.get("runner")) or base_runner
    same = runner == base_runner
    model = _text(own.get("model")) or (_text(default.get("model")) if same else None)
    effort = _text(own.get("effort"))
    billing = _map(m.get(runner)).get("billing")
    if billing not in BILLING:
        billing = default.get("billing") if same else None
    return Resolved(runner, model, effort, billing if billing in BILLING else None)


def refusal(role: str, resolved: Resolved) -> str | None:
    """Why `role` can't run on its runner, in one line naming the role, the runner and what it lacks; None
    when it can."""
    try:
        cls = runner_class(resolved.runner)
    except RunnerError:
        return f"the role {role} is mapped to the runner {resolved.runner!r}, which doesn't exist (known: {', '.join(sorted(RUNNERS))})"
    refused = cls.refused()
    if refused:
        return f"the role {role} can't run on the runner {resolved.runner}: {refused}"
    missing = [c for c in needs(role) if not getattr(cls.capabilities, c)]
    if missing:
        return (f"the role {role} can't run on the runner {resolved.runner}: it has no "
                f"{' and no '.join(CAPABILITY_WORDS[c] for c in missing)}")
    return None


def plan(wanted: Iterable[str], settings: dict | None = None) -> dict[str, Resolved]:
    """The plan-time check, before any node starts: each role in `wanted` resolved, or RunnerError with one
    line per role that can't run (an unknown role, an unknown runner, a runner refused here, a capability it
    lacks)."""
    out, lines = {}, []
    for role in dict.fromkeys(wanted):
        try:
            resolved = resolve(role, settings)
        except RunnerError as e:
            lines.append(str(e))
            continue
        why = refusal(role, resolved)
        if why:
            lines.append(why)
        else:
            out[role] = resolved
    if lines:
        raise RunnerError("\n".join(lines))
    return out


def problems(settings: dict | None) -> list[str]:
    """What `discipline check` reports of the mapping: a runner name that doesn't exist (in
    `runners.default`, a role's entry, or as a key of its own), a role no loop has, and every role, mapped
    or left to the default, that its runner can't meet. No mapping is none."""
    m = mapping(settings)
    if not m:
        return []
    out = []
    runners_known = known()
    for key in m:
        if key not in ("default", "roles") and not str(key).startswith("_") and key not in runners_known:
            out.append(f"`runners.{key}` names no runner (known: {', '.join(sorted(runners_known))})")
    for key, entry in (("runners.default", _map(m.get("default"))),
                       *((f"runners.roles.{r}", _map(e)) for r, e in _map(m.get("roles")).items())):
        name = _text(entry.get("runner"))
        if name and name not in runners_known:
            out.append(f"`{key}.runner` names no runner: {name!r} (known: {', '.join(sorted(runners_known))})")
    unknown = [r for r in _map(m.get("roles")) if r not in roles() and not str(r).startswith("_")]
    for r in unknown:
        out.append(f"`runners.roles.{r}` names no role (roles: {', '.join(roles())})")
    for role in roles():
        resolved = resolve(role, settings)
        if resolved.runner in runners_known:
            why = refusal(role, resolved)
            if why:
                out.append(why)
    return out


# ---- run limits from the settings ----------------------------------------------------------------------


@dataclass(frozen=True)
class RunLimits:
    """The `run:` settings in seconds and as a factor: `idle` (a stall), `ceiling_factor` (x a kind's p90),
    `ceiling_fallback` (the ceiling until there is history)."""
    idle: float = IDLE_SECONDS
    ceiling_factor: float = CEILING_MULTIPLE
    ceiling_fallback: float = CEILING_FALLBACK


def _positive(value) -> bool:
    return (not isinstance(value, bool) and isinstance(value, (int, float)) and value > 0
            and value != float("inf"))


def run_limits(settings: dict | None) -> RunLimits:
    """The project settings' `run: {idle, ceilingFactor, ceilingFallback}` (minutes, a factor, minutes); each
    value that is missing or not a positive number is its default (the schema reports a malformed one)."""
    run = _map(_map(settings).get("run"))
    idle, factor, fallback = run.get("idle"), run.get("ceilingFactor"), run.get("ceilingFallback")
    return RunLimits(idle=idle * 60.0 if _positive(idle) else IDLE_SECONDS,
                     ceiling_factor=float(factor) if _positive(factor) else CEILING_MULTIPLE,
                     ceiling_fallback=fallback * 60.0 if _positive(fallback) else CEILING_FALLBACK)


def limits_for(kind: str, settings: dict | None, steps: Iterable[dict] = (), **more) -> Limits:
    """A node kind's `Limits` from the settings' `run:` and the step lines of earlier runs (`ceiling`);
    `more` sets the other limits (budget_usd, nudges, ...)."""
    rl = run_limits(settings)
    return Limits(idle=rl.idle, ceiling=ceiling(kind, steps, rl.ceiling_factor, rl.ceiling_fallback), **more)


# ---- the schema validator ------------------------------------------------------------------------------

_TYPES = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer()),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


def validate(value, schema: dict, path: str = "$") -> list[str]:
    """What is wrong with `value` against `schema`, one line each with its path (`$.findings[0].kind`); empty
    when it is valid. The subset the loops' schemas use: `type` (a name or a list of names), `required`,
    `properties`, `items`, `enum` and `pattern`; other keywords are not checked."""
    if not isinstance(schema, dict):
        raise ValueError(f"a schema must be an object, not {schema!r}")
    errors: list[str] = []
    kind = schema.get("type")
    if kind is not None:
        kinds = kind if isinstance(kind, list) else [kind]
        unknown = [k for k in kinds if k not in _TYPES]
        if unknown:
            raise ValueError(f"{path}: unknown type {unknown[0]!r} in the schema")
        if not any(_TYPES[k](value) for k in kinds):
            return [f"{path}: expected {' or '.join(kinds)}, got {_type_name(value)}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {json.dumps(value)} is not one of {json.dumps(schema['enum'])}")
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        errors.append(f"{path}: {json.dumps(value)} does not match {schema['pattern']}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required {key!r}")
        for key, sub in (schema.get("properties") or {}).items():
            if key in value:
                errors.extend(validate(value[key], sub, f"{path}.{key}"))
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(value):
            errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
    return errors


def _type_name(value) -> str:
    for name in ("null", "boolean", "integer", "number", "string", "array", "object"):
        if _TYPES[name](value) and not (name == "integer" and isinstance(value, float)):
            return name
    return type(value).__name__


# ---- liveness ------------------------------------------------------------------------------------------

_CPU = re.compile(r"^(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+(?:[.,]\d+)?)$")


def parse_cpu_time(text: str) -> float:
    """Seconds from a `ps` `time` column: `[[dd-]hh:]mm:ss[.ff]` (Linux `00:01:02`, `1-02:03:04`; macOS
    `1:02.50`). Raises ValueError on anything else."""
    m = _CPU.match(text.strip())
    if not m:
        raise ValueError(f"not a CPU time: {text!r}")
    days, hours, minutes, seconds = m.groups()
    return (int(days or 0) * 86400 + int(hours or 0) * 3600 + int(minutes) * 60
            + float(seconds.replace(",", ".")))


def parse_process_table(text: str) -> dict[int, tuple[int, float]]:
    """`ps -A -o pid=,ppid=,time=` output as {pid: (ppid, cpu seconds)}; a line that doesn't parse (a
    process that went away mid-read) is skipped."""
    table: dict[int, tuple[int, float]] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) != 3:
            continue
        try:
            table[int(parts[0])] = (int(parts[1]), parse_cpu_time(parts[2]))
        except ValueError:
            continue
    return table


def process_table() -> dict[int, tuple[int, float]]:
    """Every process's parent and CPU time, from `ps`; empty when `ps` can't be run."""
    try:
        r = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,time="], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return {}
    return parse_process_table(r.stdout) if r.returncode == 0 else {}


def tree_cpu(root: int, table: dict[int, tuple[int, float]]) -> dict[int, float]:
    """The CPU time of `root` and every process below it: {pid: seconds}."""
    children: dict[int, list[int]] = {}
    for pid, (ppid, _) in table.items():
        children.setdefault(ppid, []).append(pid)
    out: dict[int, float] = {}
    todo = [root] if root in table else []
    while todo:
        pid = todo.pop()
        if pid in out:
            continue
        out[pid] = table[pid][1]
        todo.extend(children.get(pid, []))
    return out


class Liveness:
    """Whether a process tree is still at work (pure: times and samples are passed in). Activity is output,
    or CPU time gained by the tree since the last activity (each process's time against what it had then;
    a process new since then counts all of its time), so slow, steady work adds up across samples even
    when `ps` counts whole seconds. Stalled once `idle` seconds pass with no activity."""

    def __init__(self, idle: float, now: float, cpu: dict[int, float] | None = None):
        self.idle = idle
        self.last = now
        self.baseline = dict(cpu or {})

    def output(self, now: float) -> None:
        self.last = max(self.last, now)

    def sample(self, cpu: dict[int, float], now: float) -> bool:
        """Take a sample of the tree's CPU times; True when it gained any since the last activity."""
        gained = sum(max(0.0, t - self.baseline.get(pid, 0.0)) for pid, t in cpu.items())
        if gained > 0:
            self.last = max(self.last, now)
            self.baseline = dict(cpu)
            return True
        return False

    def stalled(self, now: float) -> bool:
        return now - self.last >= self.idle


def end_group(proc: subprocess.Popen, grace: float) -> None:
    """End the process group `proc` leads: TERM, then KILL if it hasn't exited after `grace` seconds."""
    for sig, wait in ((signal.SIGTERM, grace), (signal.SIGKILL, grace)):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            proc.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


@dataclass
class Supervised:
    """What `supervise` saw: the exit code (None when ended), what the harness printed, the limit it was
    ended by (`idle`, `ceiling`) or None, how long it ran, and the events."""
    returncode: int | None
    stdout: str
    stderr: str
    limit: str | None
    seconds: float
    events: list


def supervise(argv: list[str], cwd: Path | str, stdin: str = "", limits: Limits | None = None,
              env: dict | None = None) -> Supervised:
    """Run a harness's command line in a process group of its own in `cwd`, `stdin` on its standard input,
    watching its liveness (`Liveness`, the tree read every `limits.poll` seconds) and its ceiling; a stalled
    or over-ceiling run's group is ended (`end_group`). Events: `process` (its pid), `output` (output seen
    after a quiet poll), `stalled` or `over-ceiling`, `exited` (the exit code, recorded, never judged)."""
    limits = limits or Limits()
    start = time.monotonic()
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=True)
    events: list[dict] = [{"event": "process", "at": time.time(), "pid": proc.pid}]
    lock = threading.Lock()
    chunks: dict[str, list[bytes]] = {"stdout": [], "stderr": []}
    seen = {"at": None}

    def read(name: str, stream) -> None:
        while True:
            try:
                data = os.read(stream.fileno(), 65536)
            except (OSError, ValueError):
                return
            if not data:
                return
            with lock:
                chunks[name].append(data)
                seen["at"] = time.monotonic()

    def write() -> None:
        try:
            proc.stdin.write(stdin.encode("utf-8"))
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass

    threads = [threading.Thread(target=read, args=(n, getattr(proc, n)), daemon=True) for n in ("stdout", "stderr")]
    threads.append(threading.Thread(target=write, daemon=True))
    for t in threads:
        t.start()
    live = Liveness(limits.idle, start, tree_cpu(proc.pid, process_table()))
    limit, quiet, last_seen = None, True, None
    while True:
        try:
            proc.wait(timeout=limits.poll)
            break
        except subprocess.TimeoutExpired:
            pass
        now = time.monotonic()
        with lock:
            at = seen["at"]
        if at is not None and at != last_seen:
            live.output(at)
            if quiet:
                events.append({"event": "output", "at": time.time()})
            last_seen, quiet = at, False
        else:
            quiet = True
        live.sample(tree_cpu(proc.pid, process_table()), now)
        if now - start >= limits.ceiling:
            limit = "ceiling"
            events.append({"event": "over-ceiling", "at": time.time(), "ceiling": limits.ceiling})
        elif live.stalled(now):
            limit = "idle"
            events.append({"event": "stalled", "at": time.time(), "idle": limits.idle})
        if limit:
            end_group(proc, limits.grace)
            break
    for t in threads:
        t.join(timeout=limits.grace)
    for stream in (proc.stdout, proc.stderr):
        try:
            stream.close()
        except OSError:
            pass
    seconds = round(time.monotonic() - start, 3)
    with lock:
        if seen["at"] is not None and not any(e["event"] == "output" for e in events):
            events.append({"event": "output", "at": time.time()})
    events.append({"event": "exited", "at": time.time(), "code": proc.returncode})
    with lock:
        out, err = (b"".join(chunks[n]).decode("utf-8", "replace") for n in ("stdout", "stderr"))
    return Supervised(None if limit else proc.returncode, out, err, limit, seconds, events)


# ---- ceilings from history -----------------------------------------------------------------------------


p90 = review.p90  # nearest rank, the one percentile the `steps` signal reports too


def ceiling(kind: str, steps: Iterable[dict], multiple: float = CEILING_MULTIPLE,
            fallback: float = CEILING_FALLBACK, minimum: int = MIN_HISTORY) -> float:
    """A node kind's ceiling in seconds: `multiple` x the 90th percentile of the durations of earlier
    `kind: step` lines with that role (`review.timed_seconds`, the steps the `steps` signal times), or
    `fallback` while fewer than `minimum` of them have a duration, or while their p90 is 0 (no ceiling
    ends a node at once)."""
    durations = review.timed_seconds([s for s in steps if isinstance(s, dict) and s.get("kind") == review.STEP_KIND],
                                     kind)
    top = p90(durations) if len(durations) >= minimum else None
    return float(fallback) if not top else multiple * top


def step_history(path: Path | str | None = None) -> list[dict]:
    """The `kind: step` lines of a runs log (`review.steps`, default `review.RUNS`); a torn line is skipped."""
    return review.steps(path)


# ---- the fake runner -----------------------------------------------------------------------------------

ACTIONS = ("answer", "prose", "silent", "deny", "fail", "edit")


def parse_script(script) -> dict[str, list[dict]]:
    """A fake runner's script, checked: {role: [step, ...]}, each step an object with one action (`ACTIONS`)
    and optionally `usage` ({input, output, cache, costUsd, model}). Raises RunnerError."""
    if not isinstance(script, dict):
        raise RunnerError(f"a fake runner's script maps roles to lists of steps, not {script!r}")
    out: dict[str, list[dict]] = {}
    for role, steps in script.items():
        if not isinstance(steps, list):
            raise RunnerError(f"fake script for {role}: the steps must be a list, not {steps!r}")
        for i, step in enumerate(steps):
            where = f"fake script for {role}, step {i + 1}"
            actions = [a for a in ACTIONS if isinstance(step, dict) and a in step]
            answered = set(actions) == {"deny", "answer"}  # refused, then answered in the same attempt
            if not isinstance(step, dict) or (len(actions) != 1 and not answered) or set(step) - {*actions, "usage"}:
                raise RunnerError(f"{where}: a step is an object with one of {', '.join(ACTIONS)} (and optionally usage; "
                                  f"deny may have an answer), not {step!r}")
            action = "deny" if answered else actions[0]
            value = step[action]
            if action in ("prose", "fail") and not isinstance(value, str):
                raise RunnerError(f"{where}: {action} must be a string")
            if action == "silent" and value is not True:
                raise RunnerError(f"{where}: silent must be true")
            if action == "deny" and not (isinstance(value, dict) and isinstance(value.get("tool"), str)):
                raise RunnerError(f"{where}: deny must name the tool ({{tool, input}})")
            if action == "edit":
                if not isinstance(value, dict) or not value:
                    raise RunnerError(f"{where}: edit maps paths in the directory to their contents (null deletes)")
                for rel, content in value.items():
                    p = Path(rel)
                    if p.is_absolute() or ".." in p.parts or not rel.strip():
                        raise RunnerError(f"{where}: edit paths stay inside the directory, not {rel!r}")
                    if content is not None and not isinstance(content, str):
                        raise RunnerError(f"{where}: the content of {rel} must be a string or null")
            if "usage" in step and not isinstance(step["usage"], dict):
                raise RunnerError(f"{where}: usage must be an object")
        out[role] = list(steps)
    return out


@register
class FakeRunner(Runner):
    """The scripted runner for tests: each role plays its steps in order, across calls and nudges. A step
    `answer` prints that result as JSON; `prose` prints that text; `silent` goes silent past the idle limit
    (simulated: it ends as `idle` at once); `deny` is refused the tool named (with an `answer` beside it, the agent answers after the refusal); `fail` fails with that
    message; `edit` writes files in the node's directory (null deletes one) and goes on to the next step
    in the same attempt. A role with no step left fails. `calls` records each attempt it was given."""
    name = "fake"
    # Every capability, so the loops' scenarios can map every role to it; a test that needs fewer declares
    # a subclass with fewer.
    capabilities = Capabilities(schema=True, read_only=True, resume=True, tokens=True, cost=True)

    @classmethod
    def refused(cls) -> str | None:
        if os.environ.get(FAKE_ENV) != "1":
            return f"the fake runner is for tests only: it runs when {FAKE_ENV}=1 is set"
        return None

    def __init__(self, script: dict | None = None):
        why = self.refused()
        if why:
            raise RunnerError(why)
        if script is None:
            path = os.environ.get(FAKE_SCRIPT_ENV)
            if path:
                try:
                    script = json.loads(Path(path).read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as e:
                    raise RunnerError(f"the fake runner's script {path} can't be read: {e}") from None
        self.script = parse_script({} if script is None else script)
        self.calls: list[dict] = []
        self._sessions = 0

    def attempt(self, role, prompt, schema, cwd, model, limits, session):
        if session is None:
            self._sessions += 1
            session = f"fake-{self._sessions}"
        self.calls.append({"role": role, "prompt": prompt, "cwd": str(cwd), "model": model, "session": session})
        started = time.monotonic()
        events: list[dict] = []
        steps = self.script.get(role, [])
        while steps and "edit" in steps[0]:
            step = steps.pop(0)
            for rel, content in step["edit"].items():
                target = Path(cwd) / rel
                if content is None:
                    target.unlink(missing_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8")
            events.append({"event": "edited", "at": time.time(), "paths": sorted(step["edit"])})
        if not steps:
            return Attempt(error=f"the fake runner's script for {role} has no step left", session=session,
                           usage=usage(round(time.monotonic() - started, 3), model=model), events=events)
        step = steps.pop(0)
        u = step.get("usage", {})
        att = Attempt(session=session, events=events,
                      usage=usage(round(time.monotonic() - started, 3), u.get("input"), u.get("output"),
                                  u.get("cache"), u.get("costUsd"), u.get("model", model)))
        if "deny" in step:
            att.denied = [{"tool": step["deny"]["tool"], "input": step["deny"].get("input")}]
        if "answer" in step:
            att.text = json.dumps(step["answer"])
            events.append({"event": "output", "at": time.time()})
        elif "deny" in step:
            pass
        elif "prose" in step:
            att.text = step["prose"]
            events.append({"event": "output", "at": time.time()})
        elif "silent" in step:
            att.limit = "idle"
            events.append({"event": "stalled", "at": time.time(), "idle": limits.idle})
        else:
            att.error = step["fail"]
        return att
