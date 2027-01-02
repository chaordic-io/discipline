"""The read-only hook (hooks/readonly_guard.py): reviewers can't write; nobody else is affected."""
import importlib.util
import json
import re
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
RUN_COMMANDS = ("discipline run build", "discipline run build --proposal dag-runner", "discipline run review --foreground",
                "discipline run stop 3", "discipline run resume 3", "discipline run deliver 3", "discipline run doctor",
                "plugins/discipline/bin/discipline run review", "discipline tasks list; discipline run deliver 3")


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

    def test_config_migrate_is_denied_to_the_reader_but_its_dry_run_is_not(self):
        """Review finding cli#1: `discipline config migrate` writes the YAML configs and deletes the JSON
        ones; `--dry-run` only prints what it would do."""
        for cmd in ("discipline config migrate", "plugins/discipline/bin/discipline config migrate",
                    "discipline config migrate --dry-run; discipline config migrate",
                    "discipline config migrate | echo --dry-run",
                    # Review finding delta1#1: a newline, a comment or a substitution hides the flag from the command.
                    "discipline config migrate\necho --dry-run", "discipline config migrate # --dry-run",
                    "discipline config migrate $(echo --dry-run)", "discipline config migrate `echo --dry-run`"):
            self.assertTrue(self.denied(bash(cmd)), cmd)
        for cmd in ("discipline config migrate --dry-run", "discipline config --help"):
            self.assertFalse(self.denied(bash(cmd)), cmd)

    def test_migrate_is_denied_to_the_reader_but_its_dry_run_and_help_are_not(self):
        """Review finding cli#1 (migrate): `discipline migrate` moves the configs, the review records and
        CLAUDE.md with `git mv`, rewrites files and stages them; `--dry-run` and `--help` only print."""
        for cmd in ("discipline migrate", "plugins/discipline/bin/discipline migrate",
                    "discipline migrate && make check", "discipline migrate | echo --dry-run",
                    "discipline migrate\necho --dry-run", "discipline migrate # --help",
                    "discipline migrate $(echo --dry-run)"):
            self.assertTrue(self.denied(bash(cmd)), cmd)
        for cmd in ("discipline migrate --dry-run", "discipline migrate --help"):
            self.assertFalse(self.denied(bash(cmd)), cmd)

    def test_run_commands_are_denied_to_the_reader(self):
        """Review finding cli#1 (run 1798700190675): `discipline run` makes worktrees and branches, starts
        agents, signals processes, merges and pushes; only its help is left to the reader."""
        for cmd in RUN_COMMANDS:
            self.assertTrue(self.denied(bash(cmd)), cmd)
        for cmd in ("discipline run --help", "discipline review status"):
            self.assertFalse(self.denied(bash(cmd)), cmd)

    def test_pipelines_init_is_denied_to_the_reader_but_show_and_diff_are_not(self):
        """Review finding cli#1 (run 1798687951658): `discipline pipelines init` writes
        .discipline/pipelines/*.yaml; `show` and `diff` only read."""
        for cmd in ("discipline pipelines init", "plugins/discipline/bin/discipline pipelines init",
                    "discipline pipelines show; discipline pipelines init"):
            self.assertTrue(self.denied(bash(cmd)), cmd)
        for cmd in ("discipline pipelines show", "discipline pipelines show build",
                    "discipline pipelines diff --default", "discipline pipelines diff --default review",
                    "discipline pipelines --help"):
            self.assertFalse(self.denied(bash(cmd)), cmd)

    def test_review_cover_is_denied_to_the_reader_but_its_dry_run_is_not(self):
        """Review finding review-loop#2: `discipline review cover` adds paths to the units file, the config
        that decides what a reviewer's own unit holds; `--dry-run` only prints what it would add."""
        for cmd in ("discipline review cover", "discipline review cover src/a.go --unit core",
                    "plugins/discipline/bin/discipline review cover --json",
                    "discipline review cover --dry-run; discipline review cover",
                    "discipline review cover | echo --dry-run",
                    # Review finding delta1#1: a newline, a comment or a substitution hides the flag from the command.
                    "discipline review cover\necho --dry-run", "discipline review cover # --dry-run",
                    "discipline review cover $(echo --dry-run)", "discipline review cover `echo --dry-run`"):
            self.assertTrue(self.denied(bash(cmd)), cmd)
        for cmd in ("discipline review cover --dry-run", "discipline review cover src/a.go --unit core --dry-run --json",
                    "discipline review status"):
            self.assertFalse(self.denied(bash(cmd)), cmd)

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

    def test_a_task_owning_a_config_owns_its_other_name(self):
        # Regression (review records#1): `tasks built` accepts units.yaml for a task owning units.json
        # (`tasks.owned`), but the guard compared the raw names and refused the edit.
        task = self.root / ".claude" / "build" / "task.json"
        task.write_text(json.dumps({"id": "invoicing/02", "owns": ["src/billing/", ".claude/review/units.json"]}))
        for rel in (".claude/review/units.json", ".claude/review/units.yaml"):
            self.assertIsNone(self.edit(rel), rel)
        for rel in (".claude/review/project.yaml", ".claude/review/units.yml", ".agents/profile.yaml"):
            self.assertIsNotNone(self.edit(rel), rel)
        task.write_text(json.dumps({"id": "invoicing/02", "owns": [".agents/profile.yaml"]}))
        self.assertIsNone(self.edit(".agents/profile.json"))

    def test_the_guards_config_names_are_the_clis(self):
        sys.path.insert(0, str(PLUGIN / "src"))
        from discipline import config
        self.assertEqual(guard.CONFIG_BASES, tuple(config.CONFIGS.values()))
        for base in guard.CONFIG_BASES:
            self.assertEqual(guard.config_alike(base + ".json"), config.alike(base + ".json"))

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

    def test_config_migrate_is_denied_to_a_builder_and_a_slicing_but_its_dry_run_is_not(self):
        """Review finding cli#1: it deletes configs outside a task's paths."""
        for command in ("discipline config migrate", "discipline config migrate && make check",
                        # Review finding delta1#1: the flag after a newline or a comment isn't the command's.
                        "discipline config migrate\necho --dry-run", "discipline config migrate # --dry-run"):
            self.assertTrue(self.denied(command), command)
            self.assertTrue(self.slicer(command), command)
        self.assertFalse(self.denied("discipline config migrate --dry-run"))
        self.slicing()
        self.assertTrue(self.slicer("discipline config migrate"))
        self.assertFalse(self.slicer("discipline config migrate --dry-run"))

    def test_migrate_is_denied_to_a_builder_and_a_slicing_but_its_dry_run_and_help_are_not(self):
        """Review finding cli#1 (migrate): it runs `git mv` and stages files outside a task's paths."""
        for command in ("discipline migrate", "discipline migrate && make check", "discipline migrate # --dry-run"):
            self.assertTrue(self.denied(command), command)
        for command in ("discipline migrate --dry-run", "discipline migrate --help"):
            self.assertFalse(self.denied(command), command)
        self.slicing()
        for command in ("discipline migrate", "discipline migrate\necho --dry-run"):
            self.assertTrue(self.slicer(command), command)
        for command in ("discipline migrate --dry-run", "discipline migrate --help"):
            self.assertFalse(self.slicer(command), command)

    def test_run_commands_are_denied_to_a_builder_and_a_slicing(self):
        """Review finding cli#1 (run 1798700190675): a builder or a slicer may not start, stop, resume or
        deliver runs, nor probe runners in a throwaway worktree."""
        for command in RUN_COMMANDS:
            self.assertTrue(self.denied(command), command)
        self.assertFalse(self.denied("discipline run --help"))
        self.slicing()
        for command in RUN_COMMANDS:
            self.assertTrue(self.slicer(command), command)
        self.assertFalse(self.slicer("discipline run --help"))

    def test_pipelines_init_is_denied_to_a_builder_and_a_slicing_but_show_and_diff_are_not(self):
        """Review finding cli#1 (run 1798687951658): it writes pipeline files outside a task's paths."""
        allowed = ("discipline pipelines show", "discipline pipelines diff --default build")
        self.assertTrue(self.denied("discipline pipelines init"))
        for command in allowed:
            self.assertFalse(self.denied(command), command)
        self.slicing()
        self.assertTrue(self.slicer("discipline pipelines init"))
        for command in allowed:
            self.assertFalse(self.slicer(command), command)

    def test_review_cover_is_allowed_to_a_builder_and_a_repairer_but_not_to_a_slicing(self):
        """docs/proposals/tasks-cover-their-files.md §3.5: `tasks built` names `discipline review cover <file>
        --unit <id>` when it can't choose a unit for a file the task added, and the builder (or the repairer,
        the same agent type resumed) runs it; no BUILDER_BASH pattern matches it. Editing the units files
        themselves stays outside the task's paths, and a slicing writes tasks, never units."""
        commands = ("discipline review cover", "discipline review cover src/billing/feed.py --unit billing",
                    "plugins/discipline/bin/discipline review cover src/billing/feed.py --unit billing --json")
        for command in commands:
            self.assertFalse(self.denied(command), command)  # the builder, and the repairer resumed with --resume
            self.assertFalse(any(re.search(p, command) for p, _ in guard.BUILDER_BASH), command)
        for rel in (".claude/review/units.yaml", ".claude/review/units.json"):
            for tool in ("Edit", "Write"):
                out = self.edit(rel, tool)
                self.assertIsNotNone(out, (rel, tool))
                self.assertIn("outside what task invoicing/02 owns", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.slicing()
        for command in (*commands, "discipline review cover # --dry-run", "discipline review cover\necho --dry-run"):
            self.assertTrue(self.slicer(command), command)
        self.assertFalse(self.slicer("discipline review cover --dry-run"))

    def denied(self, command: str) -> bool:
        out = guard.decide(bash(command, "discipline:builder"))
        return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    def slicing(self) -> None:
        """The task file `discipline build prepare --slice invoicing` writes."""
        (self.root / ".claude" / "build" / "task.json").write_text(json.dumps(
            {"id": "slice invoicing", "slice": "invoicing", "owns": ["docs/tasks/invoicing/", "docs/proposals/invoicing.md"]}))

    def slicer(self, command: str) -> bool:
        out = guard.decide({**bash(command, "discipline:builder"), "cwd": str(self.root)})
        return bool(out) and out["hookSpecificOutput"]["permissionDecision"] == "deny"

    def test_a_slicing_edits_only_the_proposals_task_folder_and_its_file(self):
        """docs/proposals/accept-to-build.md §3.3: confined to docs/tasks/<name>/ and the proposal's file, not
        the rest of docs/ a builder may change."""
        self.slicing()
        for rel in ("docs/tasks/invoicing/01-numbers.md", "docs/proposals/invoicing.md"):
            self.assertIsNone(self.edit(rel), rel)
        for rel in ("docs/SPEC.md", "docs/tasks/billing/01-x.md", "docs/tasks/invoicing-v2/01-x.md", "docs/proposals/billing.md",
                    "docs/proposals/invoicing.md.bak", "docs/decisions/2026-12-16-x.md", "src/billing/x.py", ".agents/STATUS.md"):
            out = self.edit(rel)
            self.assertIsNotNone(out, rel)
            self.assertIn("outside what the slicing of invoicing may change", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_a_slicing_that_names_everything_is_still_confined(self):
        (self.root / ".claude" / "build" / "task.json").write_text(json.dumps({"id": "slice x", "slice": "x", "owns": ["", "."]}))
        self.assertIsNotNone(self.edit("src/a.py"))

    def test_a_slicing_runs_tasks_new_and_proposals_return_for_its_proposal_only(self):
        self.slicing()
        for command in ('discipline tasks new "Numbers" --proposal invoicing --owns src/billing/',
                        "plugins/discipline/bin/discipline tasks new X --proposal=docs/proposals/invoicing.md --draft",
                        "discipline proposals return invoicing --reason 'Build step 2: what done looks like'",
                        "discipline tasks list --proposal invoicing", "discipline check", "discipline doc tasks",
                        "discipline proposals list", "git diff", "git status"):
            self.assertFalse(self.slicer(command), command)
        for command in ("discipline tasks new X --proposal billing --owns src/", "discipline proposals return billing --reason x",
                        "discipline proposals accept invoicing --by maintainer", "discipline tasks set invoicing/01 ready",
                        "discipline tasks start invoicing/01", "discipline build integrate --slice invoicing --commit",
                        "discipline decisions new X --kind technical --by agent", "discipline assumptions add Q --option a --option b",
                        "discipline review mark x:y", "discipline work", "git commit -m x", "git push",
                        # every spelling argparse accepts for another proposal (review-loop#1): a repeated flag (the
                        # last wins), a shortened flag, a flag before the name, `--`, and a second command on a new line
                        "discipline tasks new X --proposal invoicing --proposal billing",
                        "discipline tasks new X --prop billing", "discipline tasks new X --pro=billing --owns src/",
                        "discipline proposals return --reason x billing", "discipline proposals return --r=x -- billing",
                        "discipline proposals return invoicing --reason x billing",
                        "discipline tasks new X --proposal invoicing\ndiscipline tasks new Y --proposal billing",
                        "discipline tasks new X --proposal $P", "discipline tasks new X --proposal 'invoicing",
                        "bash -c 'discipline tasks new X --proposal billing'",
                        # a `#` comment hiding the lines after it, and a wrapped invocation beside a readable one
                        # (review finding open#1)
                        "discipline tasks new X --proposal invoicing # note\ndiscipline tasks new Y --proposal billing",
                        "discipline tasks new X --proposal invoicing\n#c\ndiscipline proposals return billing --reason x",
                        'discipline tasks new X --proposal invoicing; bash -c "discipline tasks new Y --proposal billing"',
                        'discipline tasks new X --proposal invoicing; eval "discipline proposals return billing --reason x"',
                        # an invocation the raw-text count misses can't balance a wrapped one (review delta1#1)
                        'discipline \'tasks\' new X --proposal invoicing; bash -c "discipline tasks new Y --proposal billing"',
                        'discipline tasks \\\nnew X --proposal invoicing; eval "discipline proposals return billing --reason x"',
                        'bash -c "discipline \'tasks\' new Y --proposal billing"',
                        "sh -c 'discipline tasks new Y --proposal invoicing'"):
            self.assertTrue(self.slicer(command), command)
        for command in ("discipline tasks new X --owns billing/ --proposal invoicing",
                        "discipline tasks new X --prop invoicing && discipline proposals list",
                        "discipline proposals return --reason billing --question 'which?' invoicing",
                        "discipline proposals return --check=substance invoicing --reason \"a; b\"",
                        "discipline tasks new X --proposal invoicing # the first step\ndiscipline tasks new Y --proposal=invoicing",
                        "discipline tasks new 'Issue #4' --proposal invoicing"):
            self.assertFalse(self.slicer(command), command)
        # an ordinary builder still may not run `tasks new`, nor may one whose task file doesn't read
        for text in (json.dumps({"id": "invoicing/02", "owns": ["src/"]}), "not json", "[]"):
            (self.root / ".claude" / "build" / "task.json").write_text(text)
            self.assertTrue(self.slicer("discipline tasks new X --proposal invoicing --owns src/"), text)
            self.assertTrue(self.slicer("git commit -m x"), text)

    def test_reviewers_are_still_read_only(self):
        self.assertIsNotNone(guard.decide({"tool_name": "Edit", "agent_type": READER, "tool_input": {"file_path": str(self.root / "docs/x.md")}}))


if __name__ == "__main__":
    unittest.main()
