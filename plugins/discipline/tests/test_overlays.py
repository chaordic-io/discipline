"""Project overlays (.agents/overlays/<name>.md): the checklist a reviewer reads and the brief a builder gets
carry them under "## This project", every skill ends with the line that applies them, `discipline
overlays` lists them, and the gate fails on an unknown name and warns on a long one. Real commands
against throwaway repositories."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import frontmatter, lenses, overlays  # noqa: E402
from test_check import FILLED  # noqa: E402
from test_check import Repo as CheckRepo  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402

TEMPLATE_PROFILE = {**FILLED, "product": "<" + "PROJECT>: x", "kinds": []}  # not filled in: lenses unchecked


class ChecklistTest(unittest.TestCase):
    def setUp(self):
        self.repo = CheckRepo()
        self.repo.write(".agents/profile.json", json.dumps(TEMPLATE_PROFILE))

    def tearDown(self):
        self.repo.close()

    def checklist(self, lens: str) -> str:
        r = self.repo.run("review", "checklist", lens)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_without_an_overlay_the_checklist_is_the_plugins_alone(self):
        out = self.checklist("security")
        self.assertEqual(out.rstrip("\n"), frontmatter.strip(
            (PLUGIN / "agents" / lenses.CATALOGUE["security"]).read_text()).lstrip("\n").rstrip("\n"))
        self.assertNotIn("## This project", out)

    def test_the_overlay_follows_the_checklist_under_this_project(self):
        self.repo.write(".agents/overlays/security.md", "- Every webhook verifies its signature.\n")
        out = self.checklist("security")
        self.assertIn("READ-ONLY", out)
        head, _, tail = out.partition("\n## This project\n")
        self.assertTrue(tail, out[-400:])
        self.assertIn("READ-ONLY", head)  # the built-in checklist comes first, whole
        self.assertIn("- Every webhook verifies its signature.", tail)
        self.assertIn(".agents/overlays/security.md", tail)
        self.assertIn("the fixed rules win", tail)
        self.assertNotIn("## This project", self.checklist("tests"))  # only the lens it names

    def test_a_custom_lens_gets_its_overlay_too_and_front_matter_is_left_out(self):
        self.repo.write(".agents/profile.json", json.dumps({**TEMPLATE_PROFILE, "customLenses": {
            "gdpr": {"checklist": "review/gdpr.md", "why": "EU personal data"}}}))
        self.repo.write("review/gdpr.md", "GDPR checklist\n")
        self.repo.write(".agents/overlays/gdpr.md", "---\nnote: x\n---\nRetention is 30 days.\n")
        out = self.checklist("gdpr")
        self.assertTrue(out.startswith("GDPR checklist"), out)
        self.assertIn("Retention is 30 days.", out)
        self.assertNotIn("note: x", out)

    def test_an_empty_overlay_adds_nothing(self):
        self.repo.write(".agents/overlays/security.md", "\n\n")
        self.assertNotIn("## This project", self.checklist("security"))


class BuilderBriefTest(unittest.TestCase):
    def setUp(self):
        self.repo = TaskRepo()
        self.repo.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/")
        self.repo.commit("a task")

    def tearDown(self):
        self.repo.close()

    def brief_from(self, *args: str) -> str:
        return json.loads(self.repo.ok("build", *args))

    def test_without_an_overlay_the_brief_is_the_task_file(self):
        self.assertEqual(self.brief_from("plan")["selected"][0]["brief"], self.task())
        prepared = self.brief_from("prepare", "invoicing/01")["brief"]
        self.assertEqual(prepared, self.task())  # as started: its front matter now says building
        self.assertIn("status: building", prepared)

    def task(self) -> str:
        return (self.repo.root / "docs/tasks/invoicing/01-numbers.md").read_text()

    def test_plan_and_prepare_add_the_builder_overlay_after_the_task_file(self):
        self.repo.write(".agents/overlays/builder.md", "Run `make fmt` before the fast gate.\n")
        for step in (lambda: self.brief_from("plan")["selected"][0]["brief"],
                     lambda: self.brief_from("prepare", "invoicing/01")["brief"],
                     lambda: self.brief_from("prepare", "invoicing/01", "--resume")["brief"]):
            brief, task = step(), self.task()
            self.assertTrue(brief.startswith(task.rstrip()), brief[:200])
            tail = brief[len(task.rstrip()):]
            self.assertIn("\n## This project\n", tail)
            self.assertIn("Run `make fmt` before the fast gate.", tail)
            self.assertIn("the fixed rules win", tail)
        # A lens's overlay is not the builder's.
        self.repo.write(".agents/overlays/builder.md", "")
        self.repo.write(".agents/overlays/security.md", "Webhooks are signed.\n")
        self.assertNotIn("Webhooks", self.brief_from("prepare", "invoicing/01", "--resume")["brief"])


class GateTest(unittest.TestCase):
    def setUp(self):
        self.repo = CheckRepo()
        self.repo.write("src/x.txt", "x")
        self.repo.units([{"id": "all", "include": ["src/**"], "lenses": ["tests"]}])
        self.repo.write(".agents/profile.json", json.dumps({**TEMPLATE_PROFILE, "customLenses": {
            "gdpr": {"checklist": "review/gdpr.md", "why": "EU personal data"}}}))

    def tearDown(self):
        self.repo.close()

    def overlay_findings(self) -> tuple[int, list[str], list[str]]:
        out = self.repo.check()
        pick = lambda xs: [x for x in xs if x.startswith("overlays:")]  # noqa: E731
        return out["rc"], pick(out["problems"]), pick(out["warnings"])

    def test_lens_builder_and_skill_names_pass(self):
        for name in ("security", "gdpr", "builder", "working", "answers"):
            self.repo.write(f".agents/overlays/{name}.md", "One point.\n")
        self.assertEqual(self.overlay_findings(), (0, [], []))

    def test_an_unknown_name_fails_the_gate(self):
        self.repo.write(".agents/overlays/secutiry.md", "One point.\n")
        rc, problems, _ = self.overlay_findings()
        self.assertEqual(rc, 1)
        self.assertEqual(len(problems), 1)
        self.assertIn(".agents/overlays/secutiry.md", problems[0])
        self.assertIn("security", problems[0])  # it names what would be valid

    def test_one_over_60_lines_is_a_warning(self):
        self.repo.write(".agents/overlays/builder.md", "line\n" * 60)
        self.assertEqual(self.overlay_findings(), (0, [], []))
        self.repo.write(".agents/overlays/builder.md", "line\n" * 61)
        rc, problems, warnings = self.overlay_findings()
        self.assertEqual((rc, problems), (0, []))
        self.assertEqual(len(warnings), 1)
        self.assertIn("61 lines", warnings[0])

    def test_an_overlay_that_is_not_utf8_is_a_problem_and_the_gate_goes_on(self):
        # Regression: the gate stopped with a UnicodeDecodeError traceback and ran no later section.
        path = self.repo.root / ".agents/overlays/security.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes("Sécurité\n".encode("latin-1"))
        r = self.repo.run("check", "--json")
        self.assertNotIn("Traceback", r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(r.returncode, 1)
        problems = [p for p in out["problems"] if p.startswith("overlays:")]
        self.assertEqual(len(problems), 1)
        self.assertIn(".agents/overlays/security.md", problems[0])
        self.assertIn("not UTF-8", problems[0])
        listed = self.repo.run("overlays")
        self.assertEqual(listed.returncode, 0)
        self.assertIn("not UTF-8", listed.stdout)

    def test_files_that_are_not_markdown_are_not_overlays(self):
        self.repo.write(".agents/overlays/notes.txt", "scratch\n")
        self.assertEqual(self.overlay_findings(), (0, [], []))


class ListTest(unittest.TestCase):
    def setUp(self):
        self.repo = CheckRepo()
        self.repo.write(".agents/profile.json", json.dumps(TEMPLATE_PROFILE))

    def tearDown(self):
        self.repo.close()

    def test_lists_each_with_what_it_adds_to(self):
        r = self.repo.run("overlays")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no overlays", r.stdout)
        self.repo.write(".agents/overlays/builder.md", "a\nb\n")
        self.repo.write(".agents/overlays/tests.md", "a\n")
        self.repo.write(".agents/overlays/working.md", "a\n")
        self.repo.write(".agents/overlays/nope.md", "a\n")
        r = self.repo.run("overlays", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = {o["name"]: (o["adds-to"], o["lines"], o["file"]) for o in json.loads(r.stdout)}
        self.assertEqual(got, {"builder": ("builder", 2, ".agents/overlays/builder.md"),
                               "tests": ("lens", 1, ".agents/overlays/tests.md"),
                               "working": ("skill", 1, ".agents/overlays/working.md"),
                               "nope": ("unknown", 1, ".agents/overlays/nope.md")})
        text = self.repo.run("overlays").stdout
        for name in got:
            self.assertIn(name, text)


class UnitTest(unittest.TestCase):
    """The functions behind the commands, on a temporary folder."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        import shutil  # noqa: PLC0415
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_apply_round_trips_the_base_without_an_overlay(self):
        for base in ("", "x", "x\n", "# T\n\nbody\n\n"):
            self.assertEqual(overlays.apply(base, "builder", "it", self.dir), base)

    def test_apply_appends_one_section_after_the_base(self):
        (self.dir / "builder.md").write_text("\n  Use uv.  \n\n")
        out = overlays.apply("Task\n\n\n", "builder", "the brief above", self.dir)
        self.assertTrue(out.startswith("Task\n\n## This project\n\n"), out)
        self.assertTrue(out.endswith("Use uv.\n"), out)
        self.assertEqual(out.count("## This project"), 1)

    def test_targets_cover_every_lens_builder_and_every_skill(self):
        known = overlays.targets({"customLenses": {"gdpr": {"checklist": "x.md", "why": "w"}}})
        for lens in lenses.CATALOGUE:
            self.assertEqual(known[lens], "lens")
        self.assertEqual(known["gdpr"], "lens")
        self.assertEqual(known["builder"], "builder")
        for skill in (PLUGIN / "skills").iterdir():
            self.assertEqual(known[skill.name], "skill", skill.name)
        self.assertNotIn("nope", known)

    def test_a_missing_folder_has_no_overlays(self):
        self.assertEqual(overlays.listing(self.dir / "absent", {}), [])
        self.assertEqual(overlays.problems(self.dir / "absent", {}), ([], []))


