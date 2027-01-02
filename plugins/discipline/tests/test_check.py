"""`discipline check` and the command line, run as a real command against throwaway repositories."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import __version__, check, lenses  # noqa: E402
from test_team import clean_env  # noqa: E402

FILLED = {"product": "Invoicing", "kinds": ["web-app"], "languages": ["en"], "interfaces": [],
          "performance": "minor", "data": "customer data", "overrides": {"add": {}, "remove": {}}}


class Repo:
    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, env=clean_env())

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def units(self, units: list, lenses_map: dict | None = None, roots=("src/",), **extra) -> None:
        cfg = {"lenses": lenses_map if lenses_map is not None else ["tests"],
               "globalExclude": [], "roots": list(roots), "units": units, **extra}
        self.write(".claude/review/units.json", json.dumps(cfg))

    def profile(self, **changes) -> None:
        self.write(".agents/profile.json", json.dumps({**FILLED, **changes}))

    def run(self, *args: str, cwd: str = "") -> subprocess.CompletedProcess:
        env = clean_env()
        return subprocess.run([str(PLUGIN / "bin" / "discipline"), *args], cwd=self.root / cwd,
                              capture_output=True, text=True, env=env)

    def check(self, cwd: str = "") -> dict:
        r = self.run("check", "--json", cwd=cwd)
        out = json.loads(r.stdout)
        out["rc"] = r.returncode
        return out

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()

    def tearDown(self):
        self.repo.close()

    def test_without_units_it_says_to_bootstrap(self):
        out = self.repo.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn("no review units configured", out["problems"][0])

    def test_unit_problems(self):
        self.repo.write("src/a/x.txt", "x")
        self.repo.write("src/b/y.txt", "y")
        self.repo.write("src/c/z.txt", "z")
        self.repo.units([
            {"id": "a", "include": ["src/a/**", "src/b/**"], "lenses": ["tests", "speed"], "context": {"contracts": ["api/**"]}},
            {"id": "a", "include": ["src/b/**"], "lenses": ["tests"]},
        ])
        problems = "\n".join(self.repo.check()["problems"])
        self.assertIn("unit id 'a' is used more than once", problems)
        self.assertIn("lenses that are not configured: ['speed']", problems)
        self.assertIn("context for lenses it does not use: ['contracts']", problems)
        self.assertIn("src/b/y.txt belongs to several units", problems)
        self.assertIn("no unit covers (add them to a unit): src/c/z.txt", problems)

    def test_the_yaml_template_profile_is_still_the_template(self):
        # docs/proposals/configs-in-yaml.md §3.1 (configs-in-yaml/05): init copies profile.yaml; its <PROJECT>
        # placeholders and empty kinds are "still the template", as the JSON template's were, before and
        # after init stamps the version into it; its empty `discipline:` asks for no upgrade.
        self.repo.write("src/x.txt", "x")
        self.repo.units([{"id": "all", "include": ["src/**"], "lenses": ["tests"]}])
        template = (PLUGIN / "skills/bootstrap/templates/agents-folder/profile.yaml").read_text()
        for text in (template, template.replace("discipline: ''", f"discipline: '{__version__}'")):
            self.repo.write(".agents/profile.yaml", text)
            out = self.repo.check()
            self.assertEqual((out["rc"], out["problems"]), (0, []), text)
            self.assertEqual([w for w in out["warnings"] if w.startswith("profile: ")],
                             ["profile: .agents/profile.yaml is still the template: fill it in, then `discipline lenses apply`"])

    def test_profile_template_is_a_warning_and_a_filled_profile_must_match_the_units(self):
        self.repo.write("src/x.txt", "x")
        self.repo.units([{"id": "all", "include": ["src/**"], "lenses": ["tests"]}])
        self.repo.write(".agents/profile.json", json.dumps({**FILLED, "product": "<" + "PROJECT>: x", "kinds": []}))
        out = self.repo.check()
        self.assertEqual((out["rc"], out["problems"]), (0, []))
        self.assertIn("still the template", out["warnings"][0])

        self.repo.profile()
        out = self.repo.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn("discipline lenses apply", out["problems"][0])

        applied = self.repo.run("lenses", "apply")
        self.assertEqual(applied.returncode, 0, applied.stderr)
        out = self.repo.check()
        self.assertEqual((out["rc"], out["problems"]), (0, []), out)
        self.assertTrue(any("used by no unit" in w and "simplicity" in w for w in out["warnings"]), out["warnings"])
        units = json.loads((self.repo.root / ".claude/review/units.json").read_text())
        units["units"][0]["lenses"] = list(units["lenses"])
        self.repo.write(".claude/review/units.json", json.dumps(units))
        out = self.repo.check()
        self.assertEqual((out["rc"], out["problems"]), (0, []), out)
        self.assertFalse(any("used by no unit" in w for w in out["warnings"]), out["warnings"])

    def configured(self, **profile) -> None:
        self.repo.profile(**profile)
        chosen = lenses.selected({**FILLED, **profile})
        self.repo.units([{"id": "all", "include": ["src/**", "tests/**", "prompts/**", "evals/**"], "lenses": list(chosen)}],
                        lenses_map=chosen, roots=["src/", "tests/", "prompts/", "evals/"])

    def test_spec_rules_fail_until_pinned(self):
        self.configured(specRules={"tests": ["tests/**"]})
        self.repo.write("docs/SPEC.md", "**R-1** Invoice numbers have no gaps.\n")
        self.repo.write("tests/numbering.txt", "placeholder\n")
        out = self.repo.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn("R-1", out["problems"][0])
        self.repo.write("tests/numbering.txt", "pins R-1\n")
        self.assertEqual(self.repo.check()["rc"], 0)

    def test_ai_eval_facets_fail_until_present(self):
        self.configured(ai=["rag"], aiEvals={"prompts": ["prompts/**"], "evals": "evals/{name}",
                                             "facets": {"prompts/**": ["query", "retrieval", "answer"]}})
        self.repo.write("prompts/answer.md", "Answer from the documents.\n")
        self.repo.write("evals/answer/query.yaml", "[]\n")
        out = self.repo.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn("evals/answer/retrieval", out["problems"][0])
        for facet in ("retrieval", "answer"):
            self.repo.write(f"evals/answer/{facet}.yaml", "[]\n")
        self.assertEqual(self.repo.check()["rc"], 0)

    def test_affected_gate_must_be_a_command(self):
        """docs/proposals/gate-speed.md §3.3: `discipline check` validates the setting's type; unset, null and
        "" are no affected gate."""
        self.configured()
        for value in ("", None, "go test ./... {files}"):
            self.repo.write(".claude/review/project.json", json.dumps({"affectedGate": value}))
            self.assertEqual(self.repo.check()["rc"], 0, value)
        for value in (["make", "test"], 3, True, {"cmd": "x"}):
            self.repo.write(".claude/review/project.json", json.dumps({"affectedGate": value}))
            out = self.repo.check()
            self.assertEqual(out["rc"], 1, value)
            self.assertEqual(len(out["problems"]), 1, out["problems"])
            self.assertIn("project settings: `affectedGate` in .claude/review/project.json must be a command",
                          out["problems"][0])

    def test_a_units_human_mark_must_be_true_or_false(self):
        """docs/proposals/gate-speed.md §3.8: `"human": true` marks a unit that always needs a person; any
        other value would leave it to agents without a word."""
        self.configured()
        chosen = lenses.selected(FILLED)
        for value in (True, False):
            self.repo.units([{"id": "all", "include": ["src/**", "tests/**", "prompts/**", "evals/**"], "lenses": list(chosen),
                              "human": value}], lenses_map=chosen, roots=["src/", "tests/", "prompts/", "evals/"])
            self.assertEqual(self.repo.check()["rc"], 0, value)
        for value in ("yes", 1, None, ["billing"]):
            self.repo.units([{"id": "all", "include": ["src/**", "tests/**", "prompts/**", "evals/**"], "lenses": list(chosen),
                              "human": value}], lenses_map=chosen, roots=["src/", "tests/", "prompts/", "evals/"])
            out = self.repo.check()
            self.assertEqual(out["rc"], 1, value)
            self.assertEqual(out["problems"], [f"units: unit all: `human` must be true (a person approves every commit that "
                                               f"changes it) or false, not {json.dumps(value)}"])

    def test_smoke_must_be_a_command_or_a_command_with_a_timeout(self):
        """docs/proposals/gate-speed.md §3.8 (build step 12): `discipline check` validates `smoke`'s type;
        unset, null and "" are no smoke command."""
        self.configured()
        for value in ("", None, "make smoke", {"command": "make smoke"}, {"command": "make smoke", "timeout": 120}):
            self.repo.write(".claude/review/project.json", json.dumps({"smoke": value}))
            self.assertEqual(self.repo.check()["rc"], 0, value)
        for value, words in ((["make", "smoke"], "`smoke` in .claude/review/project.json must be a command"),
                             (3, "`smoke` in .claude/review/project.json must be a command"),
                             ({"command": "x", "timeout": "5m"}, "`smoke.timeout` in .claude/review/project.json must be a positive number"),
                             ({"command": ["x"]}, "`smoke.command` in .claude/review/project.json must be a command"),
                             ({"timeout": 600}, "`smoke` in .claude/review/project.json has `timeout` but no `command`")):
            self.repo.write(".claude/review/project.json", json.dumps({"smoke": value}))
            out = self.repo.check()
            self.assertEqual(out["rc"], 1, value)
            self.assertEqual(len(out["problems"]), 1, out["problems"])
            self.assertIn(f"project settings: {words}", out["problems"][0])

    def test_the_role_mapping_names_known_runners_and_roles_that_each_runner_meets(self):
        """docs/proposals/dag-runner.md §3.3 "Mapping" (task dag-runner/04): no mapping and a valid one pass; an
        unknown runner, an unknown role and a role its runner can't meet (the fake runner, refused outside
        tests) are each a problem, as is a wrong type; YAML and JSON settings alike."""
        self.configured()
        env = {k: v for k, v in os.environ.items() if k != "DISCIPLINE_FAKE_RUNNER"}
        valid = {"runners": {"default": {"runner": "claude-code", "model": "opus", "billing": "subscription"},
                             "roles": {"reviewer": {"runner": "claude-code", "model": "haiku", "effort": "low"}},
                             "claude-code": {"billing": "api"}},
                 "run": {"idle": 5, "ceilingFactor": 2.5, "ceilingFallback": 30}}
        with mock.patch.dict(os.environ, env, clear=True):
            for settings in ({}, {"runners": {}}, valid):
                self.repo.write(".claude/review/project.json", json.dumps(settings))
                out = self.repo.check()
                self.assertEqual((out["rc"], out["problems"]), (0, []), settings)
            (self.repo.root / ".claude/review/project.json").unlink()  # one file per config
            self.repo.write(".claude/review/project.yaml", "runners:\n  default:\n    runner: claude-code\n"
                                                           "  roles:\n    skeptic:\n      runner: claude-code\n"
                                                           "      model: sonnet\nrun:\n  idle: 15\n")
            self.assertEqual(self.repo.check()["problems"], [])
            (self.repo.root / ".claude/review/project.yaml").unlink()
            for runners_value, words in (
                    ({"default": {"runner": "codex"}}, "runners: `runners.default.runner` names no runner: 'codex'"),
                    ({"roles": {"painter": {"runner": "claude-code"}}}, "runners: `runners.roles.painter` names no role"),
                    ({"roles": {"skeptic": {"runner": "fake"}}},
                     "runners: the role skeptic can't run on the runner fake: the fake runner is for tests only"),
                    ({"default": {"runner": "claude-code", "billing": "free"}},
                     "runners: `runners.default.billing` in .claude/review/project.json must be")):
                self.repo.write(".claude/review/project.json", json.dumps({"runners": runners_value}))
                out = self.repo.check()
                self.assertEqual(out["rc"], 1, runners_value)
                self.assertEqual(len(out["problems"]), 1, out["problems"])
                self.assertIn(words, out["problems"][0])

    def test_the_pipeline_files_pass_as_the_defaults_and_fail_on_a_broken_fixed_rule(self):
        """docs/proposals/dag-runner.md §3.7 (task dag-runner/05): no pipeline files (the defaults are in
        effect) and the defaults written by `discipline pipelines init` pass; a copy that drops `verify`, or
        maps a role to a runner that can't do it, is a problem naming the file; an unknown key a warning."""
        self.configured()
        env = {k: v for k, v in os.environ.items() if k != "DISCIPLINE_FAKE_RUNNER"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(self.repo.check()["problems"], [])
            r = self.repo.run("pipelines", "init")
            self.assertEqual(r.returncode, 0, r.stderr)
            out = self.repo.check()
            self.assertEqual((out["rc"], out["problems"]), (0, []))
            self.assertFalse([w for w in out["warnings"] if w.startswith("pipelines:")])
            path = self.repo.root / ".discipline/pipelines/build.yaml"
            default = path.read_text(encoding="utf-8")
            start = default.index("  - kind: verify\n")
            path.write_text(default[:start] + default[default.index("  # A task whose checks fail"):], encoding="utf-8")
            out = self.repo.check()
            self.assertEqual(out["rc"], 1)
            self.assertEqual(len(out["problems"]), 1, out["problems"])
            self.assertRegex(out["problems"][0], r"^pipelines: \.discipline/pipelines/build\.yaml:\d+: no `verify` "
                                                 r"stage: the full gate must run before a commit$")
            path.write_text(default.replace("  - kind: plan\n", "  - kind: plan\n    colour: blue\n"), encoding="utf-8")
            out = self.repo.check()
            self.assertEqual(out["problems"], [])
            self.assertTrue(any(w.startswith("pipelines: .discipline/pipelines/build.yaml:") and "colour" in w
                                for w in out["warnings"]), out["warnings"])
            path.write_text(default, encoding="utf-8")
            self.repo.write(".claude/review/project.json", json.dumps({"runners": {"roles": {"fixer": {"runner": "fake"}}}}))
            problems = self.repo.check()["problems"]
            self.assertRegex(problems[-1], r"^pipelines: \.discipline/pipelines/review\.yaml:\d+: the role fixer can't "
                                           "run on the runner fake")

    def test_a_pipeline_file_that_isnt_utf8_is_one_problem_not_a_traceback(self):
        """Review finding gate#1 (run 1798687951658): `discipline check` reported nothing and died with a
        UnicodeDecodeError from the pipelines section."""
        self.configured()
        path = self.repo.root / ".discipline/pipelines/build.yaml"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"version: 1\n# caf\xe9\n")
        out = self.repo.check()
        self.assertEqual(out["rc"], 1)
        mine = [pr for pr in out["problems"] if pr.startswith("pipelines:")]
        self.assertEqual(len(mine), 1, out["problems"])
        self.assertIn(".discipline/pipelines/build.yaml: unreadable:", mine[0])

    def test_handover_over_budget_warns_but_passes(self):
        self.configured()
        self.repo.write(".agents/STATUS.md", "x\n" * 151)
        out = self.repo.check()
        self.assertEqual((out["rc"], out["problems"]), (0, []))
        self.assertIn(".agents/STATUS.md: 151 lines (budget 150)", out["warnings"][0])

    def test_a_custom_lens_end_to_end(self):
        self.configured()
        self.repo.write(".agents/review-context.md", "# Review context\n\n## tests\n\n- pytest\n")
        units = json.loads((self.repo.root / ".claude/review/units.json").read_text())
        units["roots"].append(".claude/agents/")  # so the checklist would fall under a root
        self.repo.write(".claude/review/units.json", json.dumps(units))
        refused = self.repo.run("lenses", "new", "security", "--why", "x")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("built-in lens", refused.stderr)

        made = self.repo.run("lenses", "new", "gdpr", "--why", "we process EU personal data", "--second-opinion")
        self.assertEqual(made.returncode, 0, made.stderr)
        checklist = (self.repo.root / ".claude/agents/gdpr-reviewer.md").read_text()
        self.assertIn("name: gdpr-reviewer", checklist)
        self.assertIn("we process EU personal data", checklist)
        profile = json.loads((self.repo.root / ".agents/profile.json").read_text())
        self.assertEqual(profile["customLenses"]["gdpr"], {"checklist": ".claude/agents/gdpr-reviewer.md",
                                                           "why": "we process EU personal data", "secondOpinion": True})
        self.assertIn("\n## gdpr\n", (self.repo.root / ".agents/review-context.md").read_text())
        units = json.loads((self.repo.root / ".claude/review/units.json").read_text())
        self.assertIn(".claude/agents/gdpr-reviewer.md", units["globalExclude"])
        self.assertEqual(self.repo.run("lenses", "new", "gdpr", "--why", "again").returncode, 2)

        out = self.repo.check()
        self.assertEqual(out["rc"], 1)
        self.assertIn("discipline lenses apply", "\n".join(out["problems"]))
        self.assertEqual(self.repo.run("lenses", "apply").returncode, 0)
        units = json.loads((self.repo.root / ".claude/review/units.json").read_text())
        self.assertEqual(units["lenses"][-1], "gdpr")
        units["units"][0]["lenses"].append("gdpr")
        self.repo.write(".claude/review/units.json", json.dumps(units))
        out = self.repo.check()
        self.assertEqual((out["rc"], out["problems"]), (0, []), out)

        shown = self.repo.run("review", "checklist", "gdpr")
        self.assertEqual(shown.returncode, 0, shown.stderr)
        self.assertTrue(shown.stdout.startswith("You review GDPR"), shown.stdout[:80])
        self.assertNotEqual(self.repo.run("review", "checklist", "speed").returncode, 0)
        plan = json.loads(self.repo.run("review", "plan").stdout)
        self.assertEqual(plan["secondOpinion"], ["security", "supply-chain", "gdpr"])
        self.assertIn("gdpr", plan["selected"][0]["lenses"])

        self.repo.write(".agents/review-context.md", "# Review context\n")
        self.assertTrue(any("without a section" in w for w in self.repo.check()["warnings"]))
        (self.repo.root / ".claude/agents/gdpr-reviewer.md").unlink()
        out = self.repo.check()
        self.assertIn("checklist .claude/agents/gdpr-reviewer.md does not exist", "\n".join(out["problems"]))

    def test_runs_from_a_subdirectory_against_the_enclosing_repository(self):
        self.configured()
        self.repo.write("src/deep/er/x.txt", "x")
        out = self.repo.check(cwd="src/deep")
        self.assertEqual((out["rc"], out["problems"]), (0, []), out)


