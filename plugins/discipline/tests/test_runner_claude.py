"""The Claude Code adapter (docs/proposals/dag-runner.md §3.3 "The Claude Code adapter", §5 "Runners";
docs/SPEC.md §6.9): the command line for each role (read-only roles get the review-reader agent and the
disallowed tools, the prompt goes on standard input, `--model` only when set); every recorded output of
`claude -p` in `tests/runner_cases/claude-code/` classified to its ending with its usage and billing; a
nudge resuming the session; a missing executable; and the subprocess path through a stub `claude` on PATH
in a temporary folder that prints a recorded case, so no model is called (E5, E10)."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from discipline import runner_claude as rc  # noqa: E402
from discipline import runners as r  # noqa: E402

CASES = Path(__file__).resolve().parent / "runner_cases" / "claude-code"
PLUGIN = Path(__file__).resolve().parents[1]
HAIKU = "claude-haiku-5-5"
# What each recorded case classifies to: (ending, cost, (input, output, cache) tokens, model). An ending of
# None is no valid result yet, which the runner nudges.
EXPECTED = {
    "success": ("ok", 0.00257464, (2, 57, 24143), HAIKU),
    "read-only-agent": ("ok", 0.0010934, (2, 634, 3881), HAIKU),
    # The agent answers after the denial (`done: false`, saying why): ok, the denial in the reason; it was
    # `permission-denied` before docs/assumptions/dag-runner.md#a93 (a denial worked around doesn't fail the node).
    "permission-denial": ("ok", 0.0015800800000000002, (4, 518, 11361), HAIKU),
    "schema-failure": (None, 0.006102710000000001, (8, 580, 75107), HAIKU),
    "prose-question": (None, 0.005279370000000001, (6, 338, 48612), HAIKU),
    "nudged": ("ok", 0.005664110000000001, (2, 134, 24705), HAIKU),
    "error": ("error", 0, (0, 0, 0), None),
    "budget": ("budget", 0.0049544, (0, 0, 0), HAIKU),
    "timeout": ("ceiling", None, (None, None, None), None),
}


def case(name: str) -> dict:
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


def stdout_of(c: dict) -> str:
    return "" if c["output"] is None else json.dumps(c["output"])


def replay(c: dict, billed: str = "unknown") -> r.Attempt:
    return rc.read_output(stdout_of(c), c["stderr"], c["limit"], 1.5, billed)


STUB = """#!{python}
import json, os, sys, time
log = os.environ["STUB_LOG"]
cases = json.loads(os.environ["STUB_CASES"])
done = len(open(log).read().splitlines()) if os.path.exists(log) else 0
def terminal():
    try:
        os.close(os.open("/dev/tty", os.O_RDWR))
        return True
    except OSError:
        return False
with open(log, "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "stdin": sys.stdin.read(), "cwd": os.getcwd(), "env": dict(os.environ),
                        "tty": [os.isatty(n) for n in (0, 1, 2)], "terminal": terminal()}}) + "\\n")
c = json.load(open(cases[min(done, len(cases) - 1)]))
if c["limit"]:
    time.sleep(60)
if c["output"] is not None:
    sys.stdout.write(json.dumps(c["output"]))
