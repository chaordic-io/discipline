"""`discipline prompt <role>`: the prompts of the loops' agents, built by the CLI whatever runs the agent
(docs/SPEC.md §6.6; docs/proposals/harness-independence.md §3.3, build step 1; task harness-independence/01).
Each role's prompt holds its parts, its hash is stable, and what can't be built exits non-zero with one
line. Real git repositories in temporary folders (tests/test_team.py `Repo`), never this repository.

`follow` is shared with the workflow tests: it runs the `discipline prompt` command a workflow step's
prompt points at, with the input the workflow wrote for it, so their assertions follow the text to where
it now lives."""
import hashlib
import json
import re
import shlex
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_tasks import TaskRepo  # noqa: E402
from test_team import L  # noqa: E402
from discipline import prompt  # noqa: E402

COMMAND = re.compile(r"`(discipline prompt [^`]+)`")
BLOCKING_BAR = "If the brief leaves a blocking question (a very high bar: its wrong answer would take the product"
LONG = "in the foreground with the longest timeout your shell tool allows (600000 ms), never in the background"


def command_of(text: str) -> list[str]:
    """The arguments after `discipline prompt` of the command a workflow step's prompt points at."""
    m = COMMAND.search(text)
    assert m, f"no `discipline prompt` command in: {text[:300]}"
    return shlex.split(m.group(1))[2:]


def input_of(prompts: dict, label: str, file: str) -> str:
    """The JSON the workflow wrote to `file` for step `label`: in the step's own prompt (the fixer writes its
    own), in its `input:<label>` step (a reader's), or in the bookkeeping step that wrote it (`resume:`,
    `confine:`)."""
    want = f"write this JSON verbatim to {file} "
    for p in [prompts[label], prompts.get(f"input:{label}", ""), *prompts.values()]:
        if want in p:
            return p.rsplit("\n", 1)[1]
    raise AssertionError(f"nothing writes {file} for {label}")


def plan_run(repo, plan: dict) -> None:
    """The run.json a review plan would have saved for a scripted plan: its units and project settings."""
    repo.write(f"{L.review}/run.json", json.dumps({"started": plan.get("run"), "selected": plan.get("selected", []),
                                                      "project": plan.get("project") or {}}))


def reviewed(prompts: dict, plan: dict, labels: list[str] | None = None) -> dict[str, str]:
    """What the agents of the review loop's steps `labels` act on (every step whose prompt points at a
    `discipline prompt` command when None), by label: each command followed in one temporary repository holding
    the scripted plan's run.json and the inputs the workflow wrote. The review side's one helper, as
    test_build_loop `rendered` is the build side's."""
    if labels is None:
        labels = [label for label, text in prompts.items() if "`discipline prompt " in text]
    repo = TaskRepo()
    try:
        plan_run(repo, plan)
        return {label: follow(prompts, label, repo) for label in labels}
    finally:
        repo.close()


def follow(prompts: dict, label: str, repo) -> str:
    """What the agent of workflow step `label` acts on: its `discipline prompt` command run in `repo`, with
    the input the workflow wrote for it."""
    args = command_of(prompts[label])
    if "--input" in args:
        file = args[args.index("--input") + 1]
        repo.write(file, input_of(prompts, label, file))
    out = repo.run("prompt", *args)
    assert out.returncode == 0, (label, args, out.stderr)
    return out.stdout


class PromptRepo(TaskRepo):
    """Two tasks of the accepted proposal `invoicing`, and the project's settings the build loop reads."""

    def __init__(self) -> None:
        super().__init__()
        self.ok("tasks", "new", "Numbers", "--proposal", "invoicing", "--owns", "src/billing/", "tests/billing/")
        self.ok("tasks", "new", "Pages", "--proposal", "invoicing", "--owns", "src/pages/", "src/billing/")
        self.settings(fixGate="make lint", targetedChecks="one test module")
        self.commit("tasks")

    def settings(self, **changes) -> None:
        project = self.read_config("project")
        project.update(changes)
        self.write_config("project", project)

    def prompt(self, *args: str) -> str:
        return self.ok("prompt", *args)

    def fails(self, *args: str) -> str:
        out = self.run("prompt", *args)
        assert out.returncode != 0, (args, out.stdout)
        return out.stderr

    def input(self, data, name: str = "in.json") -> str:
        text = data if isinstance(data, str) else json.dumps(data)
        self.write(f"{L.build}/prompts/{name}", text)
        return f"{L.build}/prompts/{name}"