class MergeQueueTest(unittest.TestCase):
    """`delivery.queue: merge-queue` as `discipline check` sees it (docs/SPEC.md §6.9 "Merge queues";
    docs/proposals/node-worktrees-and-delivery.md §3.1, §3.4, §Q-a 6): refused with `via: merge` (stated or the
    default), one line; with `via: pr` and `autoMerge` off a warning (a person enqueues), none with it on. The
    command run against a real repository with a remote (E5)."""

    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        CheckTest.configured(self)  # the profile and units of a repository that passes
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/o/r.git"], cwd=self.repo.root, check=True,
                       env=clean_env())

    def delivery(self, text: str) -> dict:
        self.repo.write(PROJECT, "delivery:\n" + text)
        return self.repo.check()

    def queue_warnings(self, out: dict) -> list[str]:
        return [w for w in out["warnings"] if w.startswith("delivery: ") and "merge-queue" in w]

    def test_a_merge_queue_with_via_merge_is_refused(self):
        for text in ("  queue: merge-queue\n", "  queue: merge-queue\n  via: merge\n",
                     "  queue: merge-queue\n  via: merge\n  autoMerge: true\n"):
            out = self.delivery(text)
            self.assertEqual(out["rc"], 1, text)
            self.assertEqual(out["problems"], [f"delivery: `delivery.queue` in {PROJECT}:2 is merge-queue but `delivery.via` "
                                               "is merge: a merge queue takes pull requests, so it needs `via: pr`"], text)
            self.assertEqual(self.queue_warnings(out), [], "the refusal says it; no warning besides")

    def test_a_merge_queue_without_auto_merge_is_a_warning(self):
        for text in ("  via: pr\n  queue: merge-queue\n", "  via: pr\n  queue: merge-queue\n  autoMerge: false\n"):
            out = self.delivery(text)
            self.assertEqual((out["rc"], out["problems"]), (0, []), text)
            self.assertEqual(self.queue_warnings(out), [
                f"delivery: `delivery.queue` in {PROJECT} is merge-queue but `delivery.autoMerge` is off: a run's pull or "
                "merge request then waits for a person to add it to the merge queue (GitLab: the merge train); set "
                "`delivery.autoMerge: true` to let it enter once its checks pass"], text)
        out = self.delivery("  via: pr\n  queue: merge-queue\n  autoMerge: true\n")
        self.assertEqual((out["rc"], out["problems"], self.queue_warnings(out)), (0, [], []))
        out = self.delivery("  via: pr\n  queue: local\n")
        self.assertEqual((out["rc"], self.queue_warnings(out)), (0, []))


