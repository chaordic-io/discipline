"""The read-only hook (hooks/readonly_guard.py): reviewers can't write; nobody else is affected."""
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
GUARD = PLUGIN / "hooks" / "readonly_guard.py"
spec = importlib.util.spec_from_file_location("readonly_guard", GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

READER = "discipline:review-reader"


def bash(command: str, agent: str = READER) -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_type": agent, "tool_input": {"command": command}}


class GuardTest(unittest.TestCase):
    def denied(self, event: dict) -> bool:
        out = guard.decide(event)
        return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    def test_edit_tools_are_denied_to_the_reader_only(self):
        for tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            self.assertTrue(self.denied({"tool_name": tool, "agent_type": READER}), tool)
            self.assertFalse(self.denied({"tool_name": tool, "agent_type": "discipline:security-auditor"}), tool)
            self.assertFalse(self.denied({"tool_name": tool, "agent_type": "workflow-subagent"}), tool)
            self.assertFalse(self.denied({"tool_name": tool}), tool)  # the main session

    def test_writing_bash_is_denied(self):
        for cmd in [
            "echo hi > notes.txt", "cat a >> b", "ls | tee out.log", "rm -rf src", "mv a b", "cp a b",
            "touch x", "mkdir -p y", "sed -i 's/a/b/' f.go", "perl -pi -e 's/a/b/' f", "git add -A",
            "git commit -m x", "git checkout -- f", "git stash", "git reset --hard", "git clean -fd",
            "npm install left-pad", "pnpm add x", "pip install x", "uv sync", "go mod tidy", "cargo update",
            "eslint --fix src", "prettier --write .", "gofmt -w .", "ruff format", "black src",
            "vitest -u", "jest --updateSnapshot", "go test ./... -update",
            "discipline review mark a:tests", "discipline review baseline --reason x", "discipline review record x.json", "discipline lenses apply",
            "discipline review requeue --lens gdpr --reason x", "discipline lenses new gdpr --why x",
            "discipline decisions new 'x'", "discipline decisions index", "discipline decisions migrate", "discipline work",
            "discipline decisions confirm x.md --people A", "discipline tasks new 'x' --proposal p --owns src/",
            "discipline tasks start p/01", "discipline tasks built p/01", "discipline tasks set p/01 dropped",
            "discipline assumptions add Q --option a --option b", "discipline assumptions settle p#a1 --decision d.md",
            "cd src && rm x", "find . -name '*.tmp' | xargs rm",
        ]:
            self.assertTrue(self.denied(bash(cmd)), cmd)

    def test_reading_bash_is_allowed(self):
        for cmd in [
            "git diff HEAD~1", "git log --oneline -5", "git show HEAD:src/a.go", "grep -rn TODO src",
            "cat src/a.go", "ls -la", "go test ./internal/auth/...", "npx vitest run src/x.test.ts",
            "pytest -q tests/test_a.py 2>&1 | tail -20", "discipline review show auth", "discipline review diff",
            "discipline review checklist security", "discipline doc engineering", "npm audit --omit=dev",
            "discipline decisions search rounding", "discipline decisions list --kind technical --area money", "discipline work --list", "discipline assumptions",
            "discipline tasks plan", "discipline tasks list --json", "discipline assumptions list", "discipline assumptions list --json",
            "ruff check src", "black --check src", "echo done", "cat a 2>/dev/null", "go vet ./... 2>&1",
            "wc -l src/*.go > /dev/null", "jq '.a' f.json",
        ]:
            self.assertFalse(self.denied(bash(cmd)), cmd)

    def test_other_agents_bash_is_untouched(self):
        self.assertFalse(self.denied(bash("rm -rf build", agent="workflow-subagent")))
        self.assertFalse(self.denied(bash("git commit -m x", agent=None)))

    def test_build_approve_is_denied_to_every_subagent_and_allowed_in_the_main_session(self):
        """Review finding review-loop#3: an approval is a person's (docs/proposals/gate-speed.md §3.8); any
        subagent could run `discipline build approve` and record it under the git user's name."""
        for agent in ("workflow-subagent", "general-purpose", "discipline:builder", READER):
            for cmd in ("discipline build approve invoicing/01", "cd /r && plugins/discipline/bin/discipline build approve x --by Pat"):
                self.assertTrue(self.denied(bash(cmd, agent=agent)), (agent, cmd))
        self.assertFalse(self.denied(bash("discipline build approve invoicing/01", agent=None)))
        self.assertFalse(self.denied(bash("discipline build commit invoicing/01", agent="workflow-subagent")))

    def test_the_script_never_breaks_a_session(self):
        for stdin in ("", "not json", "[]", json.dumps({"tool_name": "Bash"})):
            r = subprocess.run([sys.executable, str(GUARD)], input=stdin, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, ""), stdin)

    def test_the_script_denies_through_its_output(self):
        r = subprocess.run([sys.executable, str(GUARD)], input=json.dumps(bash("rm x")), capture_output=True, text=True)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))

    def test_hooks_json_points_at_the_guard(self):
        hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"][0]
        self.assertEqual(set(hooks["matcher"].split("|")), guard.EDIT_TOOLS | {"Bash"})
        self.assertEqual(hooks["hooks"][0]["command"], '"${CLAUDE_PLUGIN_ROOT}/hooks/readonly_guard.py"')