class BuildRolesTest(unittest.TestCase):
    def setUp(self):
        self.repo = PromptRepo()

    def tearDown(self):
        self.repo.close()

    def test_the_builder_gets_its_task_brief_paths_checks_and_the_blocking_bar(self):
        r = self.repo
        text = r.prompt("builder", "invoicing/01")
        self.assertTrue(text.startswith('You are building task invoicing/01 ("Numbers") of an accepted proposal.\n'
                                        "Work in the repository root.\n"), text[:200])
        self.assertIn("The task file (docs/tasks/invoicing/01-numbers.md), your brief:\n-----\n---\ntitle: Numbers", text)
        self.assertIn("## Brief", text)  # the task file itself, as `build plan` gives it
        self.assertIn("It owns: src/billing/, tests/billing/ (and you may update docs/). Stay inside those paths.", text)
        self.assertIn("While iterating run targeted checks (one test module); before you finish, run the fast gate: "
                      "make lint. The loop runs the full gate (true) itself.", text)
        self.assertIn(BLOCKING_BAR, text)
        self.assertNotIn("not verified yet", text)
        self.assertEqual(text.rstrip("\n"), json.loads(r.prompt("builder", "invoicing/01", "--json"))["prompt"])

    def test_the_builder_in_a_worktree_the_overlay_the_affected_gate_and_the_smoke_command(self):
        r = self.repo
        text = r.prompt("builder", "invoicing/02", "--where", "/tmp/a tree")
        self.assertIn("Work in /tmp/a tree (a git worktree of the repository): cd there first; every path below is relative to it.", text)
        r.write(".agents/overlays/builder.md", "Use the money type for amounts.\n")
        r.settings(affectedGate="python3 -m unittest {files}", smoke="make smoke")
        text = r.prompt("builder", "invoicing/01")
        self.assertIn("## This project", text)
        self.assertIn("Use the money type for amounts.", text)
        self.assertIn("run the fast gate: `discipline gate --affected`", text)
        self.assertIn(LONG, text)
        self.assertNotIn("make lint", text)
        self.assertIn("The loop runs the full gate (true) and then the project's smoke command (make smoke), which starts "
                      "the product and checks it from outside, itself.", text)

    def test_the_repairer_gets_what_is_not_verified_yet(self):
        r = self.repo
        text = r.prompt("repairer", "invoicing/01", "--input", r.input({"fixing": "code changed without a test"}))
        self.assertIn("\nThe task is not verified yet (`discipline tasks built --strict`, or the first builder stopped "
                      "before finishing). Finish or fix what is reported below, then stop:\ncode changed without a test\n", text)
        self.assertIn("Work in the repository root.", text)
        self.assertIn(BLOCKING_BAR, text)

    def test_the_builder_and_repairer_name_review_cover_and_the_command_exists(self):
        """docs/proposals/tasks-cover-their-files.md §3.5 and E10 (claims match the code): both prompts say new
        files are covered when the task is verified and name the command to run when verification asks for a
        unit; that command, with the flag it shows, is one the CLI has."""
        r = self.repo
        for text in (r.prompt("builder", "invoicing/01"),
                     r.prompt("repairer", "invoicing/01", "--input", r.input({"fixing": "x"}, "cover.json"))):
            self.assertIn("New files are put in review units when the task is verified; when verification asks for a "
                          "unit, run the command it names (`discipline review cover <file> --unit <id>`).", text)
        named = re.findall(r"`discipline review cover ([^`]*)`", prompt.COVER)
        self.assertEqual(named, ["<file> --unit <id>"])
        help_text = r.run("review", "cover", "--help")
        self.assertEqual(help_text.returncode, 0, help_text.stderr)
        self.assertIn("--unit", help_text.stdout)
        self.assertIn("[files ...]", help_text.stdout)

    def test_the_builder_and_repairer_ask_for_needs_paths_and_the_command_they_name_exists(self):
        """docs/proposals/tasks-cover-their-files.md §3.6 and E10: both prompts ask for `needsPaths` only after
        trying inside the task's paths, say the loop (not the agent) runs `discipline build widen`, and that
        command, with the flag the loop gives it, is one the CLI has."""
        r = self.repo
        for text in (r.prompt("builder", "invoicing/01"),
                     r.prompt("repairer", "invoicing/01", "--input", r.input({"fixing": "x"}, "needs.json"))):
            self.assertIn(prompt.NEEDS_PATHS, text)
        self.assertIn("If, after trying inside those paths,", prompt.NEEDS_PATHS)
        self.assertIn("`discipline build widen`, which the loop runs, not you", prompt.NEEDS_PATHS)
        help_text = r.run("build", "widen", "--help")
        self.assertEqual(help_text.returncode, 0, help_text.stderr)
        self.assertIn("--why TEXT", help_text.stdout)
        self.assertIn("PATH [PATH ...]", help_text.stdout)

    def test_the_build_after_a_widening_is_told_what_was_widened_and_why(self):
        r = self.repo
        widened = [{"path": "tests/test_init.py", "why": "pins the old template"}, {"path": "README.md", "why": ""}]
        text = r.prompt("repairer", "invoicing/01", "--input", r.input({"fixing": "- the tests fail", "widened": widened}))
        self.assertIn("The loop widened the task's paths for what could not be done inside them: tests/test_init.py "
                      "(pins the old template); README.md (no reason given). They are in the paths above now. Build the "
                      "task once more with them; that was its one widening: if it still needs others, return them under "
                      "`needsPaths` and the loop stops for a person.", text)
        self.assertNotIn("The loop widened", r.prompt("repairer", "invoicing/01", "--input", r.input({"fixing": "x"})))
        for bad in ({"fixing": "x", "widened": "tests/"}, {"fixing": "x", "widened": [{"why": "no path"}]}):
            self.assertIn("`widened`", r.fails("repairer", "invoicing/01", "--input", r.input(bad, "bad.json")))

    def test_the_batch_repairer_gets_every_brief_their_joint_paths_and_the_failure(self):
        r = self.repo
        gate = r.input({"output": "nothing committed: the gate (`true`) fails:\nFAIL test_x"})
        text = r.prompt("batch-repairer", "invoicing/01", "invoicing/02", "--input", gate)
        self.assertIn('----- invoicing/01 ("Numbers"), docs/tasks/invoicing/01-numbers.md\n---', text)
        self.assertIn('----- invoicing/02 ("Pages"), docs/tasks/invoicing/02-pages.md\n---', text)
        self.assertIn("Together they own: src/billing/, tests/billing/, src/pages/ (and you may update docs/).", text)
        self.assertIn("The gate's output:\nnothing committed: the gate (`true`) fails:\nFAIL test_x\n", text)
        self.assertIn("Find why the gate fails", text)
        self.assertIn("in `task` the id of the task above it belongs to", text)
        r.settings(smoke="make smoke")
        smoke = r.input({"output": "nothing committed: the smoke command (`make smoke`) fails:\n503"}, "smoke.json")
        text = r.prompt("batch-repairer", "invoicing/01", "invoicing/02", "--input", smoke)
        self.assertIn("The full gate passed; the smoke command (make smoke) fails. Its output:", text)
        self.assertIn("Find why the smoke command fails", text)

    def test_the_slicer_gets_its_proposal(self):
        text = self.repo.prompt("slicer", "invoicing")
        self.assertTrue(text.startswith("You are writing the tasks of the accepted proposal invoicing "
                                        "(docs/proposals/invoicing.md) inside the build-loop workflow."), text[:200])
        self.assertIn('`discipline tasks new "<title>" --proposal invoicing ...`', text)
        self.assertIn("Change only docs/tasks/invoicing/ and, for a return, docs/proposals/invoicing.md", text)
        # tasks-cover-their-files/03: tasks of one proposal that share a path must be ordered
        self.assertIn("tasks that own the same path, or one a folder of the other's path, must be ordered with "
                      "`--depends-on`, or the loop refuses the slicing", text)
        self.assertIn("no proposal docs/proposals/nope.md", self.repo.fails("slicer", "nope"))