class CliTest(unittest.TestCase):
    def test_version_matches_the_package_and_the_wrapper_runs_from_anywhere(self):
        r = subprocess.run([str(PLUGIN / "bin" / "discipline"), "--version"], cwd=tempfile.gettempdir(),
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), f"discipline {__version__}")

    def test_unknown_command(self):
        r = subprocess.run([str(PLUGIN / "bin" / "discipline"), "nope"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown command", r.stderr)

    def test_every_command_has_help(self):
        for cmd in ("check", "review", "lenses", "pipelines"):
            r = subprocess.run([str(PLUGIN / "bin" / "discipline"), cmd, "--help"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (cmd, r.stderr))


class CommitsWarningTest(unittest.TestCase):
    """The one form of `discipline check`'s commit warnings (review finding gate#1)."""

    def test_the_count_the_date_and_at_most_ten_shas_then_a_marker(self):
        self.assertEqual(check._commits_warning(["a1", "b2"], "2026-01-01", "lack X"),
                         "2 commits since 2026-01-01 lack X: a1, b2")
        ten = [f"c{n}" for n in range(check.SHAS_SHOWN)]
        self.assertFalse(check._commits_warning(ten, "d", "w").endswith(" …"))
        many = check._commits_warning([*ten, "extra"], "d", "w")
        self.assertTrue(many.startswith(f"{check.SHAS_SHOWN + 1} commits since d w: "))
        self.assertTrue(many.endswith("c9 …"))
        self.assertNotIn("extra", many)

# The project settings `discipline init` writes, which the messages name (YAML since configs-in-yaml/05,
# docs/proposals/configs-in-yaml.md §3.1).
PROJECT = ".claude/review/project.yaml"


class UntracedCommitsTest(unittest.TestCase):
    """The gate warns, never fails, about commits since `commits.since` that name no task or proposal."""

    def setUp(self):
        from test_tasks import TaskRepo  # noqa: PLC0415  (imported here so the module does not load test_tasks unless this test runs)
        self.repo = TaskRepo()

    def tearDown(self):
        self.repo.close()

    def check(self) -> dict:
        return json.loads(self.repo.run("check", "--json").stdout)

    def since(self, date: str) -> None:
        project = self.repo.read_config("project")
        project["commits"] = {"by": "agent", "granularity": "task", "since": date}
        self.repo.write_config("project", project)

    def test_only_commits_after_the_date_without_trailers_are_named(self):
        r = self.repo
        self.assertFalse([w for w in self.check()["warnings"] if w.startswith("commits")])  # no date: no check
        self.since("2000-01-01")
        r.commit("policy set")
        policy = r.git("rev-parse", "--short", "HEAD").strip()
        r.write("src/a.py", "a = 2\n")
        r.commit("a fix\n\nTask: invoicing/01")
        task = r.git("rev-parse", "--short", "HEAD").strip()
        r.write("src/a.py", "a = 3\n")
        r.commit("another\n\nProposal: invoicing")
        proposal = r.git("rev-parse", "--short", "HEAD").strip()
        r.write("src/a.py", "a = 4\n")
        r.commit("no trailers")
        bare = r.git("rev-parse", "--short", "HEAD").strip()
        r.git("checkout", "-q", "-b", "side", "HEAD~1")
        r.write("src/side.py", "s = 1\n")
        r.commit("on a side branch\n\nTask: invoicing/02")
        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-ff", "-m", "merge the side branch", "side")
        merge = r.git("rev-parse", "--short", "HEAD").strip()
        out = self.check()
        # Since docs/proposals/gate-speed.md §3.8 the same commits also get the `Verified:` warning
        # (UnstampedCommitsTest); this test is about the trailers naming a task.
        warns = [w for w in out["warnings"] if w.startswith("commits") and "`Verified:`" not in w]
        self.assertEqual(len(warns), 1)
        self.assertIn("name no task or proposal", warns[0])
        self.assertNotIn("commits", " ".join(out["problems"]))
        named = warns[0].rsplit(": ", 1)[1].replace(" …", "").split(", ")
        self.assertIn(policy, named)
        self.assertIn(bare, named)
        self.assertNotIn(task, named)  # a Task: trailer
        self.assertNotIn(proposal, named)  # a Proposal: trailer
        self.assertNotIn(merge, named)  # merges are left out
        self.assertEqual(int(warns[0].split()[1]), len(named))  # "commits: N commits since …" counts what it names
        self.since("2999-01-01")
        self.assertFalse([w for w in self.check()["warnings"] if w.startswith("commits")])
        self.since("<YYYY-MM-DD>")  # the template's placeholder: not set yet
        self.assertFalse([w for w in self.check()["warnings"] if w.startswith("commits")])

    def stamp_warnings(self) -> list[str]:
        return [w for w in self.check()["warnings"] if w.startswith("commits") and "`Verified:`" in w]

    def test_commits_since_the_date_without_a_verified_line_are_named(self):
        """docs/proposals/gate-speed.md §3.8: a warning like the trailers', over a real git repository;
        `Verified: none (<reason>)` and `none` alone are stamps, any case and spacing, merges left out."""
        r = self.repo
        self.assertEqual(self.stamp_warnings(), [])  # no date: no check
        self.since("2000-01-01")
        r.commit("policy set\n\nTask: invoicing/01")
        policy = r.git("rev-parse", "--short", "HEAD").strip()
        stamped = []
        for n, line in enumerate(("Verified: gate, review", "verified :  GATE (cached) ,affected",
                                  "Verified: none (a typo, in a comment)", "VERIFIED: none")):
            r.write("src/a.py", f"a = {n + 10}\n")
            r.commit(f"stamped {n}\n\nTask: invoicing/01\n{line}")
            stamped.append(r.git("rev-parse", "--short", "HEAD").strip())
        r.write("src/a.py", "a = 99\n")
        r.commit("an empty stamp\n\nVerified:   ")
        empty = r.git("rev-parse", "--short", "HEAD").strip()
        r.write("src/a.py", "a = 100\n")
        r.commit("Verified: gate\n\nonly in the subject, so not a trailer")
        subject = r.git("rev-parse", "--short", "HEAD").strip()
        r.git("checkout", "-q", "-b", "side", "HEAD~1")
        r.write("src/side.py", "s = 1\n")
        r.commit("on a side branch\n\nVerified: gate")
        r.git("checkout", "-q", "main")
        r.git("merge", "-q", "--no-ff", "-m", "merge the side branch", "side")
        merge = r.git("rev-parse", "--short", "HEAD").strip()
        [warn] = self.stamp_warnings()
        self.assertIn("have no `Verified:` line", warn)
        self.assertIn("`discipline build stamp`", warn)
        named = warn.rsplit(": ", 1)[1].replace(" …", "").split(", ")
        self.assertIn(policy, named)
        self.assertIn(empty, named)  # a line naming nothing is no stamp
        self.assertIn(subject, named)
        self.assertNotIn(merge, named)
        for sha in stamped:
            self.assertNotIn(sha, named)
        self.assertEqual(int(warn.split()[1]), len(named))
        self.assertNotIn("commits", " ".join(self.check()["problems"]))
        self.since("2999-01-01")
        self.assertEqual(self.stamp_warnings(), [])

    def policy(self, name: str) -> None:
        """.agents/WORKING.md "Git" with the one policy chosen, as bootstrap leaves it."""
        self.repo.write(".agents/WORKING.md", "# How we work\n\n## Git\n\n- **Never commit broken code, whoever commits.** "
                        "Not one of the choices.\n\n<!-- ADAPT: keep one: **The user commits.** -->\n"
                        f"- **{name}** (chosen 2026-12-01). More words.\n\n## Lessons learned in this project\n\n"
                        "- **The user commits.** a lesson's bold text, outside the Git section\n")

    def commits(self, **values) -> None:
        project = self.repo.read_config("project")
        project["commits"] = values
        self.repo.write_config("project", project)

    def policy_problems(self) -> list:
        return [p for p in self.check()["problems"] if p.startswith("commits")]

    def test_commits_by_and_push_agree_with_the_policy_in_working_md(self):
        """docs/proposals/gate-speed.md §3.6: the agreement table; `commits.push` absent means user."""
        table = {"The user commits.": ("user", "user"),
                 "Agents commit as the user; the user pushes.": ("agent", "user"),
                 "Agents commit and push": ("agent", "agent")}
        for name, (by, push) in table.items():
            self.policy(name)
            for b in ("user", "agent"):
                for p in ("user", "agent", None):
                    self.commits(by=b, **({"push": p} if p else {}))
                    problems = self.policy_problems()
                    agree = (b, p or "user") == (by, push)
                    self.assertEqual(problems == [], agree, (name, b, p, problems))
                    if not agree:
                        said = name.split(";")[0].rstrip(".")  # the policy, named by the start of its bold text
                        self.assertTrue(all(f'says "{said}"' in x for x in problems), problems)
            self.commits(by=by, push=push)
            self.assertEqual(self.policy_problems(), [])
        self.policy("Agents commit and push")
        self.commits(by="agent")
        [problem] = self.policy_problems()
        self.assertIn(f'`commits.push` in {PROJECT} should be "agent", but it is "user" (absent means user)', problem)

    def test_nothing_to_compare_means_no_problem(self):
        r = self.repo
        # The template's WORKING.md before bootstrap keeps all three policies: no single one to compare with.
        self.commits(by="agent", push="agent")
        self.assertEqual(self.policy_problems(), [])
        r.write(".agents/WORKING.md", "# How we work\n\nNo Git section.\n- **Agents commit and push**\n")
        self.commits(by="user")
        self.assertEqual(self.policy_problems(), [])
        (r.root / ".agents/WORKING.md").unlink()
        self.assertEqual(self.policy_problems(), [])
        self.policy("Agents commit and push")  # a policy, but no `commits` setting: the tools read none
        project = r.read_config("project")
        project.pop("commits", None)
        r.write_config("project", project)
        self.assertEqual(self.policy_problems(), [])

    def test_an_unreadable_working_md_states_no_policy(self):
        """Review finding gate#2: undecodable bytes in WORKING.md are no policy, never a traceback."""
        r = self.repo
        (r.root / ".agents/WORKING.md").write_bytes(b"## Git\n- **Agents commit and push** \xff\n")
        self.commits(by="user")
        out = r.run("check", "--json")
        self.assertNotIn("Traceback", out.stderr)
        result = json.loads(out.stdout)
        self.assertFalse([p for p in result["problems"] if p.startswith("commits")])
        self.assertFalse([w for w in result["warnings"] if w.startswith("commits")])

    def test_a_policy_letting_agents_commit_without_a_commits_setting_is_a_warning(self):
        """Without `commits` the tools read user and user: a stated policy that lets agents commit is a
        warning, not a problem, so repositories set up before `commits` existed keep passing (assumed
        2026-12-14, not confirmed; docs/assumptions/gate-speed.md, review finding gate#1)."""
        project = self.repo.read_config("project")
        project.pop("commits", None)
        self.repo.write_config("project", project)
        for name, warned in (("Agents commit and push", True), ("Agents commit as the user; the user pushes.", True),
                             ("The user commits.", False)):
            self.policy(name)
            out = self.check()
            self.assertFalse([p for p in out["problems"] if p.startswith("commits")], name)
            warns = [w for w in out["warnings"] if w.startswith("commits")]
            self.assertEqual(len(warns), int(warned), (name, warns))
            if warned:
                said = name.split(";")[0].rstrip(".")
                self.assertIn(f'says "{said}", but {PROJECT} has no `commits` setting', warns[0])
                self.assertIn("the build loop never commits", warns[0])
        self.commits(by="agent", push="agent")  # once set, the comparison is a problem again, never a warning
        self.policy("Agents commit and push")
        self.assertFalse([w for w in self.check()["warnings"] if w.startswith("commits")])

    def test_commit_settings_must_be_one_of_their_values(self):
        # A YAML file's message adds the line and what to write (config.py, docs/proposals/configs-in-yaml.md §3.3).
        for values, key, why in [({"by": "agents"}, "by", 'must be "user" or "agent", not "agents"'),
                                 ({"push": True}, "push", 'must be "user" or "agent", not true'),
                                 ({"pushDefault": "yes"}, "pushDefault", 'must be true or false, not "yes"')]:
            self.commits(**values)
            out = self.check()
            self.assertTrue([p for p in out["problems"] if p.startswith(f"commits: `commits.{key}` in {PROJECT}:")
                             and f" {why}" in p], out["problems"])
        self.commits(by="user", push="user", pushDefault=False)
        self.assertEqual(self.policy_problems(), [])

    def test_the_policy_parser_over_tricky_texts(self):
        from discipline import build  # noqa: PLC0415  (the module reads the repository root on import)
        cases = {
            "## Git\n- **Agents commit and push**, as above\n": "agents commit and push",
            "## Git\n\n* **agents commit as the user; the user pushes.**\n": "agents commit as the user",
            "## Git  \n  - **The user commits.** Agents leave work uncommitted.\n## Next\n": "the user commits",
            "## Git\n- **The user commits.**\n- **Agents commit and push**\n": None,  # two: the unadapted template
            "## Git\n<!-- - **Agents commit and push** -->\n- **The user commits.**\n": "the user commits",
            "## Git\n<!--\n- **Agents commit and push**\n-->\n": None,
            "## Github\n- **Agents commit and push**\n": None,
            "## Other\n- **Agents commit and push**\n## Git\n- **Never commit broken code**\n": None,
            "## Git\nAgents commit and push, said in prose only.\n": None,
            "## Git\n### Policy\n- **Agents commit and push**\n": "agents commit and push",  # a subsection stays inside
            "# Git\n- **Agents commit and push**\n": None,
            "": None,
        }
        for text, want in cases.items():
            got = build.working_policy(text)
            self.assertEqual(got[0] if got else None, want, text)
        self.assertEqual(build.working_policy("## Git\n- **Agents commit and push**\n")[1:], ("agent", "agent"))
        # the template bootstrap copies keeps all three until bootstrap picks one
        template = (PLUGIN / "skills/bootstrap/templates/agents-folder/WORKING.md").read_text()
        self.assertIsNone(build.working_policy(template))
        for phrase, _, _ in build.POLICIES:
            self.assertIn(f"**{phrase[0].upper() + phrase[1:]}", template)

    def test_an_unreadable_project_file_is_a_problem_not_a_crash(self):
        r = self.repo
        path = r.root / PROJECT
        for broken in ('{"gate": "true",}', "[]", "gate: [make"):
            path.write_text(broken)
            out = r.run("check", "--json")
            self.assertNotIn("Traceback", out.stderr)
            problems = json.loads(out.stdout)["problems"]
            self.assertTrue(any(PROJECT in p for p in problems), problems)
        # The older JSON file, as a project set up before 0.9.0 has it.
        path.unlink()
        path = r.root / ".claude/review/project.json"
        for broken in ('{"gate": "true",}', "[]"):
            path.write_text(broken)
            out = r.run("check", "--json")
            self.assertNotIn("Traceback", out.stderr)
            problems = json.loads(out.stdout)["problems"]
            self.assertTrue(any("invalid .claude/review/project.json" in p for p in problems), problems)


class ProposalWarningsTest(unittest.TestCase):
    """docs/proposals/accept-to-build.md §3.4, §3.5, build step 2: `discipline check` warns, never fails, on
    an accepted proposal without `accepted-by`, one waiting for its tasks, and a returned one. Real git
    repositories in temporary folders."""
    FILE = "docs/proposals/invoicing.md"

    def setUp(self):
        from test_proposals import FILLED  # noqa: PLC0415  (loaded only when this test runs)
        from test_team import Repo as TeamRepo  # noqa: PLC0415
        self.text = FILLED
        self.repo = TeamRepo()

    def tearDown(self):
        self.repo.close()

    def proposal_warnings(self) -> list[str]:
        r = self.repo.run("check", "--json")
        out = json.loads(r.stdout)
        self.assertFalse([p for p in out["problems"] if p.startswith("proposals")])
        return [w for w in out["warnings"] if w.startswith("proposals")]

    def put(self, text: str) -> None:
        self.repo.write(self.FILE, text)
        self.repo.commit("the proposal\n\nProposal: invoicing")

    def test_a_proposal_waiting_for_acceptance_gets_none(self):
        self.put(self.text)
        self.assertEqual(self.proposal_warnings(), [])

    def test_accepted_without_accepted_by(self):
        self.put(self.text.replace("status: proposal", "status: accepted", 1))
        warns = self.proposal_warnings()
        self.assertEqual(len(warns), 1)
        self.assertIn(f"{self.FILE} is accepted but names no one in `accepted-by`", warns[0])

    def test_accepted_and_waiting_for_its_tasks(self):
        self.put(self.text)
        self.assertEqual(self.repo.run("proposals", "accept", "invoicing", "--by", "maintainer").returncode, 0)
        self.assertEqual(self.proposal_warnings(), [])  # not committed yet: not waiting for the loop
        self.repo.commit("Accept invoicing\n\nProposal: invoicing")
        warns = self.proposal_warnings()
        self.assertEqual(len(warns), 1)
        self.assertIn(f"{self.FILE} is accepted (by maintainer, ", warns[0])
        self.assertIn("waits for its tasks", warns[0])
        # Once it has tasks, it builds as before: no warning.
        self.assertEqual(self.repo.run("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/").returncode, 0)
        self.assertEqual(self.proposal_warnings(), [])

    def test_accepted_before_with_tasks_gets_none(self):
        self.put(self.text.replace("status: proposal", "status: accepted", 1))
        self.assertEqual(self.repo.run("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/").returncode, 0)
        self.assertEqual(self.proposal_warnings(), [])

    def test_a_returned_proposal_shows_the_first_line_of_its_reasons(self):
        text = self.text.replace("date: 2026-12-01\n", "date: 2026-12-01\nreturned: 2026-12-16\n", 1)
        text += ("\n## Returned\n\n<!-- Why it is back. -->\n\nSubstance: build step 1 doesn't say what done looks like.\n"
                 "\n1. What does done look like? Options: (a) a test *(recommended)*.\n")
        self.put(text)
        warns = self.proposal_warnings()
        self.assertEqual(len(warns), 1)
        self.assertIn(f"{self.FILE} was returned 2026-12-16: Substance: build step 1 doesn't say what done looks like.",
                      warns[0])

    def test_this_repositorys_proposals_load_without_errors_and_warn_only_about_proposals(self):
        """Read only, on this repository's proposals: only what holds in every valid state. An accepted
        proposal without tasks or a returned one gives warnings (§3.2, §3.5), so their absence isn't asserted;
        each warning that is given names one of the proposals found, by its file."""
        from discipline import proposals  # noqa: PLC0415
        repo = PLUGIN.parents[1]
        found = proposals.all_proposals(repo / "docs/proposals", repo / "docs/tasks")
        self.assertEqual([p.name for p in found if p.error], [])
        files = {p.file for p in found}
        for w in proposals.warnings(found, []):
            self.assertTrue(w.startswith("docs/proposals/"), w)
            self.assertIn(w.split(" ", 1)[0], files, w)

if __name__ == "__main__":
    unittest.main()