class BuilderGuardTest(unittest.TestCase):
    """A builder edits only inside its task (`.claude/build/task.json`) and `docs/`, and never changes the
    loop's state or the repository's history; without a task file it is not restricted."""

    def setUp(self):
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        (self.root / ".claude" / "build").mkdir(parents=True)
        (self.root / ".claude" / "build" / "task.json").write_text(json.dumps({"id": "invoicing/02", "owns": ["src/billing/", "tests/billing"]}))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def edit(self, rel: str, tool: str = "Edit", absolute: bool = True, cwd: str | None = None) -> dict | None:
        path = str(self.root / rel) if absolute else rel
        key = "notebook_path" if tool == "NotebookEdit" else "file_path"
        return guard.decide({"tool_name": tool, "agent_type": "discipline:builder", "cwd": cwd or str(self.root),
                             "tool_input": {key: path}})

    def test_inside_owns_and_docs_is_allowed(self):
        for rel in ("src/billing/numbers.py", "src/billing/deep/x.py", "tests/billing/test_x.py", "docs/SPEC.md",
                    "docs/decisions/2026-12-01-x.md"):
            self.assertIsNone(self.edit(rel), rel)
        self.assertIsNone(self.edit("src/billing/x.py", "Write", absolute=False))
        self.assertIsNone(self.edit("src/billing/n.ipynb", "NotebookEdit"))

    def test_outside_owns_is_denied_with_the_reason(self):
        for rel in ("src/other.py", "src/billingx/y.py", ".agents/STATUS.md", ".claude/review/units.json", "Makefile"):
            out = self.edit(rel)
            self.assertIsNotNone(out, rel)
            self.assertIn("outside what task invoicing/02 owns", out["hookSpecificOutput"]["permissionDecisionReason"])
        out = self.edit("/etc/passwd", absolute=False)
        self.assertIn("outside the repository", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_the_task_file_is_found_from_a_subdirectory(self):
        (self.root / "src" / "billing").mkdir(parents=True)
        self.assertIsNotNone(self.edit("src/other.py", cwd=str(self.root / "src" / "billing")))

    def test_without_a_task_file_a_builder_is_not_restricted(self):
        (self.root / ".claude" / "build" / "task.json").unlink()
        self.assertIsNone(self.edit("src/other.py"))

    def test_commands_that_change_history_or_the_loops_state_are_denied(self):
        for command in ("git commit -m x", "git push", "git stash", "git checkout main", "git reset --hard",
                        "discipline tasks built invoicing/02", "discipline assumptions add Q --option a --option b",
                        "discipline review mark x:y", "discipline build commit invoicing/02"):
            self.assertTrue(self.denied(command), command)
        for command in ("git diff", "git status", "python3 -m unittest", "discipline decisions new X --kind technical --by agent",
                        "discipline tasks list", "make check"):
            self.assertFalse(self.denied(command), command)

    def denied(self, command: str) -> bool:
        out = guard.decide(bash(command, "discipline:builder"))
        return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    def test_reviewers_are_still_read_only(self):
        self.assertIsNotNone(guard.decide({"tool_name": "Edit", "agent_type": READER, "tool_input": {"file_path": str(self.root / "docs/x.md")}}))


if __name__ == "__main__":
    unittest.main()