FINDING = {"id": "billing#1", "unit": "billing", "lens": "security", "severity": "high", "file": "src/billing/invoice.py",
           "line": 3, "title": "D1", "type": "defect", "scenario": "s", "fix": "f", "verdict": "refuted: guarded"}
QUESTION = {"id": "billing#2", "unit": "billing", "lens": "behaviour", "severity": "low", "file": "src/billing/invoice.py",
            "title": "Q1", "type": "question", "scenario": "unclear", "fix": "50", "options": ["50", "100"]}


class ReviewRolesTest(unittest.TestCase):
    """The review roles, from a real `discipline review plan` (run.json) and the inputs the workflow writes."""

    def setUp(self):
        self.repo = PromptRepo()
        self.plan = json.loads(self.repo.ok("review", "plan", "--max-units", "10"))
        self.why = next(s["why"] for s in self.plan["selected"] if s["unit"] == "billing")

    def tearDown(self):
        self.repo.close()

    def test_the_reviewer_gets_its_unit_lenses_review_context_and_checks_from_before_the_change(self):
        r = self.repo
        billing = next(s for s in self.plan["selected"] if s["unit"] == "billing")
        text = r.prompt("reviewer", "billing")
        self.assertIn(f"Unit: billing (never reviewed). Lenses: {', '.join(billing['lenses'])}.\n", text)
        self.assertIn("Unit billing has never been reviewed.", self.why)  # the tasks own its paths: the proposal is named
        self.assertIn("Why this changed (`discipline review context <unit>`):\n" + self.why.strip(), text)
        self.assertIn("it should do what its task asked, and nothing more", text)
        for lens in billing["lenses"]:
            self.assertIn(f"{lens} → `discipline review checklist {lens} --unit billing`", text)
        self.assertIn("`discipline review specifics --unit billing`", text)
        self.assertIn("Read every file of the unit in full, tests included.", text)
        self.assertIn("Set `blocking` true " + prompt.BLOCKING, text)
        self.assertIn("1. Run `discipline review show billing`.", text)

    def test_the_review_roles_keep_the_plans_settings_whatever_changes_after_it(self):
        r = self.repo
        before = r.prompt("reviewer", "billing")
        r.settings(name="renamed", scriptCheckable="")  # a fixer editing project.json mid-run
        self.assertEqual(r.prompt("reviewer", "billing"), before)

    def test_a_unit_outside_the_plan_or_unknown_is_refused(self):
        r = self.repo
        plan = json.loads(r.ok("review", "plan", "--max-units", "10", "--unit", "core"))
        self.assertEqual([s["unit"] for s in plan["selected"]], ["core"])
        self.assertIn(f"unit billing is not in the review run's plan ({L.review}/run.json)", r.fails("reviewer", "billing"))
        self.assertIn("unknown unit nope", r.fails("reviewer", "nope"))

    def test_the_skeptic_and_the_second_verifier_get_the_findings_and_their_units_review_context(self):
        r = self.repo
        data = {"run": self.plan["run"], "scope": "billing", "findings": [FINDING, QUESTION]}
        text = r.prompt("skeptic", "--input", r.input(data))
        self.assertIn("verifying code-review findings (billing) of the", text)
        self.assertIn("an assumption listed under \"Why this changed\" below", text)
        self.assertIn("Why this changed (`discipline review context <unit>`):\n" + self.why.strip(), text)
        self.assertIn("#0 [billing#1] (security/high) D1 @ src/billing/invoice.py:3\n  scenario: s\n  fix: f\n"
                      "  verifier: refuted: guarded\n\n#1 [billing#2] QUESTION (behaviour/low) Q1 @ src/billing/invoice.py\n"
                      "  unclear: unclear\n  options: 50 | 100\n  recommended: 50", text)
        text = r.prompt("second-verifier", "--input", r.input({**data, "findings": [FINDING]}, "two.json"))
        self.assertIn("checking 1 serious code-review finding(s) (billing)", text)
        self.assertIn("#0 [billing#1] (security/high) D1 @ src/billing/invoice.py:3\n  scenario: s\n  fix: f", text)
        self.assertNotIn("verifier:", text)  # independent: it never sees the first verdict

    def test_the_fixer_gets_the_findings_the_questions_to_build_the_blocking_ones_and_its_gate(self):
        r = self.repo
        waiting = [{"title": "W1", "file": "src/b.py", "scenario": "deleting is final"}]
        data = {"run": self.plan["run"], "findings": [FINDING], "assume": [QUESTION], "waiting": waiting}
        text = r.prompt("fixer", "--input", r.input(data))
        self.assertIn("Findings:\n[billing#1] (security/high) D1 @ src/billing/invoice.py:3", text)
        self.assertIn("Questions to build on their recommended option", text.split("Fix each one.")[0])
        self.assertIn("[billing#2] QUESTION", text.split("Questions to build on their recommended option")[1].split("Fix each one.")[0])
        self.assertIn("Questions waiting for people", text)
        self.assertIn("- W1 (src/b.py): deleting is final", text)
        self.assertIn(f"If it is blocking ({prompt.BLOCKING}), don't decide it", text)
        self.assertIn("run your gate ONCE: make lint plus ", text)  # the plan's fixGate: no affected gate
        self.assertEqual(r.prompt("fixer", "--input", r.input({}, "empty.json")).count("(none)"), 1)

    def test_the_delta_reviewer_gets_the_lenses_checklists_and_the_fixed_units_review_context(self):
        r = self.repo
        data = {"run": self.plan["run"], "units": ["billing"], "lenses": [{"lens": "tests", "unit": "billing"}, {"lens": "security"}],
                "fixedUnits": ["billing"], "built": ["src/b.py: Q1 (built: 50)"], "raised": ['src/c.py: "x" > y']}
        text = r.prompt("delta-reviewer", "--input", r.input(data))
        self.assertIn("Run `discipline review specifics --unit billing`", text)
        self.assertIn("tests → `discipline review checklist tests --unit billing`; security → `discipline review checklist security`", text)
        self.assertIn(self.why.strip(), text)
        self.assertIn("keep to that intent", text)
        self.assertIn('don\'t raise them as questions again: ["src/b.py: Q1 (built: 50)"]', text)
        self.assertIn('(do not repeat): ["src/c.py: \\"x\\" > y"]', text)

    def test_a_run_whose_plan_a_nested_run_saved_over_still_gets_its_agents_prompts(self):
        # Regression (review-loop#1): the build loop's own review of a batch plans while this run is in progress
        # (SPEC §6); its plan replaced run.json, and every later agent of this run was refused its prompt.
        r = self.repo
        first = r.prompt("reviewer", "billing")
        nested = json.loads(r.ok("review", "plan", "--max-units", "10", "--unit", "core"))
        self.assertNotEqual(nested["run"], self.plan["run"])
        self.assertEqual(r.prompt("reviewer", "billing", "--run", str(self.plan["run"])), first)
        data = {"run": self.plan["run"], "scope": "billing", "findings": [FINDING]}
        self.assertIn("#0 [billing#1]", r.prompt("skeptic", "--input", r.input(data)))
        self.assertIn("[billing#1] (security/high) D1", r.prompt("fixer", "--input", r.input({**data, "scope": None}, "fix.json")))
        # The nested run's own agents get its plan, and its plan only.
        self.assertIn("Unit: core", r.prompt("reviewer", "core", "--run", str(nested["run"])))
        self.assertIn("unit billing is not in the review run's plan", r.fails("reviewer", "billing", "--run", str(nested["run"])))
        self.assertIn("unit billing is not in the review run's plan", r.fails("reviewer", "billing"))  # no --run: the latest
        # A run neither plan holds is refused.
        self.assertIn("is not in progress", r.fails("reviewer", "billing", "--run", "1"))
        self.assertIn("is for another review run", r.fails("skeptic", "--input", r.input({**data, "run": 1}, "old.json")))

    def test_a_finished_run_is_not_carried_by_the_next_plan(self):
        r = self.repo
        run = json.loads((r.root / f"{L.review}/run.json").read_text())
        r.write(f"{L.review}/run.json", json.dumps({**run, "finished": run["started"] + 1}))
        r.ok("review", "plan", "--max-units", "10", "--unit", "core")
        self.assertNotIn("otherRuns", json.loads((r.root / f"{L.review}/run.json").read_text()))
        self.assertIn("is not in progress", r.fails("reviewer", "billing", "--run", str(self.plan["run"])))

    def test_an_input_written_for_another_run_is_refused(self):
        r = self.repo
        stale = r.input({"run": self.plan["run"] - 1, "scope": "billing", "findings": [FINDING]})
        self.assertIn("is for another review run", r.fails("skeptic", "--input", stale))
        unnamed = r.input({"scope": "billing", "findings": [FINDING]}, "unnamed.json")  # a runner's own: no run named
        self.assertIn("#0 [billing#1]", r.prompt("skeptic", "--input", unnamed))

    def test_every_role_s_prompt_names_the_configs_by_their_yaml_name(self):
        # docs/proposals/configs-in-yaml.md §3.6, §5 Claims (task configs-in-yaml/06; E10): where a role's prompt
        # names a config, it is the YAML file; the only `.claude/review/*.json` a prompt may name is the run state.
        from discipline import config  # noqa: PLC0415
        r = self.repo
        # billing took in a file since its last review, so the reviewer's "took in" text is checked too.
        run = json.loads((r.root / f"{L.review}/run.json").read_text())
        run["selected"] = [{**s, "newlyCovered": ["src/billing/old.py"]} if s["unit"] == "billing" else s
                           for s in run["selected"]]
        r.write(f"{L.review}/run.json", json.dumps(run))
        data = {"run": self.plan["run"], "scope": "billing", "findings": [FINDING, QUESTION]}
        texts = {
            "builder": r.prompt("builder", "invoicing/01"),
            "repairer": r.prompt("repairer", "invoicing/01", "--input", r.input({"fixing": "x"}, "fix.json")),
            "batch-repairer": r.prompt("batch-repairer", "invoicing/01", "invoicing/02", "--input",
                                       r.input({"output": "FAIL"}, "gate.json")),
            "slicer": r.prompt("slicer", "invoicing"),
            "reviewer": r.prompt("reviewer", "billing"),
            "skeptic": r.prompt("skeptic", "--input", r.input(data, "skeptic.json")),
            "second-verifier": r.prompt("second-verifier", "--input", r.input({**data, "findings": [FINDING]}, "two.json")),
            "fixer": r.prompt("fixer", "--input", r.input({"run": self.plan["run"], "findings": [FINDING]}, "fixer.json")),
            "delta-reviewer": r.prompt("delta-reviewer", "--input", r.input(
                {"run": self.plan["run"], "units": ["billing"], "lenses": [{"lens": "tests"}], "fixedUnits": ["billing"]},
                "delta.json")),
        }
        self.assertIn("Unit billing took in these files since its last review (its paths in the units file were "
                      "widened): src/billing/old.py.", texts["reviewer"])
        yaml_names = {config.names(n)[0] for n in config.CONFIGS}
        for role, text in texts.items():
            self.assertIsNone(re.search(r"\b(?:profile|project|units)\.json\b", text), role)
            for path in re.findall(rf"(?:\.agents|\{L.review})/[\w./-]+?\.(?:json|yaml)(?![\w])", text):
                self.assertIn(path, yaml_names | {f"{L.review}/run.json"}, role)


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.repo = PromptRepo()

    def tearDown(self):
        self.repo.close()

    def one_line(self, err: str) -> str:
        self.assertEqual(err.strip().count("\n"), 0, err)
        return err

    def test_json_round_trips_and_the_hash_is_the_texts_sha256(self):
        r = self.repo
        plain = r.prompt("builder", "invoicing/01")
        out = json.loads(r.prompt("builder", "invoicing/01", "--json"))
        self.assertEqual(set(out), {"role", "prompt", "hash"})
        self.assertEqual((out["role"], out["prompt"]), ("builder", plain.rstrip("\n")))
        self.assertEqual(out["hash"], hashlib.sha256(out["prompt"].encode("utf-8")).hexdigest())
        self.assertEqual(out["hash"], prompt.prompt_hash(out["prompt"]))

    def test_the_hash_is_stable_for_the_same_inputs_and_changes_with_any_of_them(self):
        r = self.repo
        h = lambda *a: json.loads(r.prompt(*a, "--json"))["hash"]  # noqa: E731
        first = h("builder", "invoicing/01")
        self.assertEqual(h("builder", "invoicing/01"), first)
        self.assertNotEqual(h("builder", "invoicing/02"), first)
        self.assertNotEqual(h("builder", "invoicing/01", "--where", "/tmp/w"), first)
        r.settings(targetedChecks="other checks")
        self.assertNotEqual(h("builder", "invoicing/01"), first)
        one = h("repairer", "invoicing/01", "--input", r.input({"fixing": "a"}))
        self.assertEqual(h("repairer", "invoicing/01", "--input", r.input({"fixing": "a"}, "again.json")), one)
        self.assertNotEqual(h("repairer", "invoicing/01", "--input", r.input({"fixing": "b"}, "b.json")), one)

    def test_an_unknown_role_a_missing_task_and_a_malformed_input_exit_non_zero_with_one_line(self):
        r = self.repo
        self.assertIn("unknown role 'nope'", self.one_line(r.fails("nope")))
        self.assertIn("no task invoicing/09", self.one_line(r.fails("builder", "invoicing/09")))
        self.assertIn("no task invoicing/09", self.one_line(r.fails("batch-repairer", "invoicing/01", "invoicing/09",
                                                                    "--input", r.input({"output": "x"}))))
        self.assertIn("is not valid JSON", self.one_line(r.fails("repairer", "invoicing/01", "--input", r.input("{nope", "bad.json"))))
        self.assertIn("is not a JSON object", self.one_line(r.fails("fixer", "--input", r.input("[1]", "list.json"))))
        self.assertIn("`fixing` must be a string", self.one_line(r.fails("repairer", "invoicing/01", "--input", r.input({"fixing": 3}, "n.json"))))
        self.assertIn("`findings` must be a list of objects",
                      self.one_line(r.fails("skeptic", "--input", r.input({"scope": "x", "findings": ["a"]}, "f.json"))))
        self.assertIn("`raised` must be a list of strings", self.one_line(r.fails("delta-reviewer", "--input", r.input({"raised": [1]}, "d.json"))))
        self.assertIn(f"no input file {L.build}/prompts/gone.json",
                      self.one_line(r.fails("fixer", "--input", f"{L.build}/prompts/gone.json")))
        self.assertIn("the following arguments are required: --input", r.fails("skeptic"))


