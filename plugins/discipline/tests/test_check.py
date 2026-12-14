"""`discipline check` and the command line, run as a real command against throwaway repositories."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import __version__, lenses  # noqa: E402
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
        for cmd in ("check", "review", "lenses"):
            r = subprocess.run([str(PLUGIN / "bin" / "discipline"), cmd, "--help"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (cmd, r.stderr))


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
        path = self.repo.root / ".claude/review/project.json"
        project = json.loads(path.read_text())
        project["commits"] = {"by": "agent", "granularity": "task", "since": date}
        path.write_text(json.dumps(project))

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
        warns = [w for w in out["warnings"] if w.startswith("commits")]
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

    def test_an_unreadable_project_file_is_a_problem_not_a_crash(self):
        r = self.repo
        path = r.root / ".claude/review/project.json"
        for broken in ('{"gate": "true",}', "[]"):
            path.write_text(broken)
            out = r.run("check", "--json")
            self.assertNotIn("Traceback", out.stderr)
            problems = json.loads(out.stdout)["problems"]
            self.assertTrue(any("invalid .claude/review/project.json" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