class SkillsTest(unittest.TestCase):
    def test_every_skill_ends_with_the_overlay_line(self):
        skills = sorted(p for p in (PLUGIN / "skills").iterdir() if p.is_dir())
        self.assertTrue(skills)
        for skill in skills:
            lines = [l for l in (skill / "SKILL.md").read_text().splitlines() if l.strip()]
            self.assertEqual(lines[-1], overlays.SKILL_LINE.format(skill=skill.name), skill.name)

    def test_the_line_names_the_fixed_rules_that_win(self):
        line = overlays.SKILL_LINE
        for rule in ("the gate", "tests for everything", "the bar for blocking questions", "the fixed rules win"):
            self.assertIn(rule, line)
        self.assertTrue(re.search(r"`\.agents/overlays/\{skill\}\.md`", line))


class ReservedLensNameTest(unittest.TestCase):
    """A custom lens may not be named `builder` or after a plugin skill: its overlay would also reach the
    builder's brief or the skill."""

    def profile(self, name: str) -> dict:
        return {**FILLED, "customLenses": {name: {"checklist": "review/x.md", "why": "ours"}}}

    def test_builder_and_skill_names_are_rejected(self):
        for name in ("builder", "working", "answers"):
            with self.subTest(name=name), self.assertRaises(lenses.ProfileError) as e:
                lenses.validate(self.profile(name))
            self.assertIn(repr(name), str(e.exception))
            self.assertIn("plugin skill", str(e.exception))

    def test_the_error_names_the_reserved_names_and_how_to_rename(self):
        with self.assertRaises(lenses.ProfileError) as e:
            lenses.validate(self.profile("stack"))
        message = str(e.exception)
        for name in sorted(set(lenses.RESERVED) | lenses.plugin_skills()):
            self.assertIn(name, message)
        self.assertIn("rename the lens", message)

    def test_other_names_still_pass(self):
        lenses.validate(self.profile("gdpr"))

    def test_skills_and_reserved_names_are_the_overlay_targets_outside_lenses(self):
        self.assertEqual(set(overlays.skills()), lenses.plugin_skills())
        self.assertIn(overlays.BUILDER, lenses.RESERVED)


if __name__ == "__main__":
    unittest.main()