ANSWERED = """# Assumptions: Invoicing

## Open

- [x] **A1. Which rounding?** — built (task invoicing/01)
  - [x] Half up _(recommended, built)_
  - [ ] Half even
  - [ ] Other:

- [ ] **A2. Which currency?** — built (task invoicing/01)
  - [x] EUR _(recommended, built)_
  - [ ] Other:
"""


class AnswersRoleTest(unittest.TestCase):
    """`discipline prompt answers` (docs/proposals/dag-runner.md §3.3 "The answers role", task dag-runner/04):
    the build loop's answers step as a prompt, with the guide `discipline doc answers` prints in it."""

    def setUp(self):
        self.repo = PromptRepo()

    def tearDown(self):
        self.repo.close()

    def test_it_prints_the_answers_guide_with_its_inputs(self):
        r = self.repo
        guide = r.ok("doc", "answers").strip()
        text = r.prompt("answers")
        self.assertTrue(text.startswith("People answered 0 assumption(s) in docs/assumptions/."), text[:200])
        self.assertIn(f"The guide:\n-----\n{guide}\n-----", text)
        self.assertIn("Return ok=true when each answered item is settled, and a short summary as `output`.", text)
        r.write("docs/assumptions/invoicing.md", ANSWERED)
        self.assertTrue(r.prompt("answers").startswith("People answered 1 assumption(s) in docs/assumptions/."))

    def test_a_checklist_that_cant_be_read_is_skipped_as_build_plan_skips_it(self):
        # Review finding review-loop#1: `assumptions.summary` skips an unreadable checklist, so the prompt counts
        # the readable ones and the command still succeeds.
        r = self.repo
        r.write("docs/assumptions/invoicing.md", ANSWERED)
        (r.root / "docs/assumptions/broken.md").write_bytes(b"# Assumptions\n\n- [x] \xff\xfe\n")
        self.assertTrue(r.prompt("answers").startswith("People answered 1 assumption(s) in docs/assumptions/."))

    def test_its_text_is_the_workflows_answers_step_with_the_guide_in_it(self):
        # The workflow's step points at the guide; the prompt carries it, and otherwise says what the step says.
        js = (PLUGIN / "workflows" / "build-loop.js").read_text(encoding="utf-8")
        step = re.search(r"`People answered \$\{answered\} assumption\(s\) in docs/assumptions/\. (.*?)`,\n", js)
        self.assertIsNotNone(step)
        tail = step.group(1).split("from the repository root. ", 1)[1].replace("\\`", "`")  # a template literal's escapes
        self.assertIn(tail, prompt.answers_prompt(2, "the guide"))

    def test_json_gives_role_prompt_and_hash(self):
        r = self.repo
        out = json.loads(r.prompt("answers", "--json"))
        self.assertEqual(set(out), {"role", "prompt", "hash"})
        self.assertEqual(out["role"], "answers")
        self.assertEqual(out["prompt"], r.prompt("answers").rstrip("\n"))
        self.assertEqual(out["hash"], prompt.prompt_hash(out["prompt"]))

    def test_answers_is_in_the_unknown_role_message(self):
        err = self.repo.fails("nope")
        self.assertEqual(err.strip().count("\n"), 0, err)
        self.assertIn("answers", err.split("(roles: ", 1)[1])
        self.assertIn("answers", prompt.ALL_ROLES)


