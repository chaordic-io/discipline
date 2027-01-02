"""The plugin as a whole: `discipline init` into empty repositories, the end-to-end profile flows, and
the texts (no names from the project the method came from, paths and links that resolve, principle
numbering), the workflow's read-only wiring, the manifests and the skills."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
REPO = PLUGIN.parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import __version__, build, config, init, lenses, overlays, paths, plugin, prompt, tasks, yamlconf  # noqa: E402
from test_team import clean_env, read_config, write_config  # noqa: E402
from test_build_loop import rendered  # noqa: E402
from test_prompt import reviewed  # noqa: E402

DISCIPLINE = str(PLUGIN / "bin" / "discipline")

# Names that would tie the generic parts to the project the method was extracted from. Worked examples
# in the stack skill's reference/examples/ may name it; nothing else may.
SOURCE_NAMES = re.compile(r"Hourmark|hourmark|gethourmark|api/internal|web/src/i18n")
# Paths in backticks that point into a set-up repository.
INSTALLED_PATH = re.compile(r"`((?:\.agents|\.claude|docs)/[\w./-]+\.[a-z]+)`")
# Paths in a set-up repository that the texts mention but that are created later, not by `discipline init`.
CREATED_LATER = {"docs/history.md", ".claude/settings.json",
                 ".claude/report.html"}  # written by `discipline report`, ignored by init


def texts(*suffixes: str) -> list[Path]:
    return [p for p in sorted(PLUGIN.rglob("*")) if p.is_file() and p.suffix in suffixes
            and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts]


TEMPLATES = PLUGIN / "skills" / "bootstrap" / "templates"
# The configs `discipline init` copies, YAML since docs/proposals/configs-in-yaml.md §3.1 (task 05): config
# name -> template file.
TEMPLATE_CONFIGS = {"profile": "agents-folder/profile.yaml", "project": "discipline-folder/project.yaml",
                    "units": "discipline-folder/units.yaml"}


def template_config(name: str) -> tuple[dict, str]:
    """(the value, the comments) of a config template: loaded through its schema (`config.load_file`), and
    its comment lines joined into one text, a line break read as a space, so phrases can be looked for."""
    path = TEMPLATES / TEMPLATE_CONFIGS[name]
    lines = [line.strip() for line in path.read_text().splitlines()]
    comments = " ".join(line.lstrip("#").strip() for line in lines if line.startswith("#"))
    return config.load_file(name, path), comments


def git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=clean_env())


class InitTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, *args: str) -> subprocess.CompletedProcess:
        env = clean_env()
        return subprocess.run([DISCIPLINE, *args], cwd=self.repo, capture_output=True, text=True, env=env)

    def test_every_template_has_a_destination(self) -> None:
        for rel in init.template_files():
            if rel not in init.HOME_FILES:
                self.assertIsNotNone(init.target_of(rel), rel)

    def test_init_then_check_passes_with_only_the_template_warning(self) -> None:
        # docs/proposals/configs-in-yaml.md §3.1, §3.4 (task 05): init writes the three configs as YAML, the
        # profile stamped in place with the template's comments kept.
        r = self.run_cmd("init")
        self.assertEqual(r.returncode, 0, r.stderr)
        # A new repository gets the 0.9 layout (docs/proposals/agents-md-and-discipline-home.md §3.2, §3.3):
        # AGENTS.md and the CLAUDE.md that imports it, the project's configs under .discipline/.
        self.assertIn("copied: AGENTS.md", r.stdout)
        self.assertIn("copied: CLAUDE.md", r.stdout)
        self.assertTrue((self.repo / "CLAUDE.md").read_text().startswith("@AGENTS.md\n"))
        for name, rel in TEMPLATE_CONFIGS.items():
            yaml_rel, json_rel = config.names(name, self.repo)
            self.assertEqual(yaml_rel, {"profile": ".agents/profile.yaml", "project": ".discipline/project.yaml",
                                        "units": ".discipline/units.yaml"}[name])
            self.assertIn(f"copied: {yaml_rel}", r.stdout)
            self.assertFalse((self.repo / json_rel).exists(), json_rel)
            if name != "profile":
                self.assertEqual((self.repo / yaml_rel).read_text(), (TEMPLATES / rel).read_text(), yaml_rel)
        template = (TEMPLATES / TEMPLATE_CONFIGS["profile"]).read_text()
        self.assertEqual((self.repo / ".agents/profile.yaml").read_text(),
                         template.replace("discipline: ''", yamlconf.dumps({"discipline": __version__}).strip(), 1))
        (self.repo / "src").mkdir()
        (self.repo / "src/main.txt").write_text("hello\n")
        check = self.run_cmd("check")
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn(".agents/profile.yaml is still the template", check.stdout)
        self.assertNotIn("old format", check.stdout)
        self.assertEqual(self.run_cmd("review", "status").returncode, 0)

    def test_init_keeps_the_older_json_configs_and_adds_no_yaml_beside_them(self) -> None:
        # A project set up before 0.9.0: a second file would be two sources of truth (docs/proposals/
        # configs-in-yaml.md §3.5); init keeps the JSON as it is, unstamped, and points at `config migrate`.
        old = {"profile": {"product": "Invoicing", "kinds": []}, "project": {"gate": "make check"},
               "units": {"lenses": [], "roots": [], "units": []}}
        for name, value in old.items():
            path = self.repo / config.names(name)[1]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value))
        r = self.run_cmd("init")
        self.assertEqual(r.returncode, 0, r.stderr)
        for name, value in old.items():
            yaml_rel, json_rel = config.names(name)
            self.assertFalse((self.repo / yaml_rel).exists(), yaml_rel)
            self.assertEqual((self.repo / json_rel).read_text(), json.dumps(value), "neither stamped nor converted")
            self.assertIn(f"kept (the older JSON format; `discipline config migrate` converts it): {json_rel}", r.stdout)
        self.assertEqual(init.install(self.repo, dry_run=True)["old"], [config.names(n)[1] for n in old])

    def test_every_config_template_loads_through_its_schema_and_explains_each_key(self) -> None:
        for name, rel in TEMPLATE_CONFIGS.items():
            value, _ = template_config(name)  # config.load_file: the schema's errors raise
            self.assertEqual(config.messages(name, value), [], name)
            lines = (TEMPLATES / rel).read_text().splitlines()
            keys = [n for n, line in enumerate(lines) if re.match(r"[A-Za-z_]\w*:", line)]
            self.assertEqual([lines[n].split(":")[0] for n in keys], list(value), name)
            for n in keys:
                self.assertTrue(n > 0 and lines[n - 1].startswith("#"), f"{rel}: `{lines[n]}` has no comment before it")
            self.assertTrue(lines[0].startswith("#"), f"{rel}: a comment at the top")
        self.assertEqual(list(template_config("profile")[0])[0], "discipline", "the stamp's key comes first")

    def test_init_enables_the_plugin_without_touching_existing_settings(self) -> None:
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/settings.json").write_text(json.dumps({"enabledPlugins": {"discipline@chaordic": False}, "x": 1}))
        init.install(self.repo)
        settings = json.loads((self.repo / ".claude/settings.json").read_text())
        self.assertEqual(settings["enabledPlugins"]["discipline@chaordic"], False)  # the user's choice stands
        self.assertEqual(settings["x"], 1)
        self.assertEqual(settings["extraKnownMarketplaces"]["chaordic"]["source"]["repo"], "chaordic-io/discipline")

    def test_per_run_files_are_ignored_once_and_existing_lines_kept(self) -> None:
        (self.repo / ".gitignore").write_text("node_modules/\n.claude/review/run.json")  # no final newline
        init.install(self.repo)
        init.install(self.repo)  # idempotent
        text = (self.repo / ".gitignore").read_text()
        self.assertTrue(text.startswith("node_modules/\n.claude/review/run.json\n"))
        # The runner's lines too, under their own heading (docs/proposals/dag-runner.md §3.6, §3.7).
        # A new repository's lines are the 0.9 layout's (docs/proposals/agents-md-and-discipline-home.md §3.3);
        # the person's own line stays as it is.
        for line in init.GITIGNORE_NEW + init.GITIGNORE_RUNS:
            self.assertEqual(text.count(line), 1, line)
        r = subprocess.run(["git", "check-ignore", ".discipline/review/snapshot.index", ".discipline/review/ledger.jsonl"],
                           cwd=self.repo, capture_output=True, text=True, env=clean_env())
        self.assertEqual(r.stdout.split(), [".discipline/review/snapshot.index"])  # the ledger is committed

    def test_an_upgraded_gitignore_gets_only_the_new_lines(self) -> None:
        # A repository set up with 0.6.0 has the block without `.claude/report.html` (CHANGELOG 0.7.0,
        # Migration) and without `.claude/review/gate.jsonl` (the gate cache, gate-speed task 03): init
        # adds those two lines, in the block's order, and doesn't repeat the heading.
        added = [".claude/review/gate.jsonl", ".claude/report.html"]
        old = [line for line in init.GITIGNORE if line not in added]
        (self.repo / ".gitignore").write_text("node_modules/\n\n" + "\n".join(old) + "\n")
        # The runner's two lines follow under their own heading (docs/proposals/dag-runner.md §3.6, §3.7). Such a
        # repository is on the old layout (its configs under .claude/review/; init.layout), asked for here
        # because this one has only the .gitignore.
        self.assertEqual(init.install(self.repo, layout_=init.OLD)["gitignore"], added + init.GITIGNORE_RUNS[1:])
        text = (self.repo / ".gitignore").read_text()
        self.assertEqual(text.count(init.GITIGNORE[0]), 1)
        self.assertTrue(text.endswith("\n.claude/review/gate.jsonl\n.claude/report.html\n\n"
                                      + "\n".join(init.GITIGNORE_RUNS) + "\n"))

    def test_the_report_written_by_default_is_ignored_by_git(self) -> None:
        init.install(self.repo)
        (self.repo / "README.md").write_text("x\n")
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qm", "set up")
        r = self.run_cmd("report")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.repo / ".claude/report.html").is_file())
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=self.repo,
                                capture_output=True, text=True, env=clean_env()).stdout
        self.assertEqual(status, "")  # nothing to commit: the report is regenerated, not shared

    def test_a_custom_lens_named_after_a_skill_fails_until_renamed_as_the_changelog_says(self) -> None:
        # Names valid in 0.6.0 that 0.7.0 reserves for overlays; the CHANGELOG's migration steps fix it.
        init.install(self.repo)
        (self.repo / "src").mkdir()
        (self.repo / "src/main.txt").write_text("hello\n")
        profile = read_config(self.repo, "profile")
        profile.update({"product": "A static marketing site", "kinds": ["static-site"], "languages": ["en"],
                        "interfaces": [], "performance": "minor", "data": "none"})
        write_config(self.repo, "profile", profile)
        self.assertEqual(self.run_cmd("lenses", "apply").returncode, 0)
        r = self.run_cmd("lenses", "new", "team-working", "--why", "how this team works")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        units = read_config(self.repo, "units")
        units["lenses"].append("team-working")
        units["units"][0]["lenses"].append("team-working")
        write_config(self.repo, "units", units)
        self.assertEqual(self.run_cmd("check").returncode, 0, self.run_cmd("check").stdout)
        # The same lens as a 0.6.0 profile could have named it: `working`, a skill of the plugin.
        old = read_config(self.repo, "profile")
        old["customLenses"] = {"working": {**old["customLenses"].pop("team-working"),
                                           "checklist": ".claude/agents/working-reviewer.md"}}
        write_config(self.repo, "profile", old)
        (self.repo / ".claude/agents/team-working-reviewer.md").rename(self.repo / ".claude/agents/working-reviewer.md")
        failing = self.run_cmd("check")
        self.assertNotEqual(failing.returncode, 0)
        out = failing.stdout + failing.stderr
        self.assertIn("'working'", out)
        for name in sorted(set(lenses.RESERVED) | lenses.plugin_skills()):
            self.assertIn(name, out.split("reserved ones:", 1)[1], name)
        # The migration: rename the key and the checklist, `discipline lenses apply`, put it back on its units.
        write_config(self.repo, "profile", profile | {"customLenses": {
            "team-working": {**old["customLenses"]["working"], "checklist": ".claude/agents/team-working-reviewer.md"}}})
        (self.repo / ".claude/agents/working-reviewer.md").rename(self.repo / ".claude/agents/team-working-reviewer.md")
        self.assertEqual(self.run_cmd("lenses", "apply").returncode, 0)
        units = read_config(self.repo, "units")
        self.assertIn("team-working", units["lenses"])
        units["units"][0]["lenses"].append("team-working")
        write_config(self.repo, "units", units)
        passing = self.run_cmd("check")
        self.assertEqual(passing.returncode, 0, passing.stdout + passing.stderr)

    def test_profile_is_stamped_with_the_version(self) -> None:
        init.install(self.repo)
        profile = read_config(self.repo, "profile")
        self.assertEqual(profile["discipline"], __version__)
        self.assertEqual(list(profile)[0], "discipline")  # the YAML template's first key (configs-in-yaml/05)

    def test_a_yaml_profile_is_stamped_in_place_keeping_its_comments(self) -> None:
        # docs/proposals/configs-in-yaml.md §3.4 (task configs-in-yaml/03): the YAML template (task 05) gets
        # the version by an edit in place. A copy of the templates with the profile as YAML stands in for it.
        templates = self.tmp / "templates"
        shutil.copytree(init.templates(), templates)
        (templates / "agents-folder/profile.yaml").unlink()
        fixture = ("# The project profile: what kind of product this is.\n"
                   "discipline: '0.0'   # the plugin version that wrote it\n"
                   "\n"
                   "# One line on what it is.\n"
                   "product: '<PROJECT>: what it is'\n"
                   "kinds: []\n"
                   "languages: [en]   # the languages users read\n")
        (templates / "agents-folder/profile.yaml").write_text(fixture)
        real = init.templates
        init.templates = lambda: templates
        try:
            result = init.install(self.repo)
        finally:
            init.templates = real
        self.assertIn(".agents/profile.yaml", result["new"])
        self.assertFalse((self.repo / ".agents/profile.json").exists())
        stamped = (self.repo / ".agents/profile.yaml").read_text()
        self.assertEqual(stamped, fixture.replace("discipline: '0.0'", yamlconf.dumps({"discipline": __version__}).strip()))
        self.assertEqual(list(config.load("profile", self.repo))[0], "discipline", "the stamp stays first")

    def test_a_yaml_profile_without_a_stamp_gets_one_at_the_end(self) -> None:
        (self.repo / ".agents").mkdir()
        (self.repo / ".agents/profile.yaml").write_text("# a comment\nproduct: x\n")
        init.stamp_profile(self.repo)
        self.assertEqual((self.repo / ".agents/profile.yaml").read_text(),
                         "# a comment\nproduct: x\n" + yamlconf.dumps({"discipline": __version__}))

    def test_never_overwrites(self) -> None:
        (self.repo / "CLAUDE.md").write_text("mine\n")
        result = init.install(self.repo)
        self.assertIn("CLAUDE.md", result["kept"])
        self.assertEqual((self.repo / "CLAUDE.md").read_text(), "mine\n")

    def test_dry_run_copies_nothing(self) -> None:
        result = init.install(self.repo, dry_run=True)
        self.assertTrue(result["new"])
        # The rules, to adapt, are AGENTS.md's on the 0.9 layout; CLAUDE.md only imports them.
        self.assertIn("AGENTS.md", result["adapt"])
        self.assertIn("CLAUDE.md", result["new"])
        self.assertFalse((self.repo / "CLAUDE.md").exists())
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertFalse((self.repo / ".claude/settings.json").exists())

    def test_statusline_goes_to_home_only_on_request(self) -> None:
        home = self.tmp / "home"
        init.install(self.repo, home=home)
        self.assertFalse((home / ".claude/statusline-usage.sh").exists())
        init.install(self.repo, statusline=True, home=home)
        self.assertTrue((home / ".claude/statusline-usage.sh").exists())

    def test_a_filled_profile_selects_the_lenses_and_check_holds_it(self) -> None:
        init.install(self.repo)
        (self.repo / "src").mkdir()
        (self.repo / "src/main.txt").write_text("hello\n")
        self.assertEqual(self.run_cmd("lenses", "check").returncode, 2, "the template profile must be refused")
        profile = read_config(self.repo, "profile")
        profile.update({"product": "A static marketing site", "kinds": ["static-site"], "languages": ["en"],
                        "interfaces": [], "performance": "minor", "data": "none"})
        write_config(self.repo, "profile", profile)
        failing = self.run_cmd("check")
        self.assertNotEqual(failing.returncode, 0)
        self.assertIn("discipline lenses apply", failing.stdout)
        self.assertEqual(self.run_cmd("lenses", "apply").returncode, 0)
        units = read_config(self.repo, "units")
        self.assertEqual(units["lenses"], ["security", "behaviour", "tests", "architecture", "duplication", "simplicity", "supply-chain"])
        passing = self.run_cmd("check")
        self.assertEqual(passing.returncode, 0, passing.stdout)

    def test_every_installed_path_the_texts_mention_exists(self) -> None:
        init.install(self.repo)
        for text in texts(".md"):
            for m in INSTALLED_PATH.finditer(text.read_text()):
                path = m.group(1)
                # Overlays are the project's own, written when it wants one (tests/test_overlays.py).
                if ("<" in path or "*" in path or path.startswith(".claude/review/") and not config.of(path)
                        or path in CREATED_LATER or path.startswith(".agents/overlays/")):
                    continue
                # A config under either name: init writes the YAML one, a text may still name the older
                # JSON one (docs/proposals/configs-in-yaml.md §3.5 reads it until 1.0).
                # Either place too, until the texts name the new one (docs/proposals/agents-md-and-discipline-home.md
                # §6 step 5): init writes a new repository's configs under .discipline/.
                name = config.of(path)
                self.assertTrue(any((self.repo / p).exists() for p in (config.all_names(name) if name else (path,))),
                                f"{text.relative_to(PLUGIN)} mentions {path}, which init does not create")


class TextTest(unittest.TestCase):
    def test_generic_parts_do_not_name_the_source_project(self) -> None:
        examples = PLUGIN / "skills" / "stack" / "reference" / "examples"
        for text in texts(".md", ".json", ".js", ".py", ".sh"):
            if examples in text.parents or text.parent.name == "tests":
                continue
            for n, line in enumerate(text.read_text().splitlines(), 1):
                self.assertIsNone(SOURCE_NAMES.search(line), f"{text.relative_to(PLUGIN)}:{n}: {line.strip()}")

    def test_relative_links_resolve(self) -> None:
        for doc in texts(".md"):
            for target in re.findall(r"\]\(([^)#:]+)\)", doc.read_text()):
                self.assertTrue((doc.parent / target).exists(), f"{doc.relative_to(PLUGIN)} links to {target}")
        readme = REPO / "README.md"
        if readme.exists():
            for target in re.findall(r"\]\(([^)#:]+)\)", readme.read_text()):
                self.assertTrue((REPO / target).exists(), f"README.md links to {target}")

    def test_principles_and_criteria_are_numbered_and_every_citation_exists(self) -> None:
        """E1..En (/discipline:engineering) and S1..Sn (/discipline:stack): numbered without gaps; every
        E- or S-number cited anywhere exists."""
        series = {
            "E": set(re.findall(r"\*\*(E\d+)\. ", plugin.skill_file("engineering").read_text())),
            "S": set(re.findall(r"\*\*(S\d+)\. ", (PLUGIN / "skills/stack/reference/choosing-a-stack.md").read_text())),
        }
        for prefix, ids in series.items():
            self.assertTrue(ids, prefix)
            self.assertEqual(ids, {f"{prefix}{n}" for n in range(1, len(ids) + 1)}, f"{prefix} numbered without gaps")
        docs = texts(".md", ".js", ".py") + ([REPO / "README.md"] if (REPO / "README.md").exists() else [])
        for doc in docs:
            if doc.parent.name == "tests":
                continue
            text = re.sub(r"noqa:[^\n]*", "", doc.read_text())  # linter codes such as E402 are not citations
            text = text.replace("E11 onwards", "")  # where a project's own principles start
            for prefix, ids in series.items():
                for cited in re.findall(rf"\b{prefix}(\d+)\b", text):
                    self.assertIn(f"{prefix}{cited}", ids, f"{doc} cites {prefix}{cited}")

    def test_checklists_and_workflow_are_generic(self) -> None:
        for path in [*(PLUGIN / "agents").glob("*.md"), PLUGIN / "workflows" / "review-loop.js"]:
            text = path.read_text()
            self.assertNotIn("ADAPT", text, path.name)
            self.assertNotIn("<PROJECT>", text, path.name)

    def test_checklists_are_numbered_from_one_without_gaps(self) -> None:
        for path in sorted((PLUGIN / "agents").glob("*.md")):
            nums = [int(n) for n in re.findall(r"^(\d+)\.", path.read_text(), re.M)]
            if nums:
                self.assertEqual(nums, list(range(1, len(nums) + 1)), path.name)

    def test_every_lens_checklist_suggests_kinds_for_its_findings(self) -> None:
        # Findings carry a `kind` (workflows/review-loop.js), so repeats can be counted; each checklist
        # suggests a few, as kebab-case slugs the schema accepts.
        for lens, name in lenses.CATALOGUE.items():
            text = plugin.agent_file(name).read_text()
            lines = [l for l in text.splitlines() if l.startswith("**Kinds:**")]
            self.assertEqual(len(lines), 1, lens)
            kinds = re.findall(r"`([^`]+)`", lines[0].split("wherever it fits:", 1)[1])
            self.assertGreaterEqual(len(kinds), 3, lens)
            self.assertEqual(len(kinds), len(set(kinds)), lens)
            for k in kinds:
                self.assertRegex(k, r"^[a-z0-9]+(-[a-z0-9]+)*$", f"{lens}: {k}")
                self.assertLessEqual(len(k), 40, f"{lens}: {k}")

    def test_every_lens_has_its_checklist_and_the_example_units_use_them_all(self) -> None:
        for lens, name in lenses.CATALOGUE.items():
            path = plugin.agent_file(name)
            self.assertTrue(path.exists(), lens)
            self.assertIn(f"`{lens}` section of `.agents/review-context.md`", path.read_text(), lens)
        units, _ = template_config("units")
        self.assertEqual(units["lenses"], list(lenses.CATALOGUE))
        self.assertEqual({l for u in units["units"] for l in u["lenses"]}, set(lenses.CATALOGUE))
        context = (init.templates() / "agents-folder/review-context.md").read_text()
        for lens in lenses.CATALOGUE:
            self.assertIn(f"\n## {lens}\n", context, lens)

    def test_the_custom_lens_template_is_written_like_the_built_in_checklists(self) -> None:
        text = (PLUGIN / "skills" / "bootstrap" / "reference" / "lens-checklist.md").read_text()
        self.assertIn("`{name}` section of `.agents/review-context.md`", text)
        self.assertIn("READ-ONLY", text)
        self.assertIn("tools: Read, Grep, Glob, Bash\n", text)
        self.assertEqual([int(n) for n in re.findall(r"^(\d+)\.", text, re.M)], [1, 2])

    def test_workflow_takes_its_lenses_from_the_plan_and_runs_reviewers_read_only(self) -> None:
        workflow = (PLUGIN / "workflows" / "review-loop.js").read_text()
        self.assertIn("const LENSES = Array.isArray(plan.lenses)", workflow)
        self.assertIn("SECOND_OPINION = plan.secondOpinion", workflow)
        self.assertIn("const READER = 'discipline:review-reader'", workflow)
        self.assertIn("const RP = 'discipline review'", workflow)
        self.assertTrue((PLUGIN / "agents" / "review-reader.md").exists())
        for label in ("review:", "delta:"):
            call = workflow[workflow.index(f"label: `{label}"):]
            self.assertIn("agentType: READER", call[: call.index("\n")], label)
        # Every verifier (the first and the retry of a silent one) goes through askVerifier, which runs read-only;
        # every second verifier (and, since review finding review-loop#1, its retry) through askSecond, likewise.
        for ask in ("askVerifier", "askSecond"):
            body = workflow[workflow.index(f"const {ask} = "):]
            body = body[: body.index("\nconst ", 1)]
            self.assertIn("{ label, phase: 'Verify', schema: VERDICTS, agentType: READER }", body, ask)
        for ask, label in (("askVerifier", "verify:"), ("askVerifier", "verify-again:"),
                           ("askSecond", "verify2:"), ("askSecond", "verify2-again:")):
            self.assertIn(f"{ask}(", workflow[: workflow.index(f"`{label}")].rsplit("\n", 1)[-1] + workflow[workflow.index(f"`{label}") - 40: workflow.index(f"`{label}")], label)
        self.assertIn("name: 'review-loop'", workflow)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class AffectedGatePromptTest(unittest.TestCase):
    """docs/proposals/gate-speed.md §3.3: with an `affectedGate`, the build loop's builder and the review
    loop's fixer are told to run `discipline gate --affected` (the command, not prose); without one, the
    project's prose as before. Run through tests/run_workflow.js with scripted agents."""

    COMMAND = "`discipline gate --affected`"
    # 8cfd235: a gate that outlasts the shell's default timeout went to the background and its pass was
    # read as a failure; `discipline gate --affected` can run the full gate, so both prompts say this.
    LONG = "in the foreground with the longest timeout your shell tool allows (600000 ms), never in the background"

    def prompts(self, script: str, responses: dict, workflows: dict | None = None) -> dict:
        stdin = json.dumps({"script": str(PLUGIN / "workflows" / script), "args": {}, "responses": responses,
                            "workflows": workflows or {}})
        out = subprocess.run(["node", str(PLUGIN / "tests" / "run_workflow.js")], input=stdin, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)["prompts"]

    # The agents run `discipline prompt <role>` and follow it (task harness-independence/01 moved the text
    # there from the workflows): what they act on, built from the plan's settings in a temporary repository.
    def built(self, prompts: dict, label: str, settings: dict) -> str:
        return rendered({"prompts": prompts}, label, settings)

    def reviewed(self, prompts: dict, label: str, plan: dict) -> str:
        return reviewed(prompts, plan, [label])[label]

    def builder(self, **settings) -> str:
        t = {"id": "invoicing/01", "title": "Numbers", "file": "docs/tasks/invoicing/01-numbers.md",
             "proposal": "docs/proposals/invoicing.md", "owns": ["src/billing/"], "units": ["billing"], "brief": "## Brief\n"}
        plan = {"selected": [t], "waiting": [], "blocked": [], "reviewPending": [], "done": 0,
                "assumptions": {"open": 0, "blocking": 0, "answered": 0, "discuss": 0, "unclear": 0},
                "settings": {"build": {"concurrency": 1, "maxTasks": 8}, "commits": {"by": "user", "granularity": "task"},
                             "gate": "make check", "fixGate": "make lint", "targetedChecks": "one module", **settings},
                "quota": {"ok": True}}
        ok = {"ok": True, "output": "fine"}
        responses = {"plan:1": plan, "prepare:invoicing/01": {"ok": True, "path": "/repo"},
                     "build:invoicing/01": {"finished": True, "assumptions": [], "summary": "s", "problems": []},
                     "integrate:invoicing/01": ok, "built:invoicing/01": ok,
                     "plan:2": {**plan, "selected": []}}
        review = {"reviewed": ["billing"], "failedUnits": [], "stoppedForQuota": False}
        prompts = self.prompts("build-loop.js", responses, {"discipline:review-loop": review})
        return self.built(prompts, "build:invoicing/01", plan["settings"])

    def fixer(self, **project) -> str:
        finding = {"lens": "behaviour", "severity": "medium", "file": "src/a.py", "title": "D1", "type": "defect",
                   "kind": "off-by-one", "scenario": "s", "fix": "f"}
        plan = {"lenses": ["behaviour"], "quota": {"ok": True, "known": False}, "open": [], "project": project,
                "selected": [{"unit": "core", "lenses": ["behaviour"], "reason": "changed"}], "remainingUnits": 0, "uncovered": []}
        responses = {"plan": plan, "touched": {"files": []},
                     "review:core": {"findings": [finding], "coverage": [], "skipped": []},
                     "verify:core": {"verdicts": [{"index": 0, "real": True, "reason": "yes"}]},
                     "fix": {"fixed": ["core#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []},
                     "delta:1": {"findings": [], "coverage": [], "skipped": []}}
        return self.reviewed(self.prompts("review-loop.js", responses), "fix", plan)

    def test_the_builder_runs_the_affected_gate_when_there_is_one(self):
        prompt = self.builder(affectedGate="go test {files}")
        self.assertIn(f"run the fast gate: {self.COMMAND}", prompt)
        self.assertNotIn("make lint", prompt)
        self.assertIn(self.LONG, prompt)
        prompt = self.builder(affectedGate="")
        self.assertIn("run the fast gate: make lint", prompt)
        self.assertNotIn("discipline gate", prompt)

    def test_the_builder_is_told_the_loop_runs_the_smoke_command_when_there_is_one(self):
        """gate-speed.md §3.8, build step 12: `build plan` passes `smoke`; unset, the prompt is as before."""
        prompt = self.builder(smoke="make smoke")
        self.assertIn("The loop runs the full gate (make check) and then the project's smoke command (make smoke), "
                      "which starts the product and checks it from outside, itself.", prompt)
        prompt = self.builder(smoke="")
        self.assertIn("The loop runs the full gate (make check) itself.", prompt)
        self.assertNotIn("smoke", prompt)

    def test_a_commit_refused_by_the_smoke_command_gets_the_batch_repair(self):
        """`build commit` refused by the smoke command (build.SMOKE_FAILS) is handled as a failing gate: one
        repair over the batch, told the smoke command failed, then the commit again."""
        t = {"id": "invoicing/01", "title": "Numbers", "file": "docs/tasks/invoicing/01-numbers.md",
             "proposal": "docs/proposals/invoicing.md", "owns": ["src/billing/"], "units": ["billing"], "brief": "## Brief\n"}
        plan = {"selected": [t], "waiting": [], "blocked": [], "reviewPending": [], "done": 0,
                "assumptions": {"open": 0, "blocking": 0, "answered": 0, "discuss": 0, "unclear": 0},
                "settings": {"build": {"concurrency": 1, "maxTasks": 8}, "commits": {"by": "agent", "push": "user"},
                             "gate": "make check", "smoke": "make smoke", "fixGate": "make lint", "targetedChecks": "one module"},
                "quota": {"ok": True}}
        ok = {"ok": True, "output": "fine"}
        built = {"ok": True, "output": json.dumps({"id": "invoicing/01", "units": ["billing"], "lines": 3})}
        refused = {"ok": False, "output": f"{build.SMOKE_FAILS} (`make smoke`) fails:\nGET /health: 503"}
        done = {"finished": True, "assumptions": [], "summary": "s", "problems": []}
        responses = {"plan:1": plan, "prepare:invoicing/01": {"ok": True, "path": "/repo"}, "build:invoicing/01": done,
                     "integrate:invoicing/01": ok, "built:invoicing/01": built, "commit:1": refused, "confine:1": ok,
                     "batch-repair:1": done, "unconfine:1": ok, "commit-again:1": ok, "plan:2": {**plan, "selected": []}}
        review = {"reviewed": ["billing"], "failedUnits": [], "stoppedForQuota": False}
        prompts = self.prompts("build-loop.js", responses, {"discipline:review-loop": review})
        self.assertIn("batch-repair:1", prompts)
        repair = self.built(prompts, "batch-repair:1", plan["settings"])
        self.assertIn("the project's full gate (make check), or the smoke command run after it (make smoke), fails on them", repair)
        self.assertIn("GET /health: 503", repair)
        self.assertIn("commit-again:1", prompts)

    def test_the_fixer_runs_the_affected_gate_when_there_is_one(self):
        prompt = self.fixer(fixGate="make lint", affectedTests="the tests you touched", affectedGate="pytest --testmon")
        self.assertIn(f"run your gate ONCE: {self.COMMAND}", prompt)
        self.assertNotIn("the tests you touched", prompt)
        self.assertIn(self.LONG, prompt)
        for unset in ({}, {"affectedGate": ""}, {"affectedGate": "<the affected checks>"}, {"affectedGate": 3}):
            prompt = self.fixer(fixGate="make lint", affectedTests="the tests you touched", **unset)
            self.assertIn("run your gate ONCE: make lint plus the tests you touched", prompt, unset)
            self.assertNotIn("discipline gate", prompt, unset)


class ProjectTemplateTest(unittest.TestCase):
    """The project settings `discipline init` copies keep the generic test globs its comment and the
    CHANGELOG promise: a repository set up fresh and one upgraded count the same files as tests."""

    def test_affected_gate_is_offered_empty(self) -> None:
        """gate-speed §3.3: the template has the key, empty (no affected gate) until bootstrap fills it."""
        # Its `_comment` and `_adapt` keys became comments (docs/proposals/configs-in-yaml.md §3.1, task 05).
        template, comments = template_config("project")
        self.assertEqual(template["affectedGate"], "")
        self.assertIn("{files}", comments)
        self.assertIn("`discipline gate --affected`", comments)
        self.assertIn("ADAPT: set name, gate, affectedGate", comments)

    def test_bootstrap_reads_its_later_steps_with_the_old_places_on_the_old_layout(self) -> None:
        """Review finding method#1 (E10): step 3 says init keeps the pre-0.9 layout; the same step tells the
        agent to read the later steps' `AGENTS.md` and `.discipline/*.yaml` as the old places and to create
        neither new place, so the guide never starts a half-migration (`paths.both_places`)."""
        text = " ".join((PLUGIN / "skills/bootstrap/SKILL.md").read_text().split())
        step = text.split("3. **Copy the templates:**", 1)[1].split(" 4. ", 1)[0]
        keeps = step.index("it keeps that layout and moves nothing")
        rest = step[keeps:]
        for phrase in ("`AGENTS.md` is `CLAUDE.md`", "`.claude/review/project.yaml` and `.claude/review/units.yaml`",
                       "create neither new place", "`discipline migrate`"):
            self.assertIn(phrase, rest)
        self.assertEqual(paths.LOCATIONS["instructions"].old, "CLAUDE.md")
        self.assertEqual(paths.LOCATIONS["units"].old + ".yaml", ".claude/review/units.yaml")
        self.assertEqual(paths.LOCATIONS["project"].old + ".yaml", ".claude/review/project.yaml")

    def test_smoke_is_offered_empty_and_bootstrap_asks_only_where_something_runs(self) -> None:
        """gate-speed §3.8, build step 12: the template has `smoke`, empty (nothing changes) until bootstrap
        fills it, and documents it; bootstrap asks for it only for products with something to run, and
        /discipline:stack gives examples marked as examples. The template's empty value is no smoke command."""
        template, comments = template_config("project")  # comments: the JSON `_comment` until task 05
        self.assertEqual(template["smoke"], "")
        self.assertEqual(tasks.smoke_settings(template["smoke"]), ("", tasks.SMOKE_TIMEOUT))
        self.assertEqual(config.messages("project", template, only=("smoke",)), [])
        # The comment sits on the `smoke:` key itself, so it no longer names it (configs-in-yaml/05).
        for words in ("`discipline tasks built --strict`", "`discipline build commit`", "300 seconds",
                      "{command: ..., timeout: seconds}", "lint and tests stay the gate"):
            self.assertIn(words, comments)
        self.assertIn("smoke (or leave it empty when there is nothing to run)", comments)
        self.assertEqual(tasks.SMOKE_TIMEOUT, 300.0)  # the 300 seconds the copy promises
        bootstrap = (PLUGIN / "skills/bootstrap/SKILL.md").read_text()
        row = next(line for line in bootstrap.splitlines() if line.startswith("| 7b |"))
        self.assertIn("Only when the product has something to run", row)
        for kind in ("`web-app`", "`backend-service`", "`mobile-app`", "`desktop-app`"):
            self.assertIn(kind, row)
            self.assertIn(kind.strip("`"), lenses.KINDS)
        # project.json became project.yaml (docs/proposals/configs-in-yaml.md §3.1, §3.6, task 06).
        self.assertIn("`project.yaml` (`smoke`", row)
        stack = (PLUGIN / "skills/stack/SKILL.md").read_text()
        self.assertIn("**smoke command** (`smoke`)", stack)
        self.assertIn("Examples, to adapt, not to copy: an HTTP health check after start-up", stack)
        for example in ("a browser script", "a run of the CLI"):
            self.assertIn(example, stack)

    def test_who_pushes_is_offered_with_who_commits(self) -> None:
        """gate-speed §3.6: `commits.push` next to `commits.by`, the user by default, as `build.settings` reads it;
        bootstrap batch 3 question 1 writes both, and the comment names `pushDefault`."""
        template, comments = template_config("project")  # comments: the JSON `_comment` until task 05
        self.assertEqual((template["commits"]["by"], template["commits"]["push"]), ("user", "user"))
        self.assertEqual(build.DEFAULTS["commits"]["push"], "user")
        self.assertIs(build.DEFAULTS["commits"]["pushDefault"], False)
        self.assertIn("`pushDefault`", comments)
        self.assertIn("`discipline build push`", comments)
        skill = (PLUGIN / "skills/bootstrap/SKILL.md").read_text()
        row = next(line for line in skill.splitlines() if line.startswith("| 1 | Who commits and pushes?"))
        self.assertIn("`commits.by`", row)
        self.assertIn("`commits.push`", row)
        # Review finding method#1: agents
        # pushing gets a follow-up on the default branch, recommended no, so `pushDefault` is never set unasked.
        self.assertIn("may agents push the default branch?", row)
        self.assertIn("`commits.pushDefault: true` only when the user answered yes to the follow-up", row)
        self.assertIn("Follow-up: no", row)
        working = (PLUGIN / "skills/bootstrap/templates/agents-folder/WORKING.md").read_text()
        self.assertIn("say whether agents may push the default branch (bootstrap batch 3\n  question 1 asks)", working)
        help_text = subprocess.run([str(PLUGIN / "bin" / "discipline"), "build", "--help"], capture_output=True, text=True).stdout
        self.assertIn("discipline build push", help_text)

    def test_test_globs_are_left_to_the_defaults(self) -> None:
        template, comments = template_config("project")  # comments: the JSON `_comment` until task 05
        self.assertEqual(template.get("testGlobs", tasks.DEFAULT_TEST_GLOBS), tasks.DEFAULT_TEST_GLOBS)
        for glob in tasks.DEFAULT_TEST_GLOBS:  # the comment names each default
            self.assertIn(glob.removeprefix("**/").replace("/**", "/"), comments)


class AnswersSkillTest(unittest.TestCase):
    """The answers skill uses only commands and flags that exist (prompts are code: E10)."""

    def test_every_command_it_names_exists(self) -> None:
        text = (PLUGIN / "skills" / "answers" / "SKILL.md").read_text()
        for needle in ("discipline assumptions settle", "--decision", "--owns", "--proposal", "discipline decisions new",
                       "--kind product", "--by people", "--people", "discipline check"):
            self.assertIn(needle, text)
        assumptions = subprocess.run([str(PLUGIN / "bin" / "discipline"), "assumptions", "settle", "--help"],
                                     capture_output=True, text=True).stdout
        for flag in ("--decision", "--owns", "--proposal", "--people"):
            self.assertIn(flag, assumptions)
        build_loop = (PLUGIN / "workflows" / "build-loop.js").read_text()
        self.assertIn("discipline doc answers", build_loop)

    def help_of(self, *command: str) -> str:
        out = subprocess.run([str(PLUGIN / "bin" / "discipline"), *command, "--help"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, (command, out.stderr))
        return out.stdout

    def test_the_flags_it_gives_each_command_are_that_commands_own(self) -> None:
        text = (PLUGIN / "skills" / "answers" / "SKILL.md").read_text()
        decisions_new = self.help_of("decisions", "new")
        # The skill passes `--kind product`, `--by people` or `--by together`, and `--people`, to `decisions new`.
        self.assertIn("--kind {product,technical}", decisions_new)
        self.assertIn("--by {agent,together,people}", decisions_new)
        self.assertIn("--people PEOPLE", decisions_new)
        self.assertIn("--by together", text)
        self.assertIn("(or `--json`)", text)
        self.assertIn("--json", self.help_of("assumptions"))
        self.assertIn("settle <proposal>#aN --decision <file>", text)
        self.assertIn("--people <who answered>", text.split("**Settle it:**", 1)[1])  # an uncommitted tick names them

    def test_a_change_settled_through_a_proposal_uses_the_flag_settle_has(self) -> None:
        text = " ".join((PLUGIN / "skills" / "answers" / "SKILL.md").read_text().split())
        settle = text.split("**Settle it:**", 1)[1].split("3. **Items to discuss**", 1)[0]
        self.assertIn("--via-proposal <name>", settle)
        self.assertIn("`status: proposal`", settle)
        self.assertIn("docs/proposals/TEMPLATE.md", settle)
        self.assertTrue((PLUGIN / "skills" / "bootstrap" / "templates" / "docs" / "proposals" / "TEMPLATE.md").is_file())
        settle_help = self.help_of("assumptions", "settle")
        self.assertIn("--via-proposal NAME", settle_help)
        self.assertIn("no task is made", " ".join(settle_help.split()))

    def test_an_unattended_run_tests_ticks_against_head_including_untracked_checklists(self) -> None:
        # `git diff` alone compares with the index: it misses staged ticks and checklists never committed.
        text = " ".join((PLUGIN / "skills" / "answers" / "SKILL.md").read_text().split())
        rule = text.split("**Unattended runs take committed answers only.**", 1)[1].split("**Read the answer.**", 1)[0]
        self.assertIn("`git status --porcelain -- docs/assumptions/<file>`", rule)
        self.assertIn("`git diff HEAD -- docs/assumptions/<file>`", rule)
        self.assertIn("`??`", rule)
        self.assertNotIn("`git diff -- docs/assumptions/`", rule)


def cli_subcommands(usage_help: str) -> set[str] | None:
    """The subcommand choices a command's usage lists (`{plan,show,...}`, or a metavar `build|review|...` as
    `discipline run` gives them), or None when it has none."""
    usage = usage_help.split("\n\n", 1)[0].split()
    for before, token in zip(["", *usage], usage):
        if before.startswith("-"):  # a required `--kind {a,b}` is a flag's choices
            continue
        choices = re.fullmatch(r"\{([a-z][a-z,-]*)\}", token)
        if choices:
            return set(choices.group(1).split(","))
        # Regression (task dag-runner/12): `discipline run` names its subcommands as a metavar, so no
        # subcommand or flag of `discipline run ...` was checked at all.
        if re.fullmatch(r"[a-z][a-z-]*(?:\|[a-z][a-z-]*)+", token):
            return set(token.split("|"))
    return None


def command_span_error(span: str) -> str | None:
    """Why a `discipline ...` span names a command or flag that doesn't exist, or None when it all does."""
    words = span.split()
    command = [w for w in words[1:3] if re.fullmatch(r"[a-z][a-z-]*", w)]
    top = subprocess.run([DISCIPLINE, *command[:1], "--help"], capture_output=True, text=True)
    if top.returncode != 0:
        return f"{span}: no command {command[:1]}: {top.stderr}"
    choices = cli_subcommands(top.stdout)
    out = top
    if len(command) == 2 and choices is not None:  # the second word must be one of its subcommands
        if command[1] not in choices:
            return f"{span}: {command[1]!r} is not a subcommand of {command[0]!r} ({sorted(choices)})"
        out = subprocess.run([DISCIPLINE, *command, "--help"], capture_output=True, text=True)
        if out.returncode != 0:
            return f"{span}: {out.stderr}"
    missing = [flag for flag in re.findall(r"--[a-z][a-z-]*", span) if flag not in out.stdout]
    return f"{span}: unknown flags {missing}" if missing else None


class RetroSkillTest(unittest.TestCase):
    """The retro skill (docs/proposals/feedback-loop.md §3, build step 4): it names only commands and flags
    that exist (prompts are code: E10), and it keeps to what the proposal allows it."""

    TEXT = (PLUGIN / "skills" / "retro" / "SKILL.md").read_text()

    def span_error(self, span: str) -> str | None:
        return command_span_error(span)

    def test_every_command_and_flag_it_names_exists(self) -> None:
        spans = re.findall(r"`(discipline [^`]+)`", self.TEXT)
        self.assertTrue(spans)
        for span in spans:
            self.assertIsNone(self.span_error(span))

    def test_the_command_check_catches_a_misspelled_subcommand_or_flag(self) -> None:
        # A second word is an argument only where the command has no subcommands (`discipline trace <ref>`).
        self.assertIsNone(self.span_error("discipline trace <proposal>/<NN>"))
        self.assertIsNone(self.span_error("discipline review show <unit>"))
        for wrong in ("discipline review shwo <unit>", "discipline decisions lsit --area method",
                      "discipline decisions list --araa method", "discipline retrro --json",
                      "discipline review evidence --json-only"):
            self.assertIsNotNone(self.span_error(wrong), wrong)

    def test_retro_proposals_and_their_decisions_carry_the_area_the_retro_looks_up(self) -> None:
        # Step 3 looks earlier retro decisions up under `method`, so step 6 must tag them with it (generic:
        # a user's spec areas are product areas, never `method`).
        text = " ".join(self.TEXT.split())
        self.assertIn("`discipline decisions list --area method`", text)
        step6 = text.split("6. **Write the proposal**", 1)[1]
        self.assertIn("`area:` always `method`", step6)
        self.assertIn("take `--area method`", step6)

    def test_it_reads_the_signals_the_retro_command_gives(self) -> None:
        self.assertIn("discipline retro --json", self.TEXT)
        names = set(re.findall(r"^\s*\| `(\w+)` \|", self.TEXT, re.M))
        retro_help = subprocess.run([DISCIPLINE, "retro", "--help"], capture_output=True, text=True).stdout
        documented = set(re.findall(r"^  (\w+) {2,}", retro_help, re.M))
        self.assertEqual(names, documented)
        for key in ("refutedShare", "silent", "repeated", "changedShare", "openDays", "repairRate", "failing"):
            self.assertIn(key, retro_help, key)

    def test_it_proposes_no_setting_the_code_does_not_read(self) -> None:
        # E10, "claims match the code": the retro proposes the batch size (`build.batch`, gate-speed/05) and
        # the affected-checks gate (`affectedGate`, gate-speed/04), both built; the code is asserted directly.
        from discipline import build, gate  # noqa: PLC0415
        self.assertEqual(build.DEFAULTS["build"]["batch"], {"tasks": 1})
        self.assertEqual(build.batch_limits({"tasks": 3, "lines": 40}, True), {"tasks": 3, "lines": 40})
        self.assertTrue(callable(gate.affected_gate_command))
        gate_help = subprocess.run([DISCIPLINE, "gate", "--help"], capture_output=True, text=True).stdout
        self.assertIn("--affected", gate_help)
        quality = re.search(r"^\s*\| `quality` \|.*$", self.TEXT, re.M).group(0)
        gates = re.search(r"^\s*\| `gates` \|.*$", self.TEXT, re.M).group(0)
        self.assertIn("`affectedGate`", gates)
        self.assertIn("`discipline gate --affected`", gates)
        self.assertNotIn("no affected-checks setting yet", gates)
        self.assertIn("`build.batch`", quality)
        # Written in YAML since docs/proposals/configs-in-yaml.md §3.6 (task 06): the JSON form was `{"tasks": N, ...}`.
        self.assertIn("`tasks: N` and `lines: M`", quality)
        self.assertIn("`affectedGate`", quality)
        self.assertNotIn("there is no batch-size setting", quality)

    def test_it_proposes_and_never_loosens_the_fixed_rules_or_sends_lessons(self) -> None:
        text = " ".join(self.TEXT.split())
        self.assertIn("docs/proposals/retro-<YYYY-MM-DD>.md", text)
        self.assertIn("`docs/proposals/TEMPLATE.md`", text)
        self.assertIn("each citing its signal", text)
        self.assertIn("Never the plugin's files", text)
        rules = text.split("**Never loosen the fixed rules,**", 1)[1]
        for rule in ("the gate rule", "tests for everything", "the bar for blocking questions"):
            self.assertIn(rule, rules)
        self.assertIn("review finds, the gate enforces", text)
        self.assertIn("The skill never sends it", text)


class TasksSkillTest(unittest.TestCase):
    """The tasks guide (docs/proposals/accept-to-build.md §3.3, §3.5 "Substance", build step 3): it names
    only commands and flags that exist (prompts are code: E10), checks the substance before writing any
    task, and the working guide points to it."""

    TEXT = (PLUGIN / "skills" / "tasks" / "SKILL.md").read_text()

    def commands(self) -> list[str]:
        """Every `discipline ...` the guide names: in backticks, and in its code blocks (continued lines joined)."""
        spans = re.findall(r"`(discipline [^`]+)`", self.TEXT)
        for block in re.findall(r"```\n(.*?)```", self.TEXT, re.S):
            spans += [l.strip() for l in block.replace("\\\n", " ").splitlines() if l.strip().startswith("discipline ")]
        return spans

    def test_every_command_and_flag_it_names_exists(self) -> None:
        spans = self.commands()
        for needed in ("discipline proposals return", "discipline tasks new", "discipline tasks list --proposal",
                       "discipline check", "discipline proposals accept"):
            self.assertTrue(any(s.startswith(needed) for s in spans), needed)
        for span in spans:
            self.assertIsNone(command_span_error(span))
        # Each flag the guide names, in a span or in its prose (`--check structure`), is one its command has:
        # checked against that command's help, so a renamed or removed flag fails here.
        for command, flags in ((["proposals", "return"], ("--reason", "--question", "--check")),
                               (["tasks", "new"], ("--proposal", "--owns", "--depends-on", "--spec", "--acceptance",
                                                   "--exclusive", "--alone", "--draft"))):
            help_text = subprocess.run([DISCIPLINE, *command, "--help"], capture_output=True, text=True).stdout
            for flag in flags:
                self.assertIn(flag, self.TEXT, flag)
                self.assertRegex(help_text, rf"(?<![\w-]){re.escape(flag)}(?![\w-])", (command, flag))

    def test_the_substance_check_comes_before_any_task_and_it_ends_with_the_checks(self) -> None:
        text = " ".join(self.TEXT.split())
        substance = text.index("## 2. The substance check")
        self.assertLess(substance, text.index("## 3. Write the tasks"))
        check = text[substance:text.index("## 3. Write the tasks")]
        for needed in ("why it is wanted", "`docs/SPEC.md` section 0", "**what** to build", "**where**",
                       "**what done looks like**", "acceptance test", "counts as said", "write no task",
                       "`--draft` task", "the reason"):
            self.assertIn(needed, check, needed)
        end = text[text.index("## 4. Check"):]
        self.assertLess(end.index("`discipline tasks list --proposal <name>`"), end.index("`discipline check`"))

    def test_the_working_guide_points_to_it_and_records_acceptance_with_the_command(self) -> None:
        working = " ".join((PLUGIN / "skills/working/SKILL.md").read_text().split())
        step = working.split("**From proposal to tasks.**", 1)[1].split("- **The queue**", 1)[0]
        self.assertIn("`/discipline:tasks`", step)
        self.assertIn("`discipline doc tasks`", step)
        self.assertIn("`discipline proposals return`", step)
        self.assertLess(len(step), 600)  # a pointer: the steps themselves are in the tasks guide
        loop = working.split("2. **Proposal for features.**", 1)[1].split("3. **Spec first.**", 1)[0]
        self.assertIn("`discipline proposals accept <name> --by <person>`", loop)
        self.assertIn("on their word", loop)
        self.assertIn("commit it on its own", loop)


class FeedbackLoopDocsTest(unittest.TestCase):
    """The docs of the feedback loop (docs/proposals/feedback-loop.md, build step 6) claim only what is
    built: the README's command table names every command and subcommand, every `discipline ...` it and
    the 0.7.0 changelog name exists, and the guides point to the retro and leave overlays to the project."""

    README = (REPO / "README.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()

    def section(self, text: str, heading: str) -> str:
        start = text.index(f"\n{heading}\n")
        end = text.find("\n## ", start + len(heading) + 2)
        return text[start:end if end != -1 else len(text)]

    def release(self) -> str:
        """The 0.7.0 release notes, found by version so the heading's status or date can change."""
        headings = re.findall(r"^## 0\.7\.0\b.*$", self.CHANGELOG, re.MULTILINE)
        self.assertEqual(len(headings), 1, "the CHANGELOG has one 0.7.0 heading")
        return self.section(self.CHANGELOG, headings[0])

    def test_the_command_table_names_every_command_and_subcommand(self) -> None:
        from discipline import cli  # noqa: PLC0415
        table = self.section(self.README, "## The `discipline` command")
        firsts = [row.split(" | ", 1)[0] for row in table.splitlines() if row.startswith("| `discipline")]
        for name in cli.COMMANDS:
            rows = " ".join(f for f in firsts if re.search(rf"`discipline {re.escape(name)}\b", f)
                            or re.search(rf"`{re.escape(name)}`", f))
            self.assertTrue(rows, f"the README's command table has no row for `discipline {name}`")
            usage = subprocess.run([DISCIPLINE, name, "--help"], capture_output=True, text=True).stdout
            for sub in sorted(cli_subcommands(usage) or ()):
                self.assertRegex(rows, rf"(?<![\w-]){re.escape(sub)}(?![\w-])", f"`discipline {name} {sub}`")

    def test_every_skill_is_in_the_parts_table_and_the_layout(self) -> None:
        layout = next(l for l in self.README.splitlines() if l.strip().startswith("skills/"))
        for skill in sorted(lenses.plugin_skills()):
            self.assertIn(f"| `/discipline:{skill}` |", self.README, skill)
            self.assertIn(skill, layout, skill)

    def test_every_command_and_flag_the_readme_and_the_release_name_exists(self) -> None:
        spans = re.findall(r"`(discipline [^`]+)`", self.README + self.release())
        self.assertGreater(len(spans), 40)
        for span in sorted(set(spans)):
            self.assertIsNone(command_span_error(span))

    def test_the_feedback_loop_is_described_where_it_belongs(self) -> None:
        loop = " ".join(self.section(self.README, "## The feedback loop").split())
        for claim in ("`discipline retro [--since DATE] [--json]`", "`discipline report [--since DATE] [--out PATH]`",
                      "`/discipline:retro`", "`.agents/overlays/<name>.md`", "`discipline overlays`",
                      "`/discipline:upgrade` leaves them alone", "`.claude/report.html`"):
            self.assertIn(claim, loop)
        self.assertIn("| **Improvement** |", self.README)  # the software factory table
        self.assertIn(f"{overlays.MAX_LINES} lines", loop)
        self.assertIn("docs/proposals/retro-<YYYY-MM-DD>.md", loop)
        self.assertIn("docs/proposals/retro-<YYYY-MM-DD>.md", (PLUGIN / "skills/retro/SKILL.md").read_text())

    def test_the_release_notes_migrate_what_changed(self) -> None:
        notes = " ".join(self.release().split())
        migration = notes.split("### Migration", 1)[1]
        for needed in ("`kind`", "`type`", "`.claude/report.html`", "`.gitignore`",
                       "`.claude/review/runs.jsonl merge=union`", "`.agents/overlays/<name>.md`"):
            self.assertIn(needed, notes, needed)
        # The reserved lens names: every one listed, and how to rename a lens that has one.
        reserved = migration.split("Reserved lens names", 1)[1]
        for name in sorted(set(lenses.RESERVED) | lenses.plugin_skills()):
            self.assertIn(f"`{name}`", reserved, name)
        for step in ("`.agents/profile.json`", "`overrides.add`", "`.claude/review/units.json`",
                     "`discipline lenses apply`", "reviewed afresh"):
            self.assertIn(step, reserved, step)

    def test_the_guides_point_to_the_retro_and_leave_overlays_to_the_project(self) -> None:
        working = " ".join((PLUGIN / "skills/working/SKILL.md").read_text().split())
        end_of_proposal = working.split("set the proposal's status to `built`", 1)[1][:400]
        self.assertIn("`/discipline:retro`", end_of_proposal)
        self.assertIn("`discipline doc retro`", end_of_proposal)
        upgrade = " ".join((PLUGIN / "skills/upgrade/SKILL.md").read_text().split())
        self.assertIn("never edit, move or delete anything in `.agents/overlays/`", upgrade)
        self.assertIn(".claude/report.html", init.GITIGNORE)

    def test_the_union_merged_review_state_names_the_runs_log_everywhere(self) -> None:
        self.assertIn(".claude/review/runs.jsonl merge=union", init.GITATTRIBUTES)
        self.assertIn(".discipline/review/runs.jsonl merge=union", init.GITATTRIBUTES_NEW)
        # The rules' template is AGENTS.template.md, on the 0.9 layout (docs/proposals/agents-md-and-discipline-home.md
        # §3.2, §3.3); on the old one init writes it with `.claude/review/` (init.render).
        template = (PLUGIN / "skills/bootstrap/templates/AGENTS.template.md").read_text()
        self.assertIn("The ledger, history, trees and runs log in `.discipline/review/` are committed", template)
        self.assertIn("The ledger, history, trees and runs log in `.claude/review/` are committed",
                      init.render(template, init.OLD))
        working = " ".join((PLUGIN / "skills/working/SKILL.md").read_text().split())
        self.assertIn("ledger, history, trees and runs log, `.agents/HISTORY.md`) are merged by keeping", working)
        # The 0.7.0 release's migration (0.7.1's comes first in the file now).
        self.assertIn("runs log", self.section(self.release(), "### Migration").split("CLAUDE.md", 1)[1][:300])

    def test_the_versioning_header_allows_the_breaking_notes_of_a_0x_minor_release(self) -> None:
        header = " ".join(self.CHANGELOG.split("\n## ", 1)[0].split())
        self.assertIn("before 1.0, a minor release may need migration steps", header)
        self.assertNotIn("a minor release adds without breaking, a major one", header)

    def test_the_kinds_note_does_not_claim_custom_lenses_need_it_to_be_counted(self) -> None:
        notes = " ".join(self.release().split())
        self.assertNotIn("to have their findings counted by kind", notes)
        self.assertIn("their findings get a kind too", notes)
        workflow = (PLUGIN / "workflows/review-loop.js").read_text()
        self.assertRegex(workflow, r"required:\s*\[[^\]]*['\"]kind['\"]")

    def test_the_custom_lens_template_suggests_kinds_like_the_built_in_checklists(self) -> None:
        text = (PLUGIN / "skills" / "bootstrap" / "reference" / "lens-checklist.md").read_text()
        lines = [l for l in text.splitlines() if l.startswith("**Kinds:**")]
        self.assertEqual(len(lines), 1)
        self.assertIn("wherever it fits:", lines[0])
        self.assertIn("ADAPT", lines[0].split("wherever it fits:", 1)[1])
        for k in re.findall(r"`([^`]+)`", lines[0].split("wherever it fits:", 1)[1]):
            self.assertRegex(k, r"^[a-z0-9]+(-[a-z0-9]+)*$", k)


class GateSpeedDocsTest(unittest.TestCase):
    """The docs of gate speed (docs/proposals/gate-speed.md, build step 6) claim only what is built: the
    README, the release notes, PRACTICE.md, the skills and this repository's own settings, each pinned to
    the code where it can be."""

    README = (REPO / "README.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()
    PRACTICE = (REPO / "PRACTICE.md").read_text()

    def section(self, text: str, heading: str) -> str:
        return FeedbackLoopDocsTest.section(self, text, heading)

    def release(self) -> str:
        return FeedbackLoopDocsTest.release(self)

    def test_0_7_0_carries_gate_speed_and_its_release_date(self) -> None:
        # §Q-a: 0.7.0 was never published, so gate speed ships in it; the maintainer dated it when tagging
        # (2026-12-14, "let's tag and push 0.7.0 now").
        self.assertEqual(re.findall(r"^## 0\.7\.0\b.*$", self.CHANGELOG, re.M), ["## 0.7.0 (2026-12-14)"])
        self.assertIn("docs/proposals/gate-speed.md", self.release())

    def test_the_release_migrates_every_new_setting_and_field(self) -> None:
        migration = " ".join(self.release().split("### Migration", 1)[1].split())
        for needed in ("`affectedGate`", "`build.batch`", "`smoke`", "`commits.push`", "`\"pushDefault\": true`",
                       "`alone`", "`alone: yes`", "`discipline tasks new --alone`", "`\"human\": true`",
                       "`Verified:`", "`.claude/review/gate.jsonl`", "Breaking for some repositories"):
            self.assertIn(needed, migration, needed)
        # What the notes promise of the code: init ignores the cache; the template offers the keys empty,
        # as the notes say upgrade can add them; the defaults are one task and the user pushing.
        self.assertIn(".claude/review/gate.jsonl", init.GITIGNORE)
        template, _ = template_config("project")
        self.assertEqual((template["affectedGate"], template["smoke"], template["commits"]["push"]), ("", "", "user"))
        self.assertEqual(build.DEFAULTS["build"]["batch"], {"tasks": 1})
        self.assertEqual(build.batch_limits({"tasks": 3}, False)["tasks"], 1)  # "without one a batch is one task"
        self.assertIn("--alone", subprocess.run([DISCIPLINE, "tasks", "new", "--help"], capture_output=True, text=True).stdout)

    def test_the_readme_says_git_is_required_and_how_subversion_works(self) -> None:
        install = " ".join(self.section(self.README, "## Install").split())
        self.assertIn("Requirements: git,", install)
        self.assertIn("Git is not optional", install)
        for step in ("git-svn", "--authors-file", "one local branch and keep its name", "`git svn rebase`",
                     "`git svn dcommit`", "to a person"):
            self.assertIn(step, install, step)

    def test_the_readme_links_practice_and_practice_names_only_what_exists(self) -> None:
        self.assertIn("[How discipline relates to published practice](PRACTICE.md)", self.README)
        spans = re.findall(r"`(discipline [^`]+)`", self.PRACTICE)
        self.assertGreater(len(spans), 5)
        for span in sorted(set(spans)):
            self.assertIsNone(command_span_error(span))
        practice = " ".join(self.PRACTICE.split())
        # Steps 10 to 13, with their sources (Osmani 2026, Hegazy 2026).
        for claim in ("If a change can modify the check that judges it, the check is broken", "`smoke`",
                      "`Verified:`", "`\"human\": true`", "`Approved-by:`", "Osmani, 2026", "Hegazy, 2026"):
            self.assertIn(claim, practice, claim)
        # The checks a `Verified:` line can name, as PRACTICE.md, the README and the working skill list them.
        from discipline import trace  # noqa: PLC0415
        # Built from VERIFIED_CHECKS itself, so a new check leaves the docs failing here until they name it.
        listed = "(" + ", ".join(f"`{n}`" for n in trace.VERIFIED_CHECKS) + ")"
        self.assertIn(listed, practice)
        readme = " ".join(self.README.split()).split("**Every commit says how it was verified**", 1)[1][:600]
        skill = " ".join((PLUGIN / "skills/working/SKILL.md").read_text().split())
        skill = skill.split("**Commits say how they were verified,**", 1)[1][:400]
        for name in trace.VERIFIED_CHECKS:
            self.assertIn(f"`{name}`", readme, name)
            self.assertIn(f"`{name}`", skill, name)
        self.assertEqual(build.verified_value(gate=True, reviewed=True, smoke=True, affected=True), "gate, review, smoke, affected")
        trailers = build.message([tasks.Task(path=Path("x.md"), id="p/01", title="T", proposal="docs/proposals/p.md")],
                                 verified="gate", approved_by=["Ann"])
        self.assertIn("\nApproved-by: Ann\n", trailers)

    def test_no_agent_can_approve_as_the_docs_say(self) -> None:
        import importlib.util  # noqa: PLC0415
        spec = importlib.util.spec_from_file_location("readonly_guard", PLUGIN / "hooks" / "readonly_guard.py")
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        approve = " ".join(["discipline", "build", "approve", "p/01"])
        for agent in ("discipline:builder", "discipline:review-reader", "general-purpose"):
            out = guard.decide({"agent_type": agent, "tool_name": "Bash", "tool_input": {"command": approve}})
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", agent)
        self.assertIsNone(guard.decide({"tool_name": "Bash", "tool_input": {"command": approve}}))  # a person's session
        for text in (self.README, (PLUGIN / "skills/working/SKILL.md").read_text()):
            self.assertIn("denies", " ".join(text.split()).split("`Approved-by:`", 1)[1][:400])
        # The guard stops subagents only, so the user-facing copy claims no more than that (E10).
        for path in (REPO / "README.md", REPO / "CHANGELOG.md", REPO / "PRACTICE.md"):
            text = " ".join(path.read_text().split())
            self.assertNotIn("Agents can't approve", text, path)
            self.assertNotIn("no agent can approve", text, path)
            self.assertIn("to every subagent", text, path)
            self.assertIn("main session", text.split("to every subagent", 1)[1][:200], path)

    def test_the_retro_table_has_a_row_for_every_signal_and_its_thresholds_are_the_code_s(self) -> None:
        from discipline import signals  # noqa: PLC0415
        loop = self.section(self.README, "## The feedback loop")
        rows = [l for l in loop.split("| Signal |", 1)[1].split("\n\n", 1)[0].splitlines() if l.startswith("| **")]
        retro_help = subprocess.run([DISCIPLINE, "retro", "--help"], capture_output=True, text=True).stdout
        self.assertEqual(len(rows), len(re.findall(r"^  (\w+) {2,}", retro_help, re.M)))
        gate = " ".join(next(r for r in rows if r.startswith("| **Gate time**")).split())
        self.assertIn(f"{signals.GATE_GROWTH} times", gate)
        self.assertIn(f"at least {signals.MINIMUM['gates']} runs", gate)
        quality = " ".join(next(r for r in rows if r.startswith("| **First-time quality**")).split())
        self.assertIn(f"{signals.GROW_AFTER} batches", quality)
        self.assertIn("`build.batch`", quality)
        # The section holds a task file whose sample body has `## ` headings, so it ends at the next section by name.
        loop_text = self.README.split("\n## Tasks and the build loop\n", 1)[1].split("\n## Assumptions, answered by ticking\n", 1)[0]
        guard = " ".join(loop_text.split())
        self.assertIn(f"after {signals.GROW_AFTER} batches at the current size", guard)
        self.assertIn("Batching is off by default", guard)

    def test_reviewers_are_told_why_code_changed_wherever_the_review_loop_is_described(self) -> None:
        self.assertIn("Why this changed", (PLUGIN / "workflows/review-loop.js").read_text())
        usage = subprocess.run([DISCIPLINE, "review", "context", "--help"], capture_output=True, text=True)
        self.assertEqual(usage.returncode, 0, usage.stderr)
        for path in (REPO / "README.md", REPO / "CLAUDE.md", PLUGIN / "skills/working/SKILL.md",
                     PLUGIN / "skills/bootstrap/reference/review-loop.md", PLUGIN / "skills/bootstrap/templates/AGENTS.template.md"):
            text = " ".join(path.read_text().split())
            self.assertIn("`discipline review context <unit>`", text, path)
            self.assertIn("from before", text, path)  # the checks come from before the change

    def test_batches_are_one_commit_in_the_guides(self) -> None:
        working = " ".join((PLUGIN / "skills/bootstrap/templates/agents-folder/WORKING.md").read_text().split())
        self.assertIn("**A batch is one commit.** When agents commit (`commits.by: agent`", working)
        self.assertIn("in place of one commit per task", working)
        self.assertIn('Under "The user commits" the loop commits nothing', working)
        self.assertIn("Every commit still passes the full gate", working)
        claude = " ".join((PLUGIN / "skills/bootstrap/templates/AGENTS.template.md").read_text().split())
        self.assertIn("every commit still passes the full gate", claude)
        skill = " ".join((PLUGIN / "skills/working/SKILL.md").read_text().split())
        self.assertIn("first-time-quality signal (`quality`)", skill)

    def test_this_repository_tries_batches_and_the_user_pushes(self) -> None:
        # §Q-a 3: `build.batch` 3 here first; agents commit, the maintainer pushes. That project.json agrees
        # with .agents/WORKING.md is `discipline check`'s job (build.policy_problems), not this test's, and
        # the handover files' wording is not pinned here. Without an `affectedGate` the batch is one task.
        # Read through the loader: this repository's configs moved to YAML (docs/proposals/configs-in-yaml.md §3.5).
        project = config.load("project", REPO)
        self.assertEqual(project["build"]["batch"], {"tasks": 3})
        self.assertEqual((project["commits"]["by"], project["commits"]["push"]), ("agent", "user"))
        affected = bool(str(project.get("affectedGate") or "").strip())
        self.assertEqual(build.batch_limits(project["build"]["batch"], affected)["tasks"], 3 if affected else 1)

    def test_the_spec_links_every_gate_speed_decision(self) -> None:
        spec = (REPO / "docs/SPEC.md").read_text()
        decisions = [d for d in sorted((REPO / "docs/decisions").glob("*.md"))
                     if re.search(r"^from: (gate-speed/|docs/proposals/gate-speed\.md)", d.read_text(), re.M)]
        proposal = (REPO / "docs/proposals/gate-speed.md").read_text()
        named = re.search(r"^decisions: \[(.*)\]$", proposal, re.M).group(1)
        decisions += [REPO / "docs/decisions" / n.strip() for n in named.split(",") if n.strip()]
        self.assertGreater(len(decisions), 5)
        for d in decisions:
            self.assertIn(d.name, spec, d.name)
        for section in ("### 6.2 Review context", "### 6.3 The checks come from before the change",
                        "### 6.4 Units that always need a person"):
            self.assertIn(section, spec)


class AcceptToBuildDocsTest(unittest.TestCase):
    """The docs of accept to build (docs/proposals/accept-to-build.md, build step 5) claim only what is
    built: the 0.8.0 release notes with their migration, the README's "Accepting a proposal", the upgrade
    guide, and one version across the files that carry it."""

    README = (REPO / "README.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()

    def section(self, text: str, heading: str) -> str:
        return FeedbackLoopDocsTest.section(self, text, heading)

    def release(self) -> str:
        headings = re.findall(r"^## 0\.8\.0\b.*$", self.CHANGELOG, re.MULTILINE)
        self.assertEqual(len(headings), 1, "the CHANGELOG has one 0.8.0 heading")
        return self.section(self.CHANGELOG, headings[0])

    def migration(self) -> str:
        notes = self.release()
        self.assertIn("\n### Migration\n", notes)
        return " ".join(notes.split("\n### Migration\n", 1)[1].split())

    def test_0_8_0_comes_directly_above_0_7_2_and_names_the_proposal(self) -> None:
        # Not "first": a later release adds its section above (CLAUDE.md "Releasing").
        releases = re.findall(r"^## (\d+\.\d+\.\d+)\b", self.CHANGELOG, re.M)
        self.assertIn("0.8.0", releases)
        self.assertEqual(releases[releases.index("0.8.0") + 1:][:1], ["0.7.2"])
        self.assertIn("docs/proposals/accept-to-build.md", self.release())

    def test_every_command_and_flag_the_release_and_the_upgrade_guide_name_exists(self) -> None:
        upgrade = (PLUGIN / "skills/upgrade/SKILL.md").read_text()
        spans = re.findall(r"`(discipline [^`]+)`", self.release() + upgrade)
        for needed in ("discipline proposals accept", "discipline proposals list", "discipline proposals return",
                       "discipline build plan", "discipline build prepare --slice", "discipline build integrate --slice",
                       "discipline check", "discipline lenses apply", "discipline doc tasks"):
            self.assertTrue(any(s.startswith(needed) for s in spans), needed)
        for span in sorted(set(spans)):
            self.assertIsNone(command_span_error(span))

    def test_the_migration_says_what_to_do_with_proposals_accepted_before(self) -> None:
        migration = self.migration()
        accepted = migration.split("Proposals accepted before this release.", 1)[1].split("**The proposal template.**", 1)[0]
        for needed in ("`status: built`", "Don't add `accepted-by`", "`accepted-by: [<person>]`", "`accepted: <date>`",
                       "on its own", "`discipline proposals list`"):
            self.assertIn(needed, accepted, needed)
        # The two template lines, exactly as the template `discipline init` copies has them.
        template = (PLUGIN / "skills/bootstrap/templates/docs/proposals/TEMPLATE.md").read_text().splitlines()
        lines = [l for l in template if l.startswith(("accepted-by:", "accepted:"))]
        self.assertEqual(len(lines), 2)
        notes = self.release()
        for line in lines:
            self.assertIn(f"\n  {line}\n", notes, line)

    def test_the_migration_renames_a_custom_lens_called_tasks_and_check_refuses_one(self) -> None:
        self.assertIn("tasks", lenses.plugin_skills())  # the new skill is what reserves the name
        with self.assertRaises(lenses.ProfileError) as refused:
            lenses.validate({"kinds": [], "languages": ["en"], "interfaces": [], "performance": "minor",
                             "customLenses": {"tasks": {"checklist": ".claude/agents/tasks-reviewer.md", "why": "x"}}})
        self.assertIn("'tasks'", str(refused.exception))
        reserved = self.migration().split("A custom lens named `tasks`", 1)[1]
        for step in ("`.agents/profile.json`", "`customLenses`", "`overrides.add`", "`.claude/review/units.json`",
                     "`.agents/overlays/tasks.md`", "`discipline lenses apply`", "`discipline check`", "reviewed afresh",
                     "0.7.0", "`/discipline:upgrade`"):
            self.assertIn(step, reserved, step)
        upgrade = " ".join((PLUGIN / "skills/upgrade/SKILL.md").read_text().split())
        self.assertIn("**Reserved lens names:**", upgrade)
        self.assertIn("0.8.0 `tasks`", upgrade)
        self.assertIn("ask the user to move it", upgrade)  # it still never moves an overlay itself
        self.assertIn("never edit, move or delete anything in `.agents/overlays/`", upgrade)
        self.assertIn("Never record an acceptance on your own judgement", upgrade)

    def test_the_readme_describes_accepting_and_running_the_loop_regularly(self) -> None:
        accepting = " ".join(self.section(self.README, "## Accepting a proposal").split())
        for claim in ("discipline proposals accept invoicing --by Ann", "`accepted-by`",
                      "`Accepted-by:`", "never commits", "`toSlice`", "`/discipline:tasks`", "`discipline proposals return`",
                      "`returned`", "`skipped`", "`/loop 1h /discipline:build-loop`", "`/schedule`"):
            self.assertIn(claim, accepting, claim)
        self.assertIn("[Accepting a proposal](#accepting-a-proposal)", self.README)
        self.assertIsNone(command_span_error("discipline proposals accept invoicing --by Ann"))

    def test_the_version_agrees_across_the_files_that_carry_it(self) -> None:
        # One source for which files carry the version: the release script's own list (.github/release.py),
        # not a copy of it; plus this repository's profile stamp, which the release script doesn't read.
        import runpy  # noqa: PLC0415 -- the release script is not a module on the path
        carried = runpy.run_path(str(REPO / ".github/release.py"))["versions"](REPO)
        self.assertEqual(set(carried.values()), {__version__}, carried)
        # Read through the loader: this repository's configs moved to YAML (docs/proposals/configs-in-yaml.md §3.5).
        profile = config.load("profile", REPO)
        self.assertEqual(profile["discipline"], __version__)

    def test_the_claude_md_template_says_the_loop_writes_the_tasks_and_the_migration_says_merge_it(self) -> None:
        template = (PLUGIN / "skills/bootstrap/templates/AGENTS.template.md").read_text()
        loop = " ".join(self.section(template, "## Build loop").split())
        for claim in ("writes the tasks of accepted proposals that have none", "`toSlice`", "`discipline build plan`",
                      "`/discipline:tasks`", "returns a thin one"):
            self.assertIn(claim, loop, claim)
        self.assertIsNone(command_span_error("discipline build plan"))
        merge = self.migration().split("**The `CLAUDE.md` template.**", 1)[1].split("- **", 1)[0]
        for needed in ("by hand", "`/discipline:upgrade`", "Standing permission"):
            self.assertIn(needed, merge, needed)

    def test_the_spec_links_the_decision_and_the_migration(self) -> None:
        spec = (REPO / "docs/SPEC.md").read_text()
        section = spec.split("### 6.5 Accepting a proposal", 1)[1].split("\n## ", 1)[0]
        self.assertIn("docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md", section)
        self.assertTrue((REPO / "docs/decisions/2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo.md").is_file())
        self.assertIn("- **Migration**", section)
        self.assertIn("CHANGELOG 0.8.0", section)


class CliTest(unittest.TestCase):
    """The dispatcher: every command it names exists, and its help text names every command and subcommand."""

    def help_block(self, name: str) -> str:
        from discipline import cli  # noqa: PLC0415
        # Every block of the command, not only its first: `discipline run` has one line per group of
        # subcommands (task dag-runner/12), so the first alone would miss `run stop|resume|deliver`.
        lines = cli.__doc__.splitlines()
        starts = [i for i, l in enumerate(lines) if re.match(rf"discipline {re.escape(name)}(?:\s|$)", l.strip())]
        self.assertTrue(starts, f"`discipline --help` has no line for `discipline {name}`")
        blocks = []
        for start in starts:
            end = next((i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("discipline ")), len(lines))
            blocks.append("\n".join(lines[start:end]))
        return "\n".join(blocks)

    def test_every_command_resolves_and_is_in_the_help(self):
        import importlib  # noqa: PLC0415
        from discipline import cli  # noqa: PLC0415
        for name, (module, func) in cli.COMMANDS.items():
            self.assertTrue(callable(getattr(importlib.import_module(f"discipline.{module}"), func)), name)
            self.assertIn(f"discipline {name}", cli.__doc__, name)

    def test_the_lenses_help_names_only_commands_that_exist(self):
        # Regression (review review-loop#1, E10): it pointed to `discipline config migrate` before that
        # command was built (task configs-in-yaml/04).
        from discipline import cli  # noqa: PLC0415
        out = subprocess.run([DISCIPLINE, "lenses", "--help"], capture_output=True, text=True).stdout
        named = set(re.findall(r"`discipline ([a-z][\w-]*)", out))
        self.assertTrue(named)
        self.assertEqual(sorted(named - set(cli.COMMANDS)), [])

    def test_every_help_names_only_commands_that_exist(self):
        # Regression (review cli#2, run 1798687951658, E10): the usage and `pipelines --help` named
        # `discipline run`, which isn't built yet.
        from discipline import cli  # noqa: PLC0415
        texts = {"cli.__doc__": cli.__doc__ or ""}
        for name in cli.COMMANDS:
            texts[name] = subprocess.run([DISCIPLINE, name, "--help"], capture_output=True, text=True).stdout
        for where, out in texts.items():
            named = set(re.findall(r"`discipline ([a-z][\w-]*)", out))
            self.assertEqual(sorted(named - set(cli.COMMANDS)), [], where)

    def test_the_help_names_every_subcommand(self):
        from discipline import cli  # noqa: PLC0415
        for name in cli.COMMANDS:
            out = subprocess.run([DISCIPLINE, name, "--help"], capture_output=True, text=True).stdout
            subs = cli_subcommands(out)
            if subs is None:
                continue
            block = self.help_block(name)
            for sub in sorted(subs):
                self.assertRegex(block, rf"\b{re.escape(sub)}\b", f"`discipline --help` doesn't name `discipline {name} {sub}`")

    def test_dispatch_and_version(self):
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        out = subprocess.run([DISCIPLINE, "--version"], capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, f"discipline {manifest['version']}")
        r = subprocess.run([DISCIPLINE, "tasks", "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)
        self.assertIn("discipline tasks", r.stdout)
        r = subprocess.run([DISCIPLINE, "no-such-command"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


class ManifestTest(unittest.TestCase):
    def test_plugin_and_marketplace_agree(self) -> None:
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(manifest["name"], "discipline")
        self.assertEqual(manifest["version"], __version__)
        market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
        self.assertEqual(market["name"], init.MARKETPLACE)
        entry = next(p for p in market["plugins"] if p["name"] == manifest["name"])
        self.assertEqual((REPO / entry["source"]).resolve(), PLUGIN)

    def test_changelog_has_this_version(self) -> None:
        changelog = REPO / "CHANGELOG.md"
        self.assertTrue(changelog.exists())
        self.assertIn(f"## {__version__}", changelog.read_text())

    def test_skills_have_frontmatter_and_stay_small(self) -> None:
        for skill in sorted((PLUGIN / "skills").iterdir()):
            text = (skill / "SKILL.md").read_text()
            front = re.match(r"\A---\n(.*?)\n---\n", text, re.S)
            self.assertIsNotNone(front, skill.name)
            self.assertIn(f"name: {skill.name}\n", front.group(1) + "\n", skill.name)
            self.assertRegex(front.group(1), r"description: \S", skill.name)
            self.assertLess(len(text.splitlines()), 500, skill.name)

    def test_agents_have_frontmatter_with_read_only_tools(self) -> None:
        for agent in sorted((PLUGIN / "agents").glob("*.md")):
            front = re.match(r"\A---\n(.*?)\n---\n", agent.read_text(), re.S).group(1)
            self.assertIn(f"name: {agent.stem}\n", front + "\n")
            tools = {t.strip() for t in re.search(r"^tools: (.*)$", front, re.M).group(1).split(",")}
            if agent.stem == "builder":
                # The one agent that writes (docs/proposals/build-workflow.md): the guard confines it to its
                # task, so it must be one the hook knows.
                self.assertTrue({"Edit", "Write"} <= tools, agent.name)
                self.assertIn("discipline:builder", (PLUGIN / "hooks" / "readonly_guard.py").read_text())
                continue
            self.assertEqual(tools, {"Read", "Grep", "Glob", "Bash"}, agent.name)

    def test_doc_and_checklist_commands_print_every_guide(self) -> None:
        for name in ("engineering", "working", "stack", "bootstrap", "upgrade", "answers", "retro", "tasks"):
            r = subprocess.run([DISCIPLINE, "doc", name], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (name, r.stderr))
            self.assertNotIn("\n---\n", r.stdout[:20], name)  # frontmatter stripped
        for lens in lenses.CATALOGUE:
            r = subprocess.run([DISCIPLINE, "review", "checklist", lens], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (lens, r.stderr))
            self.assertIn("READ-ONLY", r.stdout, lens)


class ReleaseScriptTest(unittest.TestCase):
    """.github/release.py: the release workflow drafts a release only for a tag every versioned file and
    a dated CHANGELOG heading carry, with that CHANGELOG section as its notes."""

    def setUp(self) -> None:
        import runpy  # noqa: PLC0415
        self.release = runpy.run_path(str(REPO / ".github/release.py"))
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.write("0.2.0", "## 0.2.0 (2026-12-16)\n\nFixes.\n\n### Migration\n\nNothing.\n\n"
                   "## 0.1.0 (2026-01-01)\n\nFirst.\n")

    def write(self, version: str, sections: str, pin: str | None = None) -> None:
        plugin = self.root / "plugins/discipline"
        (plugin / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (plugin / "src/discipline").mkdir(parents=True, exist_ok=True)
        (plugin / ".claude-plugin/plugin.json").write_text(json.dumps({"name": "discipline", "version": version}))
        (plugin / "src/discipline/__init__.py").write_text(f'__version__ = "{version}"\n')
        line = ('uvx --from "git+https://github.com/chaordic-io/discipline@v'
                f'{pin or version}#subdirectory=plugins/discipline" discipline check\n')
        (self.root / "README.md").write_text(line)
        (plugin / "README.md").write_text(line)
        (self.root / "CHANGELOG.md").write_text(f"# Changelog\n\nIntro.\n\n{sections}")

    def notes(self, tag: str) -> str:
        return self.release["notes"](tag, self.root)

    def refused(self, tag: str) -> str:
        with self.assertRaises(self.release["NotReleasable"]) as e:
            self.notes(tag)
        return str(e.exception)

    def test_a_releasable_tag_gets_its_changelog_section_without_the_heading(self) -> None:
        self.assertEqual(self.notes("v0.2.0"), "Fixes.\n\n### Migration\n\nNothing.\n")

    def test_the_last_section_runs_to_the_end_of_the_changelog(self) -> None:
        self.write("0.1.0", "## 0.1.0 (2026-01-01)\n\nFirst.\n")
        self.assertEqual(self.notes("v0.1.0"), "First.\n")

    def test_a_tag_that_is_not_a_version_is_refused(self) -> None:
        for tag in ("0.2.0", "v0.2", "v0.2.0-rc1", "vnext"):
            self.assertIn("v<major>.<minor>.<patch>", self.refused(tag), tag)

    def test_a_tag_the_versioned_files_dont_carry_is_refused_naming_them(self) -> None:
        message = self.refused("v0.3.0")
        for f in ("plugin.json", "__init__.py", "README.md"):
            self.assertIn(f, message)

    def test_a_stale_readme_pin_is_refused(self) -> None:
        self.write("0.2.0", "## 0.2.0 (2026-12-16)\n\nFixes.\n", pin="0.1.0")
        self.assertIn("README.md has 0.1.0", self.refused("v0.2.0"))

    def test_an_unreleased_or_undated_heading_is_refused(self) -> None:
        for heading in ("## 0.2.0 (unreleased)", "## 0.2.0"):
            self.write("0.2.0", f"{heading}\n\nFixes.\n")
            self.assertIn("not dated", self.refused("v0.2.0"), heading)

    def test_a_missing_duplicate_or_empty_section_is_refused(self) -> None:
        self.write("0.2.0", "## 0.1.0 (2026-01-01)\n\nFirst.\n")
        self.assertIn("found 0", self.refused("v0.2.0"))
        self.write("0.2.0", "## 0.2.0 (2026-12-16)\n\nA.\n\n## 0.2.0 (2026-12-17)\n\nB.\n")
        self.assertIn("found 2", self.refused("v0.2.0"))
        self.write("0.2.0", "## 0.2.0 (2026-12-16)\n\n## 0.1.0 (2026-01-01)\n\nFirst.\n")
        self.assertIn("empty", self.refused("v0.2.0"))

    def test_the_command_prints_the_notes_or_refuses_with_exit_1(self) -> None:
        script = str(REPO / ".github/release.py")
        old = subprocess.run([sys.executable, script, "v0.7.0"], capture_output=True, text=True, cwd=REPO)
        refused = subprocess.run([sys.executable, script, "vnext"], capture_output=True, text=True, cwd=REPO)
        usage = subprocess.run([sys.executable, script], capture_output=True, text=True, cwd=REPO)
        # This checkout carries one version, so the earlier one is refused for the versioned files.
        self.assertEqual((old.returncode, old.stdout), (1, ""))
        self.assertIn("carry another version", old.stderr)
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(usage.returncode, 2)
        # A releasable tag: the script, copied into the releasable tree (its root is the folder above
        # its own), exits 0 with the notes alone on stdout, which release.yml makes the draft from.
        (self.root / ".github").mkdir()
        shutil.copy(script, self.root / ".github/release.py")
        ok = subprocess.run([sys.executable, str(self.root / ".github/release.py"), "v0.2.0"],
                            capture_output=True, text=True, cwd=self.root)
        self.assertEqual((ok.returncode, ok.stdout, ok.stderr), (0, "Fixes.\n\n### Migration\n\nNothing.\n", ""))

    def test_the_release_workflow_runs_the_script_then_drafts(self) -> None:
        workflow = (REPO / ".github/workflows/release.yml").read_text()
        self.assertIn('tags: ["v*"]', workflow)
        steps = [workflow.index(s) for s in ('python3 .github/release.py "$GITHUB_REF_NAME"',
                                             'gh release create "$GITHUB_REF_NAME"')]
        self.assertEqual(steps, sorted(steps), "releasable, then the draft")
        # The gate is check.yml's, which runs on every push, tags included (decision 2026-12-16).
        self.assertNotIn("make check", workflow)
        self.assertRegex((REPO / ".github/workflows/check.yml").read_text(), r"on:\n  push:\n")
        self.assertIn("--draft", workflow)
        self.assertNotIn("--latest", workflow)


class AffectedGateScriptTest(unittest.TestCase):
    """.github/affected.py, this repository's affectedGate: which test modules a change runs, over a small
    tree in a temporary folder (the full gate still runs on every commit)."""

    def setUp(self) -> None:
        import runpy  # noqa: PLC0415
        self.affected = runpy.run_path(str(REPO / ".github/affected.py"))
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        src, tests = self.root / "plugins/discipline/src/discipline", self.root / "plugins/discipline/tests"
        src.mkdir(parents=True)
        tests.mkdir(parents=True)
        (src / "base.py").write_text("X = 1\n")
        (src / "middle.py").write_text("from . import base\n")
        (src / "top.py").write_text("from .middle import thing\n")
        (src / "alone.py").write_text("Y = 2\n")
        (src / "cli.py").write_text("from discipline import top, alone\n")
        (tests / "test_top.py").write_text("from discipline import top  # noqa: E402\n")
        (tests / "test_alone.py").write_text("X = 1\n")
        (tests / "test_plugin.py").write_text("README = 'README.md'; SKILL = 'skills/working'\n")
        (tests / "test_hooks.py").write_text("GUARD = 'readonly_guard.py'\n")

    def select(self, *files: str) -> list[str] | None:
        return self.affected["select"](list(files), self.root)

    def test_a_module_runs_the_tests_of_everything_that_imports_it(self) -> None:
        self.assertEqual(self.select("plugins/discipline/src/discipline/base.py"), ["tests.test_top"])
        self.assertEqual(self.select("plugins/discipline/src/discipline/alone.py"), ["tests.test_alone"])

    def test_a_test_module_runs_itself(self) -> None:
        self.assertEqual(self.select("plugins/discipline/tests/test_hooks.py"), ["tests.test_hooks"])

    def test_other_files_run_the_tests_naming_them_else_the_claims(self) -> None:
        self.assertEqual(self.select("plugins/discipline/hooks/readonly_guard.py"), ["tests.test_hooks"])
        self.assertEqual(self.select("README.md"), ["tests.test_plugin"])
        self.assertEqual(self.select("plugins/discipline/skills/working/SKILL.md"), ["tests.test_plugin"])
        self.assertEqual(self.select("PRACTICE.md"), ["tests.test_plugin"])
        self.assertEqual(self.select("README.md", "plugins/discipline/hooks/readonly_guard.py"),
                         ["tests.test_hooks", "tests.test_plugin"])

    def test_the_gates_definition_and_the_entry_points_run_the_full_gate(self) -> None:
        for f in ("Makefile", ".github/affected.py", ".github/run_tests.py", ".github/workflows/check.yml",
                  "plugins/discipline/pyproject.toml", "plugins/discipline/bin/discipline",
                  "plugins/discipline/src/discipline/cli.py", "plugins/discipline/src/discipline/__init__.py"):
            self.assertIsNone(self.select("README.md", f), f)

    def test_the_chosen_tests_run_through_run_tests_py_in_one_run(self) -> None:
        """docs/proposals/parallel-tests.md §3.2: the chosen plugin modules (as paths, in the order given) and
        bench/'s tests when bench/ is affected go to one `.github/run_tests.py` run, not one unittest process."""
        command = self.affected["command"]
        run = [sys.executable, ".github/run_tests.py"]
        self.assertEqual(command(["tests.test_hooks", "tests.test_plugin"], False),
                         [*run, "plugins/discipline/tests/test_hooks.py", "plugins/discipline/tests/test_plugin.py"])
        self.assertEqual(command(["tests.test_top"], True), [*run, "plugins/discipline/tests/test_top.py", "bench/tests"])
        self.assertEqual(command([], True), [*run, "bench/tests"])
        for path in command(self.select("plugins/discipline/src/discipline/base.py"), True)[2:]:
            self.assertTrue((REPO / path).exists() or (self.root / path).exists(), path)

    def test_imports_reads_every_form(self) -> None:
        text = ("from discipline import a, b  # noqa\nfrom . import c\nfrom .d import x\n"
                "from discipline.e import y\n    from discipline import f  # noqa: PLC0415\nimport json\n")
        self.assertEqual(self.affected["imports"](text), {"a", "b", "c", "d", "e", "f"})

    def test_imports_reads_parenthesised_lists_and_aliases(self) -> None:
        """Review finding packaging#1: a names list in parentheses over several lines (src/discipline/check.py)
        and a name under an alias (`gate as gates`) were missed, and their edges lost from the graph."""
        imports = self.affected["imports"]
        text = ("from . import (__version__, ai_evals,  # the first\n    build as builds,\n    gate,\n)\n"
                "from . import gate as gates, overlays\n    from discipline import lenses as lens_rules  # noqa: PLC0415\n"
                "from . import (x)  # noqa\n")
        self.assertEqual(imports(text), {"__version__", "ai_evals", "build", "gate", "overlays", "lenses", "x"})
        # Review finding delta1#1: a `)` inside a comment ended the parenthesised list, dropping `c`.
        self.assertEqual(imports("from . import (a,  # see (b)\n    c,\n)\n"), {"a", "c"})
        src = PLUGIN / "src/discipline"
        self.assertLessEqual({"ai_evals", "assumptions", "build"}, imports((src / "check.py").read_text()))
        self.assertLessEqual({"gate", "overlays"}, imports((src / "build.py").read_text()))
        self.assertIn("lenses", imports((src / "review.py").read_text()))

    def test_this_repository_uses_it_as_its_affected_gate(self) -> None:
        # Read through the loader: this repository's configs moved to YAML (docs/proposals/configs-in-yaml.md §3.5).
        settings = config.load("project", REPO)
        self.assertEqual(settings["affectedGate"], "python3 .github/affected.py {files}")


class RecordsQuoteLessTest(unittest.TestCase):
    """Records say what was decided, who decided and when; a plain acceptance is recorded as accepted,
    never quoted (decision 2026-12-16, records quote the user only where the words add something)."""

    def test_the_guides_and_templates_record_acceptance_without_quoting_it(self) -> None:
        from discipline import decisions, work  # noqa: PLC0415
        skills = PLUGIN / "skills"
        templates = skills / "bootstrap/templates"
        working = " ".join((skills / "working/SKILL.md").read_text().split())
        self.assertIn('"take your recommendations" is recorded as accepted', working)
        self.assertIn("never quoted", working)
        answers = " ".join((skills / "answers/SKILL.md").read_text().split())
        self.assertIn("quote the answer only where its words add to the tick", answers)
        for text in (decisions.BODY, (templates / "docs/decisions/README.md").read_text(),
                     (REPO / "docs/decisions/README.md").read_text()):
            self.assertIn("is recorded as accepted, not quoted", " ".join(text.split()))
        # No guide or template asks for the user's words by default any more.
        everything = [decisions.BODY, work.TEMPLATE]
        everything += [p.read_text() for p in skills.rglob("*.md")]
        for text in everything:
            flat = " ".join(text.split())
            for phrase in ("quoting the answer", "the user's words that ordered it", "with their words and the date",
                           "with the proposal and the user's words", "words quoted where they gave them",
                           "records it, quoting them"):
                self.assertNotIn(phrase, flat)


class BuilderSliceExceptionTest(unittest.TestCase):
    """The builder's agent instructions and the build loop's slicing prompt agree on the two record
    commands a slicing step runs (docs/proposals/accept-to-build.md §3.3); before, the agent
    instructions forbade every state-changing `discipline tasks` command, the slicing prompt allowed one.
    The commands are read from the guard's allow-list (hooks/readonly_guard.py SLICE_COMMANDS), since
    builder.md says "the guard allows only those": a command added to or dropped from the guard fails
    here until both prompts name it (E10)."""

    def test_the_builder_allows_the_slicing_commands_only_in_a_slicing_step(self) -> None:
        import importlib.util  # noqa: PLC0415  # the hook is a script, not a package module
        spec = importlib.util.spec_from_file_location("readonly_guard", PLUGIN / "hooks" / "readonly_guard.py")
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        builder = " ".join((PLUGIN / "agents/builder.md").read_text().split())
        # The slicing prompt is built by `discipline prompt slicer` (task harness-independence/01), no longer in build-loop.js.
        loop = prompt.slice_prompt({"proposal": "invoicing", "file": "docs/proposals/invoicing.md"})
        commands = sorted(f"`discipline {group} {verb}`" for group, verb in guard.SLICE_COMMANDS)
        self.assertTrue(commands)
        for command in commands:
            self.assertIn(command, builder)
            self.assertIn(command, loop)
        self.assertIn("slicing step", builder)


class FixesTrailerDocsTest(unittest.TestCase):
    """docs/proposals/harness-independence.md §3.12: the working skill and the WORKING.md template name the
    `Fixes:` trailer; what they claim is pinned to the code (E10): the commands and flags exist, `build
    commit`'s message writes it for a task naming what it fixes and not for another, and `trace` reads it."""

    def test_the_claims_match_the_code(self) -> None:
        from discipline import trace  # noqa: PLC0415
        skill = " ".join((PLUGIN / "skills/working/SKILL.md").read_text().split())
        part = skill.split("**A fix says what it fixes,**", 1)[1][:700]
        for claim in ("`Fixes: <commit | task id>`", "`escaped`", "`fixes:`", "`discipline tasks new --fixes`",
                      "`discipline build commit`", "`discipline trace`"):
            self.assertIn(claim, part, claim)
        for span in re.findall(r"`(discipline [^`]+)`", part):
            self.assertIsNone(command_span_error(span), span)
        template = " ".join((PLUGIN / "skills/bootstrap/templates/agents-folder/WORKING.md").read_text().split())
        self.assertIn("`Fixes: <commit | task id>`", template)
        fix = tasks.Task(path=Path("x.md"), id="p/02", title="T", proposal="docs/proposals/p.md", fixes=["ABC1234", "P/1"])
        plain = tasks.Task(path=Path("y.md"), id="p/03", title="U", proposal="docs/proposals/p.md")
        message = build.message([fix, plain], verified="gate")
        self.assertEqual([line for line in message.splitlines() if line.startswith("Fixes:")], ["Fixes: abc1234, p/01"])
        self.assertNotIn("Fixes:", build.message([plain], verified="gate"))
        self.assertEqual(trace.parse_fixes("abc1234, p/01"), ["abc1234", "p/01"])


class HarnessIndependenceDocsTest(unittest.TestCase):
    """The docs of harness independence phase 1 (docs/proposals/harness-independence.md, build step 5;
    docs/SPEC.md §6.8) claim only what is built (E10): the CHANGELOG's Unreleased section with its
    migration, the README's harness, trailer, lens-registry and per-step claims, and the retro guide's
    per-step keys, each pinned to the code where it can be."""

    README = (REPO / "README.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()
    SPEC = (REPO / "docs/SPEC.md").read_text()

    PROPOSAL = "docs/proposals/harness-independence.md"
    PHASE = re.compile(r"Harness independence, phase 1\b")  # only these notes say it; later phases cite the proposal too
    PREVIOUS = "0.8.1"  # the last release before phase 1

    def notes_in(self, changelog: str) -> tuple[str, str]:
        """The phase's notes and their heading, found by what only they say, not by being the newest section,
        so releasing them (renaming `## Unreleased` to the dated `## <version> (YYYY-MM-DD)` heading that
        `.github/release.py` asks for) and adding newer sections above them keep the gate green, as
        FeedbackLoopDocsTest.release does for 0.7.0."""
        found = []
        for heading in re.findall(r"^## (?:Unreleased\b|\d+\.\d+\.\d+\b).*$", changelog, re.M):
            section = FeedbackLoopDocsTest.section(self, changelog, heading)
            if self.PHASE.search(section):
                found.append((heading, section))
        self.assertEqual(len(found), 1, f"one CHANGELOG section says {self.PHASE.pattern}")
        heading, section = found[0]
        self.assertIn(self.PROPOSAL, section)
        if heading.startswith("## Unreleased"):
            self.assertEqual(heading, "## Unreleased", "while unreleased, the heading has no version or date")
        return heading, section

    def unreleased(self) -> str:
        return self.notes_in(self.CHANGELOG)[1]

    def check_notes_placed(self, changelog: str) -> None:
        # Releasing is the maintainer's: the notes sit above the last release before them, unreleased or
        # under the dated heading of the version they ship in; newer sections may come above them.
        heading = self.notes_in(changelog)[0]
        self.assertLess(changelog.index(f"\n{heading}\n"), changelog.index(f"\n## {self.PREVIOUS} ("), heading)
        if heading != "## Unreleased":
            self.assertRegex(heading, r"^## \d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)$")

    def test_releasing_the_notes_keeps_them_found(self) -> None:
        # Regression: the section was found only under a literal `## Unreleased`, so the release commit,
        # which dates it, turned the gate red. A released copy, under the next version's dated heading, still passes.
        released = re.sub(r"^## Unreleased$", "## 9.9.0 (2027-01-05)", self.CHANGELOG, count=1, flags=re.M)
        heading, section = self.notes_in(released)
        self.assertEqual(heading, "## 9.9.0 (2027-01-05)")
        self.assertEqual(section.split("\n", 2)[2], self.unreleased().split("\n", 2)[2])
        self.check_notes_placed(released)
        # Regression: the notes had to be the newest section, so the next section added above them, or a
        # later phase citing the same proposal, turned the gate red. Both above the released notes still pass.
        later = released.replace(f"\n{heading}\n", (
            f"\n## Unreleased\n\nHarness independence, phase 2 ({self.PROPOSAL}).\n"
            f"\n## 9.9.1 (2027-02-01)\n\nA patch release; see {self.PROPOSAL}.\n\n{heading}\n"), 1)
        self.assertEqual(self.notes_in(later), (heading, section))
        self.check_notes_placed(later)
        with self.assertRaisesRegex(AssertionError, "while unreleased, the heading has no version or date"):
            self.notes_in(self.CHANGELOG.replace("\n## Unreleased\n", "\n## Unreleased (0.9.0)\n", 1))

    def test_the_unreleased_notes_sit_above_the_last_release_and_migrate_each_change(self) -> None:
        self.check_notes_placed(self.CHANGELOG)
        notes = " ".join(self.unreleased().split())
        self.assertIn("docs/proposals/harness-independence.md", notes)
        for role in prompt.ROLES:
            self.assertIn(f"`{role}`", notes.split("### Migration", 1)[0], role)
        migration = notes.split("### Migration", 1)[1]
        for needed in ("**The runs log.**", "`steps`", "**The lens registry.**", "`when`", "`overrides.rules`",
                       "**The `Fixes:` trailer.**", "New commits only", "**The prompts.**", "`discipline prompt`",
                       "`.claude/build/prompts/`", "`/discipline:upgrade`"):
            self.assertIn(needed, migration, needed)
        # Both directions of the runs log: older readers count step lines as loop runs, so readers upgrade together.
        runs_log = migration.split("**The runs log.**", 1)[1].split("**The lens registry.**", 1)[0]
        for needed in ("0.8.1 and earlier count each step line", "upgrades together"):
            self.assertIn(needed, runs_log, needed)
        # Only the roles' prompts come from the CLI; the bookkeeping steps keep theirs (docs/SPEC.md §6.6).
        self.assertNotIn("Every agent prompt", notes)
        self.assertIn("the bookkeeping steps run their commands as before (docs/SPEC.md §6.6)", notes)
        self.assertIn(".claude/build/", init.GITIGNORE)  # the input files' folder is ignored, as it says
        spans = re.findall(r"`(discipline [^`]+)`", self.unreleased())
        self.assertGreater(len(spans), 10)
        for span in sorted(set(spans)):
            self.assertIsNone(command_span_error(span), span)

    def test_the_readme_says_which_harness_runs_the_loops_and_claims_only_what_is_built(self) -> None:
        text = " ".join(self.README.split())
        self.assertNotIn("hosting or scheduling agents outside Claude Code", text)  # §0's non-goal changed
        harness = text.split("**Which agents run it.**", 1)[1][:900]
        for claim in ("Claude Code is the only harness they run on", "`discipline prompt`", "not built yet",
                      "docs/proposals/harness-independence.md"):
            self.assertIn(claim, harness, claim)
        self.assertIn("calls no model API and runs no agent's tool loop", " ".join(self.SPEC.split()))
        # Only the roles' prompts and hashes are claimed: a bookkeeping step logs no prompt hash (§6.1, §6.6).
        self.assertNotIn("every agent's prompt comes from", harness)
        self.assertIn("a role's with the hash of the prompt it got", harness)
        # The workflows really do get every role's prompt from the CLI.
        for wf in ("build-loop.js", "review-loop.js"):
            self.assertIn("discipline prompt ", (PLUGIN / "workflows" / wf).read_text(), wf)
        trailer = text.split("**A fix says what it fixes**", 1)[1][:600]
        for claim in ("`Fixes: <commit | task id>`", "`discipline tasks new --fixes <ref>`", "`discipline trace`"):
            self.assertIn(claim, trailer, claim)
        for span in re.findall(r"`(discipline [^`]+)`", trailer):
            self.assertIsNone(command_span_error(span), span)
        fix = tasks.Task(path=Path("x.md"), id="p/02", title="T", proposal="docs/proposals/p.md", fixes=["p/01"])
        self.assertIn("Fixes: p/01", build.message([fix], verified="gate").splitlines())

    def test_the_proposal_s_built_section_claims_only_the_roles_prompts(self) -> None:
        # The proposal's record of the phase agrees with the CHANGELOG and the README: only the roles' prompts
        # come from the CLI, the bookkeeping steps keep their commands (docs/SPEC.md §6.6).
        built = " ".join((REPO / self.PROPOSAL).read_text().split("## Built", 1)[1].split())
        step1 = built.split("**Step 1,", 1)[1].split("**Step 2,", 1)[0]
        self.assertNotIn("every agent prompt", step1)
        self.assertIn("every role's prompt", step1)
        self.assertIn("the bookkeeping steps run their commands as before (SPEC §6.6)", step1)

    def test_the_readme_lens_table_and_rules_are_the_registry_s(self) -> None:
        lens_table = self.README.split("| Lens | Looks for |", 1)[1].split("\n\n", 1)[0]
        rows = re.findall(r"^\| ([a-z-]+) \|", lens_table, re.M)
        self.assertEqual(sorted(rows), sorted(lenses.CATALOGUE))  # the always-on lenses first, then the rest
        self.assertEqual(len(rows), len(set(rows)))
        part = self.README.split("**The rules are data.**", 1)[1].split("**Turning a lens off.**", 1)[0]
        # lenses.json became lenses.yaml (docs/proposals/configs-in-yaml.md §3.1, task configs-in-yaml/05).
        self.assertIn(f"`{lenses.REGISTRY_FILE.name}`", part)
        self.assertEqual(lenses.REGISTRY_FILE.name, "lenses.yaml")
        self.assertTrue(lenses.REGISTRY_FILE.exists())
        self.assertNotIn("lenses.json", self.README)
        # The rule `always` is written as YAML (unquoted) since docs/proposals/configs-in-yaml.md §3.6 (task 06).
        named = re.findall(r"`\"?(\w+)\"?`", part.split("(`always`", 1)[1].split(")", 1)[0])
        self.assertEqual(["always", *named], list(lenses.OPERATORS))
        # The example is YAML since docs/proposals/configs-in-yaml.md §3.6 (task 06), parsed as the profile is.
        example = yamlconf.loads(re.search(r"```yaml\n(.*?)\n```", part, re.S).group(1))
        profile = {"kinds": ["web-app"], "interfaces": [], "languages": ["en"], "performance": "minor", **example}
        decided = {lens: (on, why) for lens, on, why in lenses.decide(profile)}
        self.assertEqual(decided["performance"], (True, "project rule: every page load counts"))
        off = {lens: on for lens, on, _ in lenses.decide({**profile, "kinds": ["cli"]})}
        self.assertFalse(off["performance"])
        self.assertNotIn("a rule in `decide`", self.README)  # the rules moved into the registry

    def test_the_retro_guide_reads_the_per_step_keys_the_retro_gives(self) -> None:
        from discipline import signals  # noqa: PLC0415
        guide = (PLUGIN / "skills/retro/SKILL.md").read_text()
        cost = re.search(r"^\s*\| `cost` \|.*$", guide, re.M).group(0)
        sig = signals.steps_signal([{"kind": "step", "run": "r", "role": "builder", "result": "ok", "started": 1,
                                     "seconds": None, "tokens": None, "cost": None}])
        keys = set(sig) | set(sig["roles"][0])
        for key in ("failed", "medianSeconds", "p90Seconds", "untimed", "noTokens", "noCost", "status"):
            self.assertIn(f"`{key}`", cost, key)
            self.assertIn(key, keys, key)

    def test_the_spec_ties_phase_1_together_and_links_its_decision(self) -> None:
        part = self.SPEC.split("### 6.8 ", 1)[1].split("\n## ", 1)[0]
        flat = " ".join(part.split())
        decision = "docs/decisions/2026-12-28-discipline-orchestrates-any-agent-cli-and-builds-no-harness.md"
        self.assertIn(decision, flat)
        self.assertTrue((REPO / decision).exists())
        # `lenses.yaml` was `lenses.json` until docs/proposals/configs-in-yaml.md §3.1 renamed it (task 05).
        for ref in ("§6.6", "§6.1", "§6.7", "`discipline prompt <role>`", "`Fixes:`", "`lenses.yaml`", "`kind: step`"):
            self.assertIn(ref, flat, ref)
        for n in ("6.1", "6.6", "6.7"):
            self.assertIn(f"\n### {n} ", self.SPEC, n)


class ConfigsInYamlDocsTest(unittest.TestCase):
    """docs/proposals/configs-in-yaml.md §3.6 and §5 Claims (task configs-in-yaml/06; E10, "claims match the
    code"): every text a person or an agent reads names the configs by their YAML name, the release says how to
    migrate, and the command it names exists."""

    README = (REPO / "README.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()
    SPEC = (REPO / "docs/SPEC.md").read_text()
    DECISION = "docs/decisions/2026-12-30-configs-people-edit-are-yaml-read-by-our-own-strict-subset-p.md"

    def test_every_config_path_the_texts_name_is_a_config_s_yaml_name_or_machine_state(self) -> None:
        problems = [p for path in CONFIG_TEXTS() for p in config_claims(path.read_text(), path.relative_to(REPO).as_posix())]
        self.assertEqual(problems, [])

    def test_the_claims_check_catches_a_config_named_by_its_old_json_name(self) -> None:
        # Run on strings, never by editing a skill: the check would catch a skill naming `units.json` as the config.
        for planted in ("New directory: add it to a unit in `units.json`; the gate fails on uncovered files.",
                        "Set `commits.by` in `.claude/review/project.json` to `agent`.",
                        "Edit `.agents/profile.json` and run `discipline lenses apply`.",
                        "Write the answers into .agents/profile.json."):
            self.assertTrue(config_claims(planted, "skills/x/SKILL.md"), planted)
        self.assertTrue(config_claims("Read `.agents/settings.yaml` first.", "x.md"))  # no such config
        self.assertTrue(config_claims("See `.claude/review/state.json`.", "x.md"))  # not a known machine-state file
        # A flow mapping, which discipline's YAML refuses, given as a YAML config's value (review finding method#1).
        self.assertTrue(config_claims('| `project.yaml` (`smoke`: the command, or `{"command": ..., "timeout": 3}`) |', "x.md"))
        self.assertEqual(config_claims("`project.yaml` (`smoke`: a mapping with `command:` and `timeout: <seconds>`)",
                                       "x.md"), [])
        for fine in ("Add it to a unit in `.claude/review/units.yaml`.", "the older `units.json` is read until 1.0",
                     "`.agents/profile.json` in a project set up before 0.9.0", "the run state `.claude/review/run.json`",
                     "`.claude/review/ledger.jsonl`", "`discipline config migrate` converts `.claude/review/project.json`",
                     "`.agents/profile.json` is the old format"):
            self.assertEqual(config_claims(fine, "x.md"), [], fine)

    def test_the_readme_has_a_config_files_note_and_no_json_config_example(self) -> None:
        note = " ".join(self.README.split("**Config files.**", 1)[1].split("\n\n", 1)[0].split())
        for claim in ("YAML", "`.agents/profile.yaml`", "`.claude/review/project.yaml`", "`.claude/review/units.yaml`",
                      "comments are welcome", "`discipline config migrate`", "`--dry-run`", "stays JSON", "until 1.0"):
            self.assertIn(claim, note, claim)
        self.assertIn("**Config files.**", (PLUGIN / "README.md").read_text())
        for text in (self.README, (PLUGIN / "README.md").read_text()):
            self.assertNotIn('"overrides":', text)
            self.assertNotIn('"human": true', text)

    def test_the_unreleased_notes_name_the_migration_and_the_command_exists(self) -> None:
        unreleased = release_notes(self, self.CHANGELOG, "**Configs in YAML**")
        migration = unreleased.split("### Migration", 1)[1]
        configs = migration.split("**Configs in YAML.**", 1)[1].split(" - ", 1)[0]
        for claim in ("`discipline config migrate --dry-run`", "`discipline config migrate`", "until 1.0",
                      "`discipline check` warns", "Both formats present", "two sources of truth",
                      "A project's own copy of a workflow keeps working", "`_comment`"):
            self.assertIn(claim, configs, claim)
        self.assertIn("**Configs in YAML**", unreleased.split("### Migration", 1)[0])
        for span in ("discipline config migrate --dry-run", "discipline config migrate"):
            self.assertIsNone(command_span_error(span), span)
        from discipline import cli  # noqa: PLC0415
        self.assertEqual(cli.COMMANDS["config"], ("config", "main"))
        self.assertTrue(callable(config.main))
        upgrade = " ".join((PLUGIN / "skills/upgrade/SKILL.md").read_text().split())
        self.assertIn("run `discipline config migrate --dry-run`", upgrade)  # what `/discipline:upgrade` applies

    def test_the_spec_describes_the_config_files_and_links_the_decision(self) -> None:
        part = " ".join(self.SPEC.split("**Config files**", 1)[1].split("\n## 6.", 1)[0].split())
        self.assertIn(self.DECISION, part)
        self.assertTrue((REPO / self.DECISION).exists())
        for claim in ("docs/proposals/configs-in-yaml.md", "stays JSON or JSONL", "`.claude/review/run.json`",
                      "two sources of truth", "`discipline config migrate [--dry-run]`", "until 1.0", "edits"):
            self.assertIn(claim, part, claim)
        proposal = (REPO / "docs/proposals/configs-in-yaml.md").read_text().split("\n---\n", 1)[0]
        self.assertIn(self.DECISION, proposal)


def release_notes(test: unittest.TestCase, changelog: str, marker: str) -> str:
    """The one CHANGELOG section that says `marker`, whitespace collapsed, found by what only it says, not by a
    literal `## Unreleased` heading, so releasing it (the dated `## <version> (YYYY-MM-DD)` heading
    `.github/release.py` asks for) keeps the gate green, as HarnessIndependenceDocsTest.notes_in does."""
    found = [FeedbackLoopDocsTest.section(test, changelog, heading)
             for heading in re.findall(r"^## (?:Unreleased\b|\d+\.\d+\.\d+\b).*$", changelog, re.M)]
    found = [section for section in found if marker in section]
    test.assertEqual(len(found), 1, f"one CHANGELOG section says {marker}")
    return " ".join(found[0].split("\n", 2)[2].split())


class ReleaseNotesTest(unittest.TestCase):
    """`release_notes` finds a feature's notes before and after their release (review finding cli#1)."""

    CHANGELOG = (REPO / "CHANGELOG.md").read_text()

    def test_releasing_the_notes_keeps_them_found(self) -> None:
        # Regression: the notes were found only under a literal `## Unreleased`, so the release commit,
        # which dates that heading, raised IndexError and turned the gate red.
        released = re.sub(r"^## Unreleased$", "## 9.9.0 (2027-01-05)", self.CHANGELOG, count=1, flags=re.M)
        self.assertNotIn("\n## Unreleased\n", released)
        for marker in ("**Tasks cover their own files**", "**Configs in YAML**"):
            self.assertEqual(release_notes(self, released, marker), release_notes(self, self.CHANGELOG, marker))
        newer = released.replace("\n## 9.9.0 (2027-01-05)\n", "\n## Unreleased\n\nSomething newer.\n\n## 9.9.0 (2027-01-05)\n", 1)
        self.assertEqual(release_notes(self, newer, "**Tasks cover their own files**"),
                         release_notes(self, self.CHANGELOG, "**Tasks cover their own files**"))
        with self.assertRaisesRegex(AssertionError, "one CHANGELOG section says"):
            release_notes(self, self.CHANGELOG, "**No such feature**")


class TasksCoverTheirFilesDocsTest(unittest.TestCase):
    """docs/proposals/tasks-cover-their-files.md §6 step 5 (task tasks-cover-their-files/05; E10, "claims match
    the code"): the README's command table and the plugin README's command list name only commands the CLI
    has, and name `review cover` and `build widen`; the release notes name what was built, with the
    migration for tasks that share a path; the spec describes it and links the maintainer's decision."""

    README = (REPO / "README.md").read_text()
    PLUGIN_README = (PLUGIN / "README.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()
    SPEC = (REPO / "docs/SPEC.md").read_text()
    DECISION = "docs/decisions/2026-12-31-a-new-file-goes-to-the-unit-with-most-files-in-its-nearest-f.md"

    def table_rows(self) -> dict[str, str]:
        """The README's command table: {the first cell, the row}."""
        table = FeedbackLoopDocsTest.section(self, self.README, "## The `discipline` command")
        return {row.split(" | ", 1)[0]: row for row in table.splitlines() if row.startswith("| `discipline")}

    def subcommands(self, command: str) -> set[str]:
        usage = subprocess.run([DISCIPLINE, command, "--help"], capture_output=True, text=True).stdout
        return cli_subcommands(usage) or set()

    def test_the_readme_table_names_review_cover_and_build_widen_as_the_cli_has_them(self) -> None:
        self.assertIn("cover", self.subcommands("review"))
        self.assertIn("widen", self.subcommands("build"))
        rows = self.table_rows()
        cover = [first for first in rows if first.startswith("| `discipline review cover")]
        self.assertEqual(len(cover), 1, "one row for `discipline review cover`")
        span = re.search(r"`(discipline review cover[^`]*)`", cover[0]).group(1)
        self.assertIsNone(command_span_error(span))
        for flag in ("--unit", "--dry-run", "--json"):  # every flag the command has, in its row
            self.assertIn(flag, span, flag)
        build = [first for first in rows if first.startswith("| `discipline build ")]
        self.assertEqual(len(build), 1)
        self.assertRegex(build[0], r"(?<![\w-])widen(?![\w-])")
        self.assertIn("`widen <id> --why <text> -- <path>...`", rows[build[0]])
        self.assertIn("listed as an assumption", rows[build[0]])

    def test_the_plugin_readme_lists_exactly_the_cli_s_commands(self) -> None:
        from discipline import cli  # noqa: PLC0415
        listed = " ".join(self.PLUGIN_README.split("`discipline help` lists the commands:", 1)[1].split("\n\n", 1)[0].split())
        names = {item.split()[0] for item in re.findall(r"`([^`]+)`", listed)}
        self.assertEqual(names, set(cli.COMMANDS))
        for grouped in ("`review …`", "`build …`"):  # where `review cover` and `build widen` live
            self.assertIn(grouped, listed)

    def test_the_unreleased_notes_name_what_was_built_and_the_migration(self) -> None:
        unreleased = release_notes(self, self.CHANGELOG, "**Tasks cover their own files**")
        changes, migration = unreleased.split("### Migration", 1)
        entry = changes.split("**Tasks cover their own files**", 1)[1]
        for claim in ("`discipline review cover [FILE ...] [--unit ID] [--dry-run] [--json]`",
                      "**`discipline tasks built` covers the task's new files**", "`covered`",
                      "`needsPaths`", "`discipline build widen <id> --why=TEXT -- <path>...`", "once per task",
                      "`docs/assumptions/<proposal>.md`", "**A new `discipline check` problem:**",
                      # the exit codes and refusals as docs/SPEC.md §6.1 and review.cmd_cover have them (gate#1)
                      "exits 1 when a file is left open", "It refuses with exit 2, writing nothing",
                      "missing or ignored by git", "an unknown `--unit`"):
            self.assertIn(claim, entry, claim)
        for span in sorted(set(re.findall(r"`(discipline [^`]+)`", entry))):
            self.assertIsNone(command_span_error(span), span)
        shared = migration.split("**Tasks that share a path.**", 1)[1].split(" - ", 1)[0]
        for claim in ("fails `discipline check`", "until a `depends-on` orders them", "`depends-on: [<id>]`"):
            self.assertIn(claim, shared, claim)
        # The fix the migration names is the one the problem prints.
        first = tasks.Task(id="p/01", path=REPO / "docs/tasks/p/01-a.md", proposal="docs/proposals/p.md", status="ready")
        second = tasks.Task(id="p/02", path=REPO / "docs/tasks/p/02-b.md", proposal="docs/proposals/p.md", status="ready")
        self.assertIn("`depends-on: [p/01]`", tasks.overlap_problem(first, second, "src/x.py"))

    def test_the_spec_describes_covering_widening_and_ordering_and_links_the_decision(self) -> None:
        part = self.SPEC.split("- **New files and units.yaml**", 1)[1].split("- **`Verified:` on every commit**", 1)[0]
        part = " ".join(part.split())
        for claim in ("**Which unit covers a new file**", "`discipline review cover [FILE ...] [--unit ID] [--dry-run] [--json]`",
                      "most of the covered files in the file's own folder", "`<folder>/**`", "exits 1",
                      "exit 2", "**Tasks that share a path are ordered**", "**Widening a task's paths**",
                      "`needsPaths`", "once per task", "`discipline tasks built` (with and without `--strict`)"):
            self.assertIn(claim, part, claim)
        self.assertIn(self.DECISION, part)
        decision = (REPO / self.DECISION).read_text()
        for claim in ("decided-by: people", "people: [maintainer]", "Q1 (a)", "Q2 (b)", "## Alternatives turned down"):
            self.assertIn(claim, decision, claim)
        proposal = (REPO / "docs/proposals/tasks-cover-their-files.md").read_text().split("\n---\n", 1)[0]
        self.assertIn(self.DECISION, proposal)


class DagRunnerDocsTest(unittest.TestCase):
    """docs/proposals/dag-runner.md build step 12 (task dag-runner/12; §3.3 "Permissions", §3.5 "Interactive
    sessions"; E10, "claims match the code"): every `discipline run ...` and `discipline pipelines ...` the
    README, the plugin README, the working skill and the release notes name exists in the CLI; the READMEs
    state the permissions in plain words, as the Claude Code adapter has them; the release notes migrate the
    runner's files as `discipline init` and the gate do; the spec's §6.8 and §6.9 link the decision."""

    README = (REPO / "README.md").read_text()
    PLUGIN_README = (PLUGIN / "README.md").read_text()
    WORKING = (PLUGIN / "skills/working/SKILL.md").read_text()
    CHANGELOG = (REPO / "CHANGELOG.md").read_text()
    SPEC = (REPO / "docs/SPEC.md").read_text()
    DECISION = "docs/decisions/2026-12-31-runs-get-their-own-worktrees-in-phase-2-and-the-runner-needs.md"
    RUNNER_SPAN = re.compile(r"`(discipline (?:run|pipelines)\b[^`]*)`")
    # The permissions sentence of the proposal's §3.3 (§Q-a 3), as the READMEs state it.
    NO_SANDBOX = "on a machine with no sandbox, an agent can do whatever the user running it can"

    def notes(self) -> str:
        return release_notes(self, self.CHANGELOG, "**The DAG runner**")

    def texts(self) -> dict[str, str]:
        return {"README.md": self.README, "plugins/discipline/README.md": self.PLUGIN_README,
                "skills/working/SKILL.md": self.WORKING, "CHANGELOG.md (the runner's notes)": self.notes()}

    def test_every_run_and_pipelines_command_the_texts_name_exists(self) -> None:
        for source, text in self.texts().items():
            spans = sorted(set(self.RUNNER_SPAN.findall(text)))
            self.assertTrue(any(s.startswith("discipline run ") for s in spans), f"{source} names `discipline run`")
            self.assertTrue(any(s.startswith("discipline pipelines ") for s in spans), source)
            for span in spans:
                self.assertIsNone(command_span_error(" ".join(span.split())), f"{source}: {span}")
        # Following runs is named wherever starting them is (§3.5).
        for source, text in self.texts().items():
            self.assertIn("`discipline run status", " ".join(text.split()), source)

    def test_the_help_texts_no_longer_call_phase_2_in_progress(self) -> None:
        # Phase 2 is built (docs/SPEC.md §6.8 "Where things stand"); the help texts said "in progress".
        for args in ([], ["run"], ["pipelines"]):
            out = subprocess.run([DISCIPLINE, *args, "--help"], capture_output=True, text=True).stdout
            self.assertNotIn("in progress", " ".join(out.split()), f"discipline {' '.join(args)} --help")

    def test_the_span_check_catches_a_run_subcommand_or_flag_that_does_not_exist(self) -> None:
        self.assertIn("discipline run watch: 'watch' is not a subcommand", command_span_error("discipline run watch"))
        self.assertIn("unknown flags ['--follow']", command_span_error("discipline run status --follow"))
        self.assertIsNotNone(command_span_error("discipline pipelines edit"))

    def test_the_readmes_state_the_permissions_as_the_adapter_has_them(self) -> None:
        from discipline import runner_claude  # noqa: PLC0415
        for source, text in (("README.md", self.README), ("plugins/discipline/README.md", self.PLUGIN_README)):
            flat = " ".join(text.split())
            self.assertIn(self.NO_SANDBOX, flat.lower(), source)
            self.assertIn("full permissions", flat, source)
            self.assertIn("doesn't detect or require a sandbox", flat, source)
            self.assertIn("permission prompts skipped", flat, source)
        # What the READMEs say is what the adapter does: every role, writing or read-only, skips the prompts.
        for role in ("builder", "reviewer"):
            self.assertIn("--dangerously-skip-permissions", runner_claude.command(role, None, plugin_dir=PLUGIN))
        self.assertIn("--disallowedTools", runner_claude.command("reviewer", None, plugin_dir=PLUGIN))
        # The loops in a session stay on the workflows (§3.5), and the working skill says where runs are acceptable.
        for source, text in self.texts().items():
            if source.startswith("CHANGELOG"):
                continue
            flat = " ".join(text.split())
            self.assertRegex(flat, r"`/discipline:build-loop` and `/discipline:review-loop` stay", source)
        self.assertIn("full permissions", " ".join(self.WORKING.split()))

    def test_the_release_notes_migrate_the_runner_s_files_as_the_code_has_them(self) -> None:
        from discipline import gate  # noqa: PLC0415
        notes = self.notes()
        self.assertIn("docs/proposals/dag-runner.md", notes)
        self.assertIn(self.DECISION, notes)
        migration = notes.split("### Migration", 1)[1]
        files = migration.split("**The DAG runner's files.**", 1)[1].split("**The gate cache's new place.**", 1)[0]
        for claim in ("`discipline init`", "`.discipline/pipelines/build.yaml`", "`discipline pipelines init`",
                      "`discipline pipelines diff --default`", "`.discipline/runs/`", "`.discipline/worktrees/`"):
            self.assertIn(claim, files, claim)
        for line in (".discipline/runs/", ".discipline/worktrees/"):  # what init really adds
            self.assertIn(line, init.GITIGNORE_RUNS, line)
        cache = migration.split("**The gate cache's new place.**", 1)[1].split(" - ", 1)[0]
        self.assertIn(f"`{gate.LEGACY_GATE_CACHE_FILE}`", cache)
        self.assertIn("`discipline/gate.jsonl`", cache)
        self.assertIn("`/discipline:upgrade`", migration)
        upgrade = (PLUGIN / "skills/upgrade/SKILL.md").read_text()
        for claim in ("discipline pipelines init", ".discipline/runs/", ".discipline/worktrees/"):
            self.assertIn(claim, upgrade, claim)

    def test_the_spec_says_where_things_stand_and_links_the_decision(self) -> None:
        section_8 = " ".join(self.SPEC.split("\n### 6.8 ", 1)[1].split("\n### 6.9 ", 1)[0].split())
        stand = section_8.split("**Where things stand:**", 1)[1].split("**What phase 1 built**", 1)[0]
        self.assertIn(self.DECISION, stand)
        self.assertIn("phases 1 and 2 are built", stand)
        self.assertIn("stay the default until phase 3's benchmark", stand)
        self.assertTrue((REPO / self.DECISION).exists())
        section_9 = self.SPEC.split("\n### 6.9 ", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("in progress", section_9.split("\n", 1)[0])
        self.assertIn(self.DECISION, " ".join(section_9.split()))
        for heading in ("Permissions and interactive sessions", "The graph", "Runners", "The Claude Code adapter",
                        "Roles to runners", "Pipeline files", "Run worktrees, claims and delivery", "The executor",
                        "The run commands", "Run status and the ETA"):
            self.assertRegex(section_9, rf"\n#### {re.escape(heading)}\b", heading)
        proposal = (REPO / "docs/proposals/dag-runner.md").read_text().split("\n---\n", 1)[0]
        self.assertIn(self.DECISION, proposal)


# The texts a person or an agent reads that may name a config (docs/proposals/configs-in-yaml.md §3.6): the
# skills (guides, references, the bootstrap templates), the agents' checklists, the workflows, the prompts, the
# help texts and the README files. CHANGELOG.md is history and keeps the names each release had.
def CONFIG_TEXTS() -> list[Path]:  # noqa: N802  (read like the constant it stands for)
    roots = [PLUGIN / "skills", PLUGIN / "agents", PLUGIN / "workflows"]
    files = [p for root in roots for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    return files + [PLUGIN / "src/discipline" / f for f in ("prompt.py", "cli.py", "handover.py")] + \
        [REPO / "README.md", PLUGIN / "README.md"]


# A config path of the form `.agents/<x>.(json|yaml)` or `.claude/review/<x>.(json|yaml)` (`.jsonl` is not one).
CONFIG_PATH = re.compile(r"(?<![\w.])((?:\.agents|\.claude/review)/[\w./<>*-]+?\.(?:json|yaml))(?![\w])")
# A config by its old JSON name, with or without its folder.
OLD_CONFIG = re.compile(r"(?<![\w-])(?:profile|project|units)\.json(?![\w])")
# Machine state that stays JSON (proposal §3.1): the run state, and the review loop's file of a run's outcomes.
MACHINE_STATE = {".claude/review/run.json", ".claude/review/outcomes.tmp.json"}
# Where a text may name a config's old JSON name: it says the file is the older format or is migrated.
OLD_CONTEXT = re.compile(r"older|old format|before 0\.9|migrat", re.I)
# A YAML config named on a line that also gives a value as a JSON object, which discipline's YAML refuses
# (a flow mapping other than `{}`; review finding method#1).
YAML_CONFIG = re.compile(r"(?<![\w-])(?:profile|project|units)\.yaml(?![\w])")
JSON_OBJECT = re.compile(r'\{\s*"[\w-]+"\s*:')


def config_claims(text: str, source: str) -> list[str]:
    """The config paths `text` (from `source`) names that are neither a config's YAML name nor machine state, and
    the old JSON names it gives outside a sentence about the older format or the migration."""
    flat = " ".join(text.split())
    known = {config.names(n)[0] for n in config.CONFIGS}
    old = {config.names(n)[1] for n in config.CONFIGS}
    problems = [f"{source}: `{p}` is no config `config.py` knows, nor machine state"
                for p in CONFIG_PATH.findall(flat) if p not in known | old | MACHINE_STATE]
    for m in OLD_CONFIG.finditer(flat):
        window = flat[max(0, m.start() - 200):m.end() + 80]
        if OLD_CONTEXT.search(window):
            continue
        problems.append(f"{source}: names the config by its old JSON name: ...{flat[max(0, m.start() - 60):m.end() + 20]}...")
    problems += [f"{source}: gives a YAML config's value as a JSON object: {line.strip()[:120]}"
                 for line in text.splitlines() if YAML_CONFIG.search(line) and JSON_OBJECT.search(line)]
    return problems


if __name__ == "__main__":
    unittest.main()