sys.stderr.write(c["stderr"])
sys.exit(c["returncode"] or 0)
"""


class Stub:
    """A stub `claude` on PATH in a temporary folder: each call logs its arguments, standard input and
    directory, and prints the next recorded case (the last one again once they run out)."""

    def __init__(self, tmp: Path, *names: str):
        self.bin = tmp / "bin"
        self.bin.mkdir()
        exe = self.bin / "claude"
        exe.write_text(STUB.format(python=sys.executable), encoding="utf-8")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        self.log = tmp / "calls.jsonl"
        self.env = {"PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}", "STUB_LOG": str(self.log),
                    "STUB_CASES": json.dumps([str(CASES / f"{n}.json") for n in names])}

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []


class TestCommand(unittest.TestCase):
    SCHEMA = {"type": "object", "required": ["ok"]}

    def test_every_read_only_role_runs_as_the_review_reader_without_edit_tools(self):
        for role in ("reviewer", "skeptic", "second-verifier", "delta-reviewer"):
            argv = rc.command(role, self.SCHEMA, plugin_dir="/p")
            self.assertEqual(argv[:4], ["claude", "-p", "--output-format", "json"], role)
            self.assertEqual(argv[argv.index("--agent") + 1], "discipline:review-reader", role)
            self.assertEqual(argv[-5:], ["--disallowedTools", "Edit", "Write", "MultiEdit", "NotebookEdit"], role)
            self.assertIn("--dangerously-skip-permissions", argv)
            self.assertEqual(argv[argv.index("--plugin-dir") + 1], "/p")

    def test_writing_roles_get_the_workflows_agent_or_none_and_keep_their_tools(self):
        for role in ("builder", "repairer", "batch-repairer", "slicer"):
            argv = rc.command(role, self.SCHEMA)
            self.assertEqual(argv[argv.index("--agent") + 1], "discipline:builder", role)
            self.assertNotIn("--disallowedTools", argv, role)
        for role in ("fixer", "answers"):
            argv = rc.command(role, self.SCHEMA)
            self.assertNotIn("--agent", argv, role)
            self.assertNotIn("--disallowedTools", argv, role)
            self.assertEqual(argv[-1], "--dangerously-skip-permissions", role)

    def test_the_agents_named_are_the_workflows_and_the_plugins(self):
        workflows = PLUGIN / "workflows"
        self.assertIn("const BUILDER = 'discipline:builder'", (workflows / "build-loop.js").read_text())
        self.assertIn("const READER = 'discipline:review-reader'", (workflows / "review-loop.js").read_text())
        for agent in ("builder", "review-reader"):
            self.assertTrue((PLUGIN / "agents" / f"{agent}.md").is_file(), agent)
        self.assertEqual(rc.PLUGIN_DIR, PLUGIN)

    def test_the_schema_is_one_compact_argument_and_the_prompt_is_never_one(self):
        argv = rc.command("builder", {"type": "object", "required": ["a"]})
        self.assertEqual(json.loads(argv[argv.index("--json-schema") + 1]), {"type": "object", "required": ["a"]})
        self.assertNotIn("--json-schema", rc.command("builder", None))
        self.assertEqual(argv[1], "-p")
        self.assertTrue(argv[2].startswith("--"), "no prompt follows -p: it goes on standard input")

    def test_model_and_resume_only_when_set(self):
        argv = rc.command("reviewer", None)
        self.assertNotIn("--model", argv)
        self.assertNotIn("--resume", argv)
        argv = rc.command("reviewer", None, model="opus", session="s-1")
        self.assertEqual(argv[argv.index("--model") + 1], "opus")
        self.assertEqual(argv[argv.index("--resume") + 1], "s-1")
        self.assertLess(argv.index("--resume"), argv.index("--disallowedTools"))

    def test_an_unknown_role_is_refused(self):
        with self.assertRaisesRegex(r.RunnerError, "no agent for the role 'reveiwer'"):
            rc.command("reveiwer", None)

    def test_registered_with_its_capabilities(self):
        self.assertIs(r.runner_class("claude-code"), rc.ClaudeCodeRunner)
        self.assertEqual(rc.ClaudeCodeRunner.capabilities.as_dict(),
                         {"schema": True, "read_only": True, "resume": True, "tokens": True, "cost": True})


class TestRecordedCases(unittest.TestCase):
    def test_every_recorded_case_is_expected_and_says_what_it_is(self):
        names = {p.stem for p in CASES.glob("*.json")}
        self.assertEqual(names, set(EXPECTED))
        for name in names:
            c = case(name)
            self.assertEqual(c["case"], name)
            self.assertTrue(c["what"].strip(), name)
            self.assertRegex(c["claude"], r"^\d+\.\d+\.\d+ \(Claude Code\)$", name)
            self.assertNotIn("/home/", json.dumps(c), f"{name}: nothing personal in a recorded case")
            self.assertNotIn("/Users/", json.dumps(c), name)

    def test_each_case_classified_with_its_usage(self):
        for name, (ending, cost, toks, model) in EXPECTED.items():
            with self.subTest(case=name):
                c = case(name)
                att = replay(c)
                end = r.classify(att, c["schema"])
                self.assertEqual(end.ending, ending)
                self.assertEqual(att.usage["costUsd"], cost)
                self.assertEqual((att.usage["tokens"]["input"], att.usage["tokens"]["output"],
                                  att.usage["tokens"]["cache"]), toks)
                self.assertEqual(att.usage["model"], model)
                self.assertEqual(att.usage["seconds"], 1.5)
                self.assertEqual(att.usage["billing"], "unknown")
                if c["output"] is not None:
                    self.assertEqual(att.session, c["output"]["session_id"])

    def test_the_answers_and_reasons(self):
        self.assertEqual(r.classify(replay(case("success")), case("success")["schema"]).result, {"ok": True})
        self.assertEqual(r.classify(replay(case("nudged")), case("nudged")["schema"]).result, {"colour": "blue"})
        denied = r.classify(replay(case("permission-denial")), case("permission-denial")["schema"])
        self.assertIn("Write", denied.reason)
        self.assertIn("/tmp/repo/b.txt", denied.reason)
        self.assertEqual(denied.result["done"], False, "the agent's own account reaches the loop (#a93)")
        for name in ("prose-question", "schema-failure"):
            self.assertEqual(r.classify(replay(case(name)), case(name)["schema"]).nudge, r.PROSE_NUDGE, name)
        error = r.classify(replay(case("error")), case("error")["schema"])
        self.assertIn("api_error", error.reason)
        self.assertIn("no-such-model-xyz", error.reason)
        self.assertNotIn("success", error.reason)

    def test_billing_follows_the_api_key_then_the_setting(self):
        self.assertEqual(rc.billing({"ANTHROPIC_API_KEY": "k"}, "subscription"), "api")
        self.assertEqual(rc.billing({}, "subscription"), "subscription")
        self.assertEqual(rc.billing({"ANTHROPIC_API_KEY": ""}, None), "unknown")
        self.assertEqual(rc.billing({}, "nonsense"), "unknown")
        self.assertEqual(replay(case("success"), "api").usage["billing"], "api")

    def test_billing_is_what_the_credentials_claude_code_uses_say(self):
        """docs/SPEC.md §6.9 "Billing": a login token is the subscription, an API key the API, a cloud
        provider the API; a gateway's token, or no credential in the environment, can't be told, so the
        setting decides, else `unknown` (docs/proposals/runner-benchmark.md build step 1)."""
        token = {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-x"}
        self.assertEqual(rc.billing(token, None), "subscription")
        self.assertEqual(rc.billing(token, "api"), "subscription", "what the environment says comes first")
        self.assertEqual(rc.billing({**token, "ANTHROPIC_API_KEY": "k"}, None), "api", "Claude Code takes the key first")
        self.assertEqual(rc.billing({"CLAUDE_CODE_USE_BEDROCK": "1", **token}, None), "api")
        self.assertEqual(rc.billing({"CLAUDE_CODE_USE_VERTEX": "true"}, None), "api")
        self.assertEqual(rc.billing({"CLAUDE_CODE_USE_BEDROCK": "0", **token}, None), "subscription")
        self.assertEqual(rc.billing({"ANTHROPIC_AUTH_TOKEN": "g", "ANTHROPIC_API_KEY": "k", **token}, None), "unknown")
        self.assertEqual(rc.billing({"ANTHROPIC_AUTH_TOKEN": "g"}, "api"), "api")
        self.assertEqual(rc.billing({"CLAUDE_CODE_OAUTH_TOKEN": ""}, None), "unknown")
        self.assertEqual(rc.billing({"HOME": "/home/someone"}, None), "unknown", "a stored login isn't read")
        self.assertIsNone(rc.detected_billing({}))

    def test_an_api_key_helper_outranks_the_login_token(self):
        """An `apiKeyHelper` in the project's Claude Code settings comes before CLAUDE_CODE_OAUTH_TOKEN in
        Claude Code's order, so the token tells nothing then (assumed 2026-12-31, not confirmed;
        docs/assumptions/runner-benchmark.md)."""
        token = {"CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-x"}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertEqual(rc.billing(token, None, root), "subscription", "no settings: the token decides")
            (root / ".claude").mkdir()
            for name in ("settings.json", "settings.local.json"):
                f = root / ".claude" / name
                f.write_text('{"apiKeyHelper": "/bin/get-key"}', encoding="utf-8")
                self.assertTrue(rc.has_key_helper(root), name)
                self.assertIsNone(rc.detected_billing(token, root), name)
                self.assertEqual(rc.billing(token, None, root), "unknown", name)
                self.assertEqual(rc.billing(token, "api", root), "api", "the setting decides then")
                self.assertEqual(rc.billing({**token, "ANTHROPIC_API_KEY": "k"}, None, root), "api")
                f.unlink()
            for text in ('{"apiKeyHelper": ""}', "[1]", "{not json", '{"model": "x"}'):
                (root / ".claude" / "settings.json").write_text(text, encoding="utf-8")
                self.assertFalse(rc.has_key_helper(root), text)
                self.assertEqual(rc.billing(token, None, root), "subscription", text)
        self.assertFalse(rc.has_key_helper(None))
        self.assertEqual(rc.billing(token, None), "subscription", "no project: the token decides")

    def test_the_runner_reads_the_helper_from_the_nodes_project(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".claude").mkdir()
            (root / ".claude" / "settings.json").write_text('{"apiKeyHelper": "k.sh"}', encoding="utf-8")
            runner = rc.ClaudeCodeRunner(executable="no-such-claude-xyz",
                                         env={"CLAUDE_CODE_OAUTH_TOKEN": "t", "PATH": d}, plugin_dir=PLUGIN, root=root)
            att = runner.attempt("reviewer", "p", None, root, None, r.Limits(), None)
            self.assertEqual(att.usage["billing"], "unknown")

    def test_the_billing_setting_is_read_from_the_project_settings(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(rc.setting_billing(root))
            (root / ".claude" / "review").mkdir(parents=True)
            settings = root / ".claude" / "review" / "project.yaml"
            settings.write_text("runners:\n  claude-code:\n    billing: subscription\n", encoding="utf-8")
            self.assertEqual(rc.setting_billing(root), "subscription")
            settings.write_text("runners:\n  claude-code:\n    billing: free\n", encoding="utf-8")
            self.assertIsNone(rc.setting_billing(root))
            settings.write_text("runners: [1, 2]\n", encoding="utf-8")
            self.assertIsNone(rc.setting_billing(root))
            settings.write_text("runners: {unclosed\n", encoding="utf-8")
            self.assertIsNone(rc.setting_billing(root), "an unreadable settings file is no setting")


class TestReadOutput(unittest.TestCase):
    def test_no_json_is_an_error_naming_stderr_unless_a_limit_ended_it(self):
        att = rc.read_output("", "boom: not logged in")
        self.assertEqual(r.classify(att, None).ending, "error")
        self.assertIn("not logged in", att.error)
        self.assertEqual(r.classify(rc.read_output("", "", "idle"), None).ending, "idle")
        self.assertEqual(r.classify(rc.read_output("garbage {", ""), None).ending, "error")

    def test_the_result_line_is_found_after_other_output(self):
        line = json.dumps(case("success")["output"])
        att = rc.read_output(f"a warning\n{line}\n")
        self.assertEqual(att.answer, {"ok": True})

    def test_a_result_with_no_structured_output_is_parsed_as_text(self):
        att = rc.read_output(json.dumps({"type": "result", "result": '{"ok": true}', "is_error": False}))
        self.assertEqual(r.classify(att, {"type": "object", "required": ["ok"]}).result, {"ok": True})

    def test_odd_values_are_unknown_never_guessed(self):
        att = rc.read_output(json.dumps({"type": "result", "result": 3, "usage": {"input_tokens": "2"},
                                         "total_cost_usd": True, "modelUsage": [], "session_id": "",
                                         "permission_denials": ["x"], "subtype": None}))
        self.assertEqual(att.usage["tokens"], {"input": None, "output": None, "cache": None})
        self.assertIsNone(att.usage["costUsd"])
        self.assertIsNone(att.usage["model"])
        self.assertIsNone(att.session)
        self.assertEqual(att.denied, [])
        self.assertEqual(att.text, "")

    def test_the_model_is_the_one_that_cost_most(self):
        self.assertEqual(rc.model_of({"a": {"costUSD": 0.1}, "b": {"costUSD": 0.3}, "c": {}}), "b")
        self.assertEqual(rc.model_of({"a": {}, "b": {}}), "a")
        self.assertIsNone(rc.model_of({}))

    def test_an_error_subtype_without_is_error_is_an_error(self):
        att = rc.read_output(json.dumps({"type": "result", "subtype": "error_max_turns", "is_error": False,
                                         "terminal_reason": "max_turns"}))
        self.assertEqual(r.classify(att, None).ending, "error")
        self.assertIn("error_max_turns, max_turns", att.error)


class TestNodeEnv(unittest.TestCase):
    def test_the_leaks_are_dropped_and_the_login_kept(self):
        env = {"GIT_DIR": "/elsewhere/.git", "GIT_INDEX_FILE": "i", "CLAUDE_PROJECT_DIR": "/primary",
               "CLAUDE_CODE_OAUTH_TOKEN": "t", "HOME": "/home/runner", "CLAUDE_CONFIG_DIR": "/cfg",
               "ANTHROPIC_API_KEY": "k", "PATH": "/bin"}
        out = rc.node_env(env)
        self.assertEqual(out, {"CLAUDE_CODE_OAUTH_TOKEN": "t", "HOME": "/home/runner", "CLAUDE_CONFIG_DIR": "/cfg",
                               "ANTHROPIC_API_KEY": "k", "PATH": "/bin"})
        self.assertIn("GIT_DIR", env, "the caller's environment is left as it was")

    def test_the_leaks_are_the_runs(self):
        from discipline import run  # noqa: PLC0415  (the run module, only to compare its leaks)
        from discipline import worktrees  # noqa: PLC0415  (where the one definition is)
        self.assertEqual(set(rc.LEAKS), set(run.ENV_LEAKS))
        self.assertIs(rc.LEAKS, worktrees.ENV_LEAKS, "one definition, not a copy")
        self.assertIs(run.ENV_LEAKS, worktrees.ENV_LEAKS, "one definition, not a copy")


class TestSubprocess(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.work = self.tmp / "work"
        self.work.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def runner(self, stub: Stub, **env) -> rc.ClaudeCodeRunner:
        return rc.ClaudeCodeRunner(env={**stub.env, **env})

    def test_a_success_through_the_stub(self):
        stub = Stub(self.tmp, "success")
        out = self.runner(stub).run("reviewer", "the prompt\nwith lines", case("success")["schema"], self.work,
                                    limits=r.Limits(poll=0.1))
        self.assertEqual((out["ending"], out["result"]), ("ok", {"ok": True}))
        self.assertEqual(out["usage"]["costUsd"], 0.00257464)
        self.assertEqual(out["usage"]["model"], HAIKU)
        self.assertEqual(out["usage"]["billing"], "unknown")
        self.assertGreater(out["usage"]["seconds"], 0)
        (call,) = stub.calls()
        self.assertEqual(call["stdin"], "the prompt\nwith lines")
        self.assertNotIn("the prompt\nwith lines", call["argv"])
        self.assertEqual(Path(call["cwd"]).resolve(), self.work.resolve())
        self.assertEqual(call["argv"][call["argv"].index("--agent") + 1], "discipline:review-reader")
        self.assertIn("--disallowedTools", call["argv"])
        self.assertIn("exited", [e["event"] for e in out["events"]])

    def test_a_nudge_resumes_the_session(self):
        stub = Stub(self.tmp, "prose-question", "nudged")
        out = self.runner(stub).run("builder", "pick", case("nudged")["schema"], self.work, model="haiku",
                                    limits=r.Limits(poll=0.1))
        self.assertEqual((out["ending"], out["result"]), ("ok", {"colour": "blue"}))
        first, second = stub.calls()
        self.assertNotIn("--resume", first["argv"])
        session = case("prose-question")["output"]["session_id"]
        self.assertEqual(second["argv"][second["argv"].index("--resume") + 1], session)
        self.assertEqual(second["stdin"], r.PROSE_NUDGE)
        self.assertEqual(second["argv"][second["argv"].index("--model") + 1], "haiku")
        self.assertEqual(out["usage"]["costUsd"], 0.005279370000000001 + 0.005664110000000001)
        self.assertEqual([e["event"] for e in out["events"]].count("nudged"), 1)

    def test_two_nudges_then_a_flake(self):
        stub = Stub(self.tmp, "prose-question")
        out = self.runner(stub).run("fixer", "pick", case("prose-question")["schema"], self.work,
                                    limits=r.Limits(poll=0.1))
        self.assertEqual(out["ending"], "flake")
        self.assertEqual(len(stub.calls()), 3)

    def test_a_permission_denial_is_never_nudged(self):
        """The recorded denial: the agent answers after it, so the attempt is ok with the denial named and its
        answer kept (docs/assumptions/dag-runner.md#a93; it was `permission-denied` before), in one call."""
        stub = Stub(self.tmp, "permission-denial")
        out = self.runner(stub).run("builder", "write", case("permission-denial")["schema"], self.work,
                                    limits=r.Limits(poll=0.1))
        self.assertEqual(out["ending"], "ok")
        self.assertIn("permission denied: Write", out["reason"])
        self.assertEqual(out["result"]["done"], False)
        self.assertEqual(len(stub.calls()), 1)

    def test_the_api_key_bills_to_the_api(self):
        stub = Stub(self.tmp, "success")
        out = self.runner(stub, ANTHROPIC_API_KEY="k").run("builder", "p", None, self.work, limits=r.Limits(poll=0.1))
        self.assertEqual(out["usage"]["billing"], "api")
        out = rc.ClaudeCodeRunner(env=stub.env, billing="subscription").run("builder", "p", None, self.work,
                                                                            limits=r.Limits(poll=0.1))
        self.assertEqual(out["usage"]["billing"], "subscription")

    def test_the_login_token_and_home_reach_every_node_and_bill_to_the_subscription(self):
        """docs/proposals/runner-benchmark.md build step 1: in darkbench's container the login is a token in
        the environment and `HOME` is outside the work; each attempt's claude gets both (the nudge's too),
        never the GIT_* or CLAUDE_PROJECT_DIR that would point it elsewhere."""
        stub = Stub(self.tmp, "prose-question", "nudged")
        home = self.tmp / "home"
        home.mkdir()
        runner = self.runner(stub, CLAUDE_CODE_OAUTH_TOKEN="sk-ant-oat01-token", HOME=str(home),
                             GIT_DIR=str(self.tmp / "other.git"), CLAUDE_PROJECT_DIR=str(self.tmp))
        out = runner.run("builder", "pick", case("nudged")["schema"], self.work, limits=r.Limits(poll=0.1))
        self.assertEqual(out["ending"], "ok")
        self.assertEqual(out["usage"]["billing"], "subscription")
        calls = stub.calls()
        self.assertEqual(len(calls), 2)
        for call in calls:
            self.assertEqual(call["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "sk-ant-oat01-token")
            self.assertEqual(call["env"]["HOME"], str(home))
            self.assertNotIn("GIT_DIR", call["env"])
            self.assertNotIn("CLAUDE_PROJECT_DIR", call["env"])
            self.assertEqual(Path(call["cwd"]).resolve(), self.work.resolve())

    def test_no_tty_is_needed(self):
        """The runner started with no terminal at all (standard input from /dev/null, output to pipes, a
        session of its own, as in a container or under a detached run): claude gets no TTY and the attempt
        ends as it does at a terminal."""
        stub = Stub(self.tmp, "success")
        script = (f"import json, sys; sys.path.insert(0, {str(PLUGIN / 'src')!r})\n"
                  "from pathlib import Path\n"
                  "from discipline import runner_claude as rc, runners as r\n"
                  f"out = rc.ClaudeCodeRunner(env={{**{stub.env!r}, 'CLAUDE_CODE_OAUTH_TOKEN': 't'}}).run("
                  f"'reviewer', 'p', {case('success')['schema']!r}, Path({str(self.work)!r}), limits=r.Limits(poll=0.1))\n"
                  "print(json.dumps({'ending': out['ending'], 'billing': out['usage']['billing']}))\n")
        ran = subprocess.run([sys.executable, "-c", script], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             start_new_session=True, timeout=120, check=False)
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(json.loads(ran.stdout.strip().splitlines()[-1]), {"ending": "ok", "billing": "subscription"})
        (call,) = stub.calls()
        self.assertEqual(call["tty"], [False, False, False])
        self.assertFalse(call["terminal"], "claude has no controlling terminal")

    def test_a_run_past_its_ceiling_is_ended(self):
        stub = Stub(self.tmp, "timeout")
        out = self.runner(stub).run("builder", "p", None, self.work,
                                    limits=r.Limits(idle=30, ceiling=0.5, poll=0.1, grace=2))
        self.assertEqual(out["ending"], "ceiling")
        self.assertIn("over-ceiling", [e["event"] for e in out["events"]])
        self.assertLess(out["usage"]["seconds"], 30)

    def test_a_missing_executable_is_an_error_naming_it(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        runner = rc.ClaudeCodeRunner(env={"PATH": str(empty)})
        out = runner.run("builder", "p", None, self.work)
        self.assertEqual(out["ending"], "error")
        self.assertIn("claude executable was not found", out["reason"])
        self.assertEqual(runner.calls, [])
        out = rc.ClaudeCodeRunner(executable="claude-nope", env={"PATH": str(empty)}).run("builder", "p", None, self.work)
        self.assertIn("claude-nope", out["reason"])

    def test_an_unknown_role_is_an_error_before_anything_runs(self):
        stub = Stub(self.tmp, "success")
        out = self.runner(stub).run("reveiwer", "p", None, self.work)
        self.assertEqual(out["ending"], "error")
        self.assertIn("reveiwer", out["reason"])
        self.assertEqual(stub.calls(), [])

    def test_the_plugin_comes_from_plugin_root_and_must_be_loadable(self):
        # Regression (records#2): `--plugin-dir` was `__file__.parents[2]`, which outside a checkout (a wheel)
        # is no plugin at all, and ignored DISCIPLINE_PLUGIN_ROOT; the node then ran without its agent and
        # the guard hooks, and nothing said so.
        bare = self.tmp / "bare"
        (bare / "agents").mkdir(parents=True)
        stub = Stub(self.tmp, "success")
        runner = self.runner(stub, DISCIPLINE_PLUGIN_ROOT=str(bare))
        out = runner.run("builder", "p", None, self.work)
        self.assertEqual(out["ending"], "error")
        self.assertIn(str(bare), out["reason"])
        self.assertIn("DISCIPLINE_PLUGIN_ROOT", out["reason"])
        self.assertIn(".claude-plugin/plugin.json", out["reason"])
        self.assertEqual((stub.calls(), runner.calls), ([], []))

        (bare / ".claude-plugin").mkdir()
        (bare / ".claude-plugin" / "plugin.json").write_text("{}", encoding="utf-8")
        (bare / "hooks").mkdir()
        out = self.runner(stub, DISCIPLINE_PLUGIN_ROOT=str(bare)).run("builder", "p", None, self.work,
                                                                       limits=r.Limits(poll=0.1))
        self.assertEqual(out["ending"], "ok")
        (call,) = stub.calls()
        self.assertEqual(call["argv"][call["argv"].index("--plugin-dir") + 1], str(bare))
        self.assertEqual(rc.plugin_folder({}), PLUGIN)  # no setting: the checkout this test runs from

    def test_an_explicit_plugin_dir_is_checked_too(self):
        stub = Stub(self.tmp, "success")
        out = rc.ClaudeCodeRunner(env=stub.env, plugin_dir=self.tmp).run("builder", "p", None, self.work)
        self.assertEqual(out["ending"], "error")
        self.assertIn(str(self.tmp), out["reason"])
        self.assertEqual(stub.calls(), [])

    def test_a_bad_billing_is_refused(self):
        with self.assertRaises(r.RunnerError):
            rc.ClaudeCodeRunner(billing="free")


class TestHeadlessRun(unittest.TestCase):
    def test_run_build_foreground_json_with_no_terminal_ends_with_one_result(self):
        """docs/proposals/runner-benchmark.md build step 1: `run build --foreground --json` as a container
        starts it (no TTY: standard input from /dev/null, a session of its own, no TERM, `HOME` outside the
        work) ends with exit 0 and its result as the last line of standard output. The fake runner plays
        the agents; the adapter's own headless path is TestSubprocess.test_no_tty_is_needed."""
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from test_run_build import CLEAN, RunRepo, builds  # noqa: PLC0415  (the run tests' repository)
        from test_team import DISCIPLINE, clean_env  # noqa: PLC0415
        repo = RunRepo()
        self.addCleanup(repo.close)
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "script.json"
            script.write_text(json.dumps({"builder": [*builds("invoicing/01"), *builds("invoicing/02")],
                                          "reviewer": [CLEAN] * 6}), encoding="utf-8")
            home = Path(d) / "home"
            home.mkdir()
            env = {**clean_env(), r.FAKE_ENV: "1", r.FAKE_SCRIPT_ENV: str(script), "HOME": str(home),
                   "CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-token"}
            for name in ("TERM", "COLUMNS", "LINES"):
                env.pop(name, None)
            ran = subprocess.run([DISCIPLINE, "run", "build", "--foreground", "--json"], cwd=repo.root, env=env,
                                 stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True,
                                 timeout=300, check=False)
        self.assertEqual(ran.returncode, 0, ran.stderr + ran.stdout)
        out = json.loads(ran.stdout.strip().splitlines()[-1])
        self.assertEqual(out["committed"], ["invoicing/01", "invoicing/02"])
        self.assertTrue(out["runId"])


if __name__ == "__main__":
    unittest.main()