class TemplateTest(unittest.TestCase):
    """The text is the workflows' as it was before it moved here (task harness-independence/01): these
    were rendered by build-loop.js `builderPrompt` and review-loop.js `askVerifier` with the same inputs."""

    TASK = {"id": "invoicing/01", "title": 'Numbers "quoted"', "file": "docs/tasks/invoicing/01-numbers.md",
            "owns": ["src/billing/", "src/x.py"], "brief": "---\ntitle: x\n---\n## Brief\nBuild it.\n"}
    BUILDER = ('You are building task invoicing/01 ("Numbers "quoted"") of an accepted proposal.\nWork in the repository root.\n\n'
               "The task file (docs/tasks/invoicing/01-numbers.md), your brief:\n-----\n---\ntitle: x\n---\n## Brief\nBuild it.\n\n"
               # The sentence on new files was added by docs/proposals/tasks-cover-their-files.md §3.5 (task 02).
               "-----\n\nIt owns: src/billing/, src/x.py (and you may update docs/). Stay inside those paths. New files are "
               "put in review units when the task is verified; when verification asks for a unit, run the command it names "
               "(`discipline review cover <file> --unit <id>`). "
               # The request for `needsPaths` was added by docs/proposals/tasks-cover-their-files.md §3.6 (task 04).
               "If, after trying inside those paths, the task can't be finished without changing files it doesn't own "
               "(a test that pins the old behaviour, a link to a renamed file), don't change them: return them under "
               "`needsPaths` (each {path, why}) with finished=false. The loop then adds them to the task's paths, once "
               "per task (`discipline build widen`, which the loop runs, not you; listed as an assumption for people to "
               "confirm), and builds the task again; it never widens into the gate's own definition, the review state or "
               "the paths of a task being built.\n\nFollow the builder's "
               "rules (CLAUDE.md and /discipline:working: spec first, tests in the same change, assumptions built on and reported, "
               "never commit). While iterating run targeted checks (one module); before you finish, run the fast gate: make lint. "
               "The loop runs the full gate (make check) itself.\nReturn finished=true only when the task is built and your fast "
               "gate passes. Report every assumption (question, options with the built one first, where it shows, a line of "
               "context). If the brief leaves a blocking question (a very high bar: its wrong answer would take the product or a "
               "large piece of work in a different direction, or destroy what can't be recovered), change nothing and return it "
               "under `blocking`.")

    def test_the_builder_prompt_is_the_workflows_text(self):
        settings = {"gate": "make check", "fixGate": "make lint", "targetedChecks": "one module"}
        self.assertEqual(prompt.builder_prompt(self.TASK, settings), self.BUILDER)

    def test_the_skeptic_prompt_is_the_workflows_text(self):
        selected = [{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "abc", "changed": ["src/a.py"],
                     "why": "Changes to unit core:\n\nTask invoicing/01\n"},
                    {"unit": "billing", "lenses": ["tests"], "reason": "never reviewed", "why": ""}]
        findings = [{"id": "core#1", "unit": "core", "lens": "behaviour", "severity": "high", "file": "src/a.py", "line": 12,
                     "title": "D1 -> x", "type": "defect", "scenario": "s", "fix": "f"},
                    {"id": "billing#1", "unit": "billing", "lens": "security", "severity": "critical", "file": "b.py", "line": 0,
                     "title": "S", "type": "defect", "scenario": "x", "fix": "y", "verdict": "refuted"},
                    {"id": "open#1", "lens": "tests", "severity": "medium", "file": "t.py", "title": "no unit"}]
        text = prompt.skeptic_prompt(prompt.ReviewRun(selected, {}), findings, "core")
        self.assertTrue(text.startswith("You are a skeptical senior engineer verifying code-review findings (core) of the "
                                        "project repo (read-only; do not modify files).\n"))
        self.assertIn("using its index.\n\nWhy this changed (`discipline review context <unit>`):\nChanges to unit core:\n\n"
                      "Task invoicing/01\n\nUnit billing has never been reviewed; no task or proposal on record names its paths.\n\n"
                      "Use it to judge the findings: a change that does more than its task asked, or a behaviour change no record "
                      "explains, is real when the code shows it.\n\n\n#0 [core#1] (behaviour/high) D1 -> x @ src/a.py:12\n"
                      "  scenario: s\n  fix: f\n\n#1 [billing#1] (security/critical) S @ b.py\n  scenario: x\n  fix: y\n"
                      "  verifier: refuted\n\n#2 [open#1] (tests/medium) no unit @ t.py\n  scenario: undefined\n  fix: undefined", text)

    def test_a_diff_reviewer_skips_only_changes_it_did_not_read(self):
        # A diff review reads the changes, not whole files: listing a changed file it read only the diff of as
        # `skipped` left the unit unmarked, so a batch's commit waited forever (build loop run 2026-12-28).
        # docs/assumptions/harness-independence.md#a13.
        diff = prompt.ReviewRun([{"unit": "core", "lenses": ["behaviour"], "reason": "changed", "since": "abc",
                                  "changed": ["src/a.py"], "why": ""}], {})
        text = prompt.reviewer_prompt(diff, "core")
        self.assertIn("read every change in the diff and enough surrounding code", text)
        self.assertIn("the unchanged parts of a changed file, that you did not read are not skips.", text)
        self.assertIn("List in `skipped` any changed file whose changes you did not read in full (ideally none)", text)
        self.assertNotIn("any unit file you did not read in full", text)
        # A first review still reads every file in full, and a skip is any file not read in full.
        first = prompt.ReviewRun([{"unit": "core", "lenses": ["behaviour"], "reason": "never reviewed", "why": ""}], {})
        text = prompt.reviewer_prompt(first, "core")
        self.assertIn("Read every file of the unit in full, tests included.", text)
        self.assertIn("List in `skipped` any unit file you did not read in full (ideally none).", text)

    def test_values_read_as_a_javascript_template_reads_them(self):
        js, truthy = prompt.js, prompt.truthy
        self.assertEqual([js(prompt.UNDEF), js(None), js(True), js(12), js(12.0), js(1.5), js([1, None, "a"]), js({})],
                         ["undefined", "null", "true", "12", "12", "1.5", "1,,a", "[object Object]"])
        self.assertEqual([truthy(x) for x in (prompt.UNDEF, None, 0, 0.0, "", False, [], {}, "0", 3)],
                         [False, False, False, False, False, False, True, True, True, True])
        self.assertEqual(prompt.stringify(['a "b" > c', "é"]), '["a \\"b\\" > c","é"]')


if __name__ == "__main__":
    unittest.main()
