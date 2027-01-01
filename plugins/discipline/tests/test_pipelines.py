"""The pipeline files (docs/SPEC.md §6.9 "Pipeline files"; docs/proposals/dag-runner.md §3.7, task
dag-runner/05): the defaults, loading, the fixed rules, and `discipline pipelines show|init|diff`."""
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
from discipline import pipelines as P  # noqa: E402
from discipline import yamlconf  # noqa: E402
from test_team import clean_env  # noqa: E402

NO_FAKE = {k: v for k, v in os.environ.items() if k != "DISCIPLINE_FAKE_RUNNER"}


def stages(name: str) -> list:
    return P.default_value(name)["stages"]


def pipeline(stage_list: list, version=1) -> dict:
    return {"version": version, "stages": stage_list}


def without(name: str, *kinds: str) -> list:
    return [s for s in stages(name) if s["kind"] not in kinds]


def changed(name: str, kind: str, **values) -> list:
    out = []
    for s in stages(name):
        out.append({**s, **values} if s["kind"] == kind else s)
    return out


class Folder:
    """A throwaway git repository (E5: never this one)."""

    def __init__(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, env=clean_env())

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def read(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def run(self, *args: str) -> subprocess.CompletedProcess:
        env = {k: v for k, v in clean_env().items() if k != "DISCIPLINE_FAKE_RUNNER"}
        return subprocess.run([str(PLUGIN / "bin" / "discipline"), "pipelines", *args], cwd=self.root,
                              capture_output=True, text=True, env=env)

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


SETTINGS = "build:\n  concurrency: 2\n  maxTasks: 20\n  batch:\n    tasks: 3\n    lines: 400\n"


class DefaultsTest(unittest.TestCase):
    def test_the_defaults_load_and_pass_the_fixed_rules(self):
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            for name in P.NAMES:
                value = yamlconf.loads(P.default_file(name).read_text(encoding="utf-8"))
                found = P.rules(name, value, {})
                self.assertEqual((found.problems, found.warnings), ([], []), name)
                self.assertEqual(value["version"], 1)
                # Every kind, in §3.4's order, once.
                self.assertEqual(tuple(s["kind"] for s in value["stages"]), P.KINDS[name])

    def test_the_agent_stages_have_their_roles_and_the_bounds_are_there(self):
        build = {s["kind"]: s for s in stages("build")}
        review = {s["kind"]: s for s in stages("review")}
        for name, by_kind in (("build", build), ("review", review)):
            for kind, s in by_kind.items():
                self.assertIn("concurrency", s, kind)
                self.assertIn("idle", s, kind)
                self.assertEqual(s.get("role"), P.ROLE_OF[name].get(kind), kind)
        self.assertEqual((build["repair"]["repairs"], build["batch-repair"]["repairs"]), (1, 1))
        self.assertEqual(review["delta"]["maxDelta"], 2)
        self.assertEqual(review["plan"]["maxUnits"], 8)
        self.assertEqual(build["plan"]["proposals"], "accepted")
        self.assertTrue(all(review[k]["readOnly"] for k in ("review", "verify", "second-verify", "delta")))
        self.assertFalse(review["fix"]["readOnly"])

    def test_the_defaults_are_package_data_beside_the_module_and_commented(self):
        for name in P.NAMES:
            text = P.default_file(name).read_text(encoding="utf-8")
            self.assertEqual(P.default_file(name).parent, Path(P.__file__).parent / "pipelines")
            self.assertGreater(text.count("\n  # "), len(P.KINDS[name]) - 1, name)  # a comment per stage

    def test_filled_from_the_settings(self):
        settings = yamlconf.loads(SETTINGS)
        build = {s["kind"]: s for s in P.default_value("build", settings)["stages"]}
        self.assertEqual(build["plan"]["maxTasks"], 20)
        self.assertEqual(build["plan"]["batch"], {"tasks": 3, "lines": 400})
        self.assertEqual([build[k]["concurrency"] for k in ("build", "verify", "repair", "commit")], [2, 2, 2, 1])
        # A malformed setting leaves the default (the settings' schema reports it).
        bad = {s["kind"]: s for s in P.default_value("build", {"build": {"concurrency": "2", "batch": 3}})["stages"]}
        self.assertEqual((bad["build"]["concurrency"], bad["plan"]["batch"]), (1, {"tasks": 1}))
        self.assertEqual(P.default_value("review", settings), P.default_value("review"))
        # The comments stay when filled.
        self.assertIn("# One builder per task", P.default_text("build", settings))

    def test_the_hash_is_canonical(self):
        a = {"version": 1, "stages": [{"kind": "plan", "idle": 10}]}
        b = {"stages": [{"idle": 10, "kind": "plan"}], "version": 1}
        self.assertEqual(P.digest(a), P.digest(b))
        self.assertEqual(len(P.digest(a)), 64)
        self.assertNotEqual(P.digest(a), P.digest({"version": 1, "stages": [{"kind": "plan", "idle": 11}]}))


class FixedRulesTest(unittest.TestCase):
    def refused(self, name: str, value, words: str, settings=None):
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            found = P.rules(name, value, settings or {}, "x.yaml")
        self.assertEqual(len(found.problems), 1, found.problems)
        self.assertIn(words, found.problems[0])
        self.assertTrue(found.problems[0].startswith("x.yaml"), found.problems[0])
        return found

    def passes(self, name: str, value, settings=None):
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            found = P.rules(name, value, settings or {})
        self.assertEqual(found.problems, [], found.problems)
        return found

    def test_an_unknown_version(self):
        for v in (2, "1", None, True):
            self.refused("build", pipeline(stages("build"), version=v), "`version` must be 1")
        self.refused("build", {"stages": stages("build")}, "`version` must be 1, not missing")

    def test_an_unknown_stage_kind(self):
        self.refused("build", pipeline([*stages("build"), {"kind": "deploy"}]), "`stages[13].kind` is 'deploy'")
        self.refused("review", pipeline([*stages("review"), {"kind": "commit"}]), "the review pipeline's stage kinds")
        self.refused("build", pipeline([*stages("build"), {"concurrency": 1}]), "`stages[13].kind` is missing")

    def test_commit_before_verify_or_review(self):
        s = stages("build")
        kinds = [x["kind"] for x in s]
        commit = s[kinds.index("commit")]
        for before in ("verify", "review"):
            moved = [x for x in s if x["kind"] != "commit"]
            moved.insert([x["kind"] for x in moved].index(before), commit)
            found = self.passes_not(moved)
            self.assertTrue(any(f"`commit` comes before" in p and f"`{before}`" in p for p in found), found)

    def passes_not(self, stage_list):
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            found = P.rules("build", pipeline(stage_list), {})
        self.assertTrue(found.problems)
        return found.problems

    def test_no_verify_before_a_commit(self):
        self.refused("build", pipeline(without("build", "verify")), "no `verify` stage: the full gate must run before a commit")

    def test_dropping_a_required_stage(self):
        for kind in ("review", "commit", "record", "repair"):
            self.refused("build", pipeline(without("build", kind)), f"the stage `{kind}` is missing")
        self.refused("review", pipeline(without("review", "touched")), "the stage `touched` is missing")

    def test_a_stage_twice(self):
        s = stages("build")
        self.refused("build", pipeline([*s[:-1], s[4], s[-1]]), "the stage `build` is there twice")

    def test_a_writing_role_marked_read_only(self):
        for name, kind, role in (("build", "build", "builder"), ("build", "repair", "repairer"),
                                 ("build", "batch-repair", "batch-repairer"), ("build", "slice", "slicer"),
                                 ("build", "answers", "answers"), ("review", "fix", "fixer")):
            self.refused(name, pipeline(changed(name, kind, readOnly=True)), f"the role {role} writes: it can't be marked read-only")

    def test_a_read_only_role_given_write(self):
        for kind, role in (("review", "reviewer"), ("verify", "skeptic"), ("second-verify", "second-verifier"),
                           ("delta", "delta-reviewer")):
            self.refused("review", pipeline(changed("review", kind, readOnly=False)), f"the role {role} only reads")

    def test_a_stage_done_by_another_role_or_a_cli_stage_given_one(self):
        self.refused("build", pipeline(changed("build", "build", role="reviewer")), "done by the role builder, not 'reviewer'")
        self.refused("build", pipeline(changed("build", "verify", role="builder")), "the stage `verify` is the CLI's")
        stage = {k: v for k, v in stages("build")[4].items() if k != "role"}
        self.refused("build", pipeline([*stages("build")[:4], stage, *stages("build")[5:]]), "give its `role: builder`")

    def test_building_an_unaccepted_proposal(self):
        for kind in ("plan", "slice"):
            self.refused("build", pipeline(changed("build", kind, proposals="any")), "builds only accepted proposals")

    def test_a_role_not_mapped_to_a_runner_that_can_do_it(self):
        self.refused("build", pipeline(stages("build")), "the role builder can't run on the runner fake",
                     {"runners": {"roles": {"builder": {"runner": "fake"}}}})
        self.refused("review", pipeline(stages("review")), "mapped to the runner 'codex', which doesn't exist",
                     {"runners": {"roles": {"skeptic": {"runner": "codex"}}}})
        # A role the pipeline doesn't use is not this check's (`discipline check`'s runners section reports it).
        self.passes("review", pipeline(stages("review")), {"runners": {"roles": {"builder": {"runner": "fake"}}}})

    def test_what_a_copy_may_change(self):
        self.passes("build", pipeline(without("build", "answers")))
        self.passes("build", pipeline(without("build", "push")))
        self.passes("build", pipeline(without("build", "answers", "push")))
        s = stages("build")
        swapped = [s[0], s[2], s[1], *s[3:]]  # pending before slice: independent
        self.assertEqual([x["kind"] for x in swapped][1:3], ["pending", "slice"])
        self.passes("build", pipeline(swapped))
        self.passes("build", pipeline(changed("build", "build", concurrency=4, idle=2.5)))
        self.passes("review", pipeline(changed("review", "delta", maxDelta=0)))
        self.passes("build", pipeline(changed("build", "repair", repairs=0)))

    def test_reordering_dependent_stages_is_refused(self):
        s = stages("build")
        self.refused("build", pipeline([s[0], s[1], s[2], s[4], s[3], *s[5:]]), "`build` comes before `plan`")
        r = stages("review")
        self.refused("review", pipeline([r[0], r[2], r[1], *r[3:]]), "`verify` comes before `review`")


class TrickyInputTest(unittest.TestCase):
    def rules(self, name: str, text: str):
        value, lines = P.parse(text, "p.yaml")
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            return P.rules(name, value, {}, "p.yaml", lines)

    def default_text_with(self, name: str, old: str, new: str) -> str:
        text = P.default_file(name).read_text(encoding="utf-8")
        self.assertIn(old, text)
        return text.replace(old, new, 1)

    def test_comments_anywhere(self):
        text = self.default_text_with("review", "  - kind: touched\n", "  - kind: touched # the check\n    # inside\n")
        self.assertEqual(self.rules("review", text).problems, [])

    def test_an_unknown_key_is_a_warning(self):
        text = self.default_text_with("review", "    maxDelta: 2\n", "    maxDelta: 2\n    maxDeltas: 3\n")
        found = self.rules("review", text)
        self.assertEqual(found.problems, [])
        self.assertEqual(len(found.warnings), 1)
        self.assertIn("p.yaml:", found.warnings[0])
        self.assertIn("unknown keys maxDeltas", found.warnings[0])
        found = self.rules("review", "colour: blue\n" + P.default_file("review").read_text(encoding="utf-8"))
        self.assertIn("p.yaml:1: unknown keys colour", found.warnings[0])
        # A key starting with `_` is a comment.
        self.assertEqual(self.rules("review", "_note: x\n" + P.default_file("review").read_text(encoding="utf-8")).warnings, [])

    def test_a_wrong_type_names_the_line(self):
        for old, new, words in (("    maxDelta: 2\n", "    maxDelta: two\n", "`stages[6].maxDelta` (delta) must be a whole number"),
                                ("    maxUnits: 8\n", "    maxUnits: 0\n", "must be a whole number of at least 1, not 0"),
                                ("    readOnly: true\n", "    readOnly: 'true'\n", "must be true or false"),
                                ("    maxUnits: 8\n    concurrency: 1\n    idle: 10\n",
                                 "    maxUnits: 8\n    concurrency: 1\n    idle: .inf\n", "must be a positive number (minutes), not inf")):
            found = self.rules("review", self.default_text_with("review", old, new))
            self.assertEqual(len(found.problems), 1, found.problems)
            self.assertIn(words, found.problems[0])
            line = next(i for i, l in enumerate(self.default_text_with("review", old, new).splitlines(), 1)
                        if l == new.splitlines()[-1] or l == new.splitlines()[0])
            self.assertTrue(found.problems[0].startswith("p.yaml:"), found.problems[0])
            self.assertGreaterEqual(int(found.problems[0].split(":")[1]), line)

    def test_a_wrong_batch(self):
        text = self.default_text_with("build", "      tasks: 1\n", "      tasks: 1\n      lines: -4\n      size: 3\n")
        found = self.rules("build", text)
        self.assertEqual(len(found.problems), 1)
        self.assertIn("`stages[3].batch.lines` must be a whole number of at least 1, not -4", found.problems[0])
        self.assertIn("batch.size", found.warnings[0])

    def test_empty_or_malformed_stages(self):
        for text, words in (("version: 1\nstages: []\n", "`stages` is empty"),
                            ("version: 1\nstages:\n", "`stages` must be a list of stages, not null"),
                            ("version: 1\n", "`stages` must be a list of stages, not missing"),
                            ("version: 1\nstages: [plan]\n", "`stages[0]` must be a mapping"),
                            ("- a\n", "a pipeline is a mapping"),
                            ("", "a pipeline is a mapping")):
            found = self.rules("review", text)
            self.assertIn(words, found.problems[0], text)

    def test_outside_the_yaml_subset_is_a_pipeline_error_with_the_line(self):
        with self.assertRaises(P.PipelineError) as e:
            P.parse("version: 1\nstages:\n\t- kind: plan\n", "p.yaml")
        self.assertIn("p.yaml:3", str(e.exception))

    def test_an_unknown_pipeline_name(self):
        with self.assertRaises(P.PipelineError):
            P.rules("deploy", {}, {})


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.repo = Folder()

    def tearDown(self):
        self.repo.close()

    def test_missing_files_are_the_defaults_and_say_so(self):
        for name in P.NAMES:
            p = P.load(name, self.repo.root)
            self.assertTrue(p.default)
            self.assertIn("the plugin's default", p.where())
            self.assertIn(f".discipline/pipelines/{name}.yaml is missing", p.where())
            self.assertEqual(p.value, P.default_value(name))
        self.assertEqual(P.problems(self.repo.root), ([], []))

    def test_a_copy_that_isnt_utf8_is_one_problem_not_a_traceback(self):
        """Review findings records#1, gate#1 (run 1798687951658): an unreadable copy is reported naming the
        file, by `problems`, `pipelines show` and `pipelines diff`, the way `config._read` reports one."""
        path = self.repo.root / ".discipline/pipelines/build.yaml"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"version: 1\n# caf\xe9\nstages: []\n")
        with self.assertRaises(P.PipelineError) as e:
            P.load("build", self.repo.root)
        self.assertIn(".discipline/pipelines/build.yaml: unreadable:", str(e.exception))
        errs, warns = P.problems(self.repo.root)
        self.assertEqual(len(errs), 1, errs)
        self.assertTrue(errs[0].startswith(".discipline/pipelines/build.yaml: unreadable:"), errs)
        self.assertEqual(warns, [])
        for args in (("show", "build"), ("diff", "--default", "build")):
            r = self.repo.run(*args)
            self.assertEqual(r.returncode, 1, (args, r.stdout, r.stderr))
            self.assertIn("discipline pipelines: .discipline/pipelines/build.yaml: unreadable:", r.stderr, args)
            self.assertNotIn("Traceback", r.stderr, args)

    def test_init_then_load_round_trips_to_the_defaults_filled_from_the_settings(self):
        self.repo.write(".claude/review/project.yaml", SETTINGS)
        out: list[str] = []
        self.assertEqual(P.init(self.repo.root, show=out.append), 0)
        self.assertEqual(out, ["wrote .discipline/pipelines/build.yaml", "wrote .discipline/pipelines/review.yaml"])
        settings = yamlconf.loads(SETTINGS)
        for name in P.NAMES:
            p = P.load(name, self.repo.root)
            self.assertFalse(p.default)
            self.assertEqual(p.source, f".discipline/pipelines/{name}.yaml")
            self.assertEqual(p.value, P.default_value(name, settings))
            self.assertEqual(p.hash, P.digest(P.default_value(name, settings)))
            self.assertIn("# Each stage:", p.text)  # the comments travel
        self.assertEqual(P.problems(self.repo.root), ([], []))

    def test_init_keeps_an_existing_file(self):
        mine = "# mine\n" + P.default_file("build").read_text(encoding="utf-8")
        self.repo.write(".discipline/pipelines/build.yaml", mine)
        out: list[str] = []
        P.init(self.repo.root, show=out.append)
        self.assertEqual(self.repo.read(".discipline/pipelines/build.yaml"), mine)
        self.assertIn("kept .discipline/pipelines/build.yaml: it exists", out[0])
        self.assertEqual(out[1], "wrote .discipline/pipelines/review.yaml")

    def test_diff_against_the_default(self):
        self.assertEqual(P.diff("build", self.repo.root), "")  # no copy: the default is in effect
        P.init(self.repo.root, show=lambda _: None)
        self.assertEqual(P.diff("build", self.repo.root), "")
        text = self.repo.read(".discipline/pipelines/review.yaml").replace("maxDelta: 2", "maxDelta: 1")
        self.repo.write(".discipline/pipelines/review.yaml", text)
        d = P.diff("review", self.repo.root)
        self.assertIn("--- default/review.yaml\n+++ .discipline/pipelines/review.yaml\n", d)
        self.assertIn("\n-    maxDelta: 2\n+    maxDelta: 1\n", d)
        self.assertEqual(d.count("\n-"), 1)

    def test_check_warns_when_a_copy_no_longer_follows_the_build_settings(self):
        """cli#1 (assumed 2026-12-31, docs/assumptions/dag-runner.md): a copy written from the settings, then
        the settings changed: a warning per value that no longer agrees, naming `pipelines diff --default`."""
        self.repo.write(".claude/review/project.yaml", SETTINGS)
        P.init(self.repo.root, show=lambda _: None)
        self.assertEqual(P.problems(self.repo.root), ([], []))
        self.repo.write(".claude/review/project.yaml", SETTINGS.replace("concurrency: 2", "concurrency: 4")
                        .replace("tasks: 3", "tasks: 5"))
        errs, warns = P.problems(self.repo.root)
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 4, warns)  # concurrency in build, verify and repair; plan's batch.tasks
        self.assertTrue(all(w.startswith(".discipline/pipelines/build.yaml: ") for w in warns), warns)
        self.assertTrue(all("`discipline pipelines diff --default build`" in w for w in warns), warns)
        self.assertIn("the plan stage's batch.tasks is 3 but the settings' build.batch.tasks is 5", "\n".join(warns))
        self.assertIn("the build stage's concurrency is 2 but the settings' build.concurrency is 4", "\n".join(warns))
        # No settings for a value: nothing to follow, no warning.
        self.repo.write(".claude/review/project.yaml", "build: {}\n")
        self.assertEqual(P.problems(self.repo.root), ([], []))

    def test_drift_on_tricky_copies(self):
        s = yamlconf.loads(SETTINGS)
        self.assertEqual(P.drift("review", P.default_value("review"), s), [])
        self.assertEqual(P.drift("build", "not a mapping", s), [])
        self.assertEqual(P.drift("build", {"version": 1, "stages": "x"}, s), [])
        value = P.default_value("build", s)
        self.assertEqual(P.drift("build", value, s), [])
        plan = next(st for st in value["stages"] if st["kind"] == "plan")
        del plan["maxTasks"]
        plan["batch"]["tasks"] = True  # not the number 3, though True == 1 in Python
        warns = P.drift("build", value, s, "x.yaml")
        self.assertEqual(len(warns), 2, warns)
        self.assertIn("x.yaml: the plan stage's maxTasks is missing but the settings' build.maxTasks is 20", warns[0])
        self.assertIn("batch.tasks is true", warns[1])

    def test_check_reports_a_copy_that_breaks_a_rule(self):
        text = P.default_file("build").read_text(encoding="utf-8").replace("proposals: accepted", "proposals: all", 1)
        self.repo.write(".discipline/pipelines/build.yaml", text)
        errs, warns = P.problems(self.repo.root)
        self.assertEqual(len(errs), 1)
        self.assertTrue(errs[0].startswith(".discipline/pipelines/build.yaml:"), errs[0])
        self.repo.write(".discipline/pipelines/review.yaml", "version: 1\nstages:\n\t- x\n")
        errs, _ = P.problems(self.repo.root)
        self.assertEqual(len(errs), 2)
        self.assertIn(".discipline/pipelines/review.yaml:3", errs[1])


# Phase 2's build pipeline (dag-runner), as its hash: a project without a `delivery:` block must run exactly it
# (docs/proposals/node-worktrees-and-delivery.md §3.1).
PHASE_2_BUILD = "49419d29caf260b9c13e1d6a28f09574b2faba76c396627037247d91449e7bdd"
DELIVERY = ("delivery:\n  target: trunk\n  unit: proposal\n  via: pr\n  integrate: squash\n  queue: merge-queue\n"
            "  autoMerge: true\n")


class DeliveryTest(unittest.TestCase):
    """The deliver stage filled from the settings' `delivery:` (node-worktrees-and-delivery §3.1, task 01)."""

    def setUp(self):
        self.repo = Folder()

    def tearDown(self):
        self.repo.close()

    @staticmethod
    def deliver(value) -> dict:
        return next(s for s in value["stages"] if s["kind"] == "deliver")

    def test_no_delivery_block_is_phase_2s_pipeline_exactly(self):
        for settings in ({}, {"commits": {"granularity": "task"}}, {"delivery": None}, {"delivery": {}},
                         {"delivery": "pr"}):
            value = P.default_value("build", settings)
            self.assertEqual(P.digest(value), PHASE_2_BUILD, settings)
            self.assertEqual(self.deliver(value), {"kind": "deliver", "concurrency": 1, "idle": 10})
        self.assertEqual(P.default_text("build", {"delivery": {}}), P.default_file("build").read_text(encoding="utf-8"))

    def test_a_delivery_block_fills_the_stage(self):
        s = yamlconf.loads(DELIVERY)
        value = P.default_value("build", s)
        self.assertEqual(self.deliver(value), {"kind": "deliver", "concurrency": 1, "idle": 10, "target": "trunk",
                                               "unit": "proposal", "via": "pr", "integrate": "squash",
                                               "queue": "merge-queue", "autoMerge": True})
        self.assertNotEqual(P.digest(value), PHASE_2_BUILD)
        # Only the deliver stage changes, and the comments stay.
        others = [st for st in value["stages"] if st["kind"] != "deliver"]
        self.assertEqual(others, [st for st in P.default_value("build")["stages"] if st["kind"] != "deliver"])
        self.assertIn("# The run branch's commit delivered", P.default_text("build", s))
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            found = P.rules("build", value, {})
        self.assertEqual((found.problems, found.warnings), ([], []))
        # Only the keys given; a key the schema refuses leaves it out (the settings' check reports it).
        part = self.deliver(P.default_value("build", {"delivery": {"via": "pr", "unit": "branch", "target": "",
                                                                    "autoMerge": "yes", "other": 1}}))
        self.assertEqual(part, {"kind": "deliver", "concurrency": 1, "idle": 10, "via": "pr"})

    def test_the_fixed_rules_check_the_deliver_keys(self):
        with mock.patch.dict(os.environ, NO_FAKE, clear=True):
            for key, bad, words in (("via", "email", "merge or pr"), ("unit", "task", "run or proposal"),
                                    ("integrate", "ff", "merge or rebase or squash"),
                                    ("queue", True, "local or merge-queue"), ("autoMerge", "true", "true or false"),
                                    ("target", "  ", "a branch name")):
                found = P.rules("build", pipeline(changed("build", "deliver", **{key: bad})), {}, "x.yaml")
                self.assertEqual(len(found.problems), 1, (key, found.problems))
                self.assertIn(f".{key}` (deliver) must be {words}", found.problems[0])
            found = P.rules("build", pipeline(changed("build", "deliver", vai="pr")), {}, "x.yaml")
            self.assertEqual(found.problems, [])
            self.assertIn("the stage `deliver` has unknown keys vai", found.warnings[0])

    def test_a_copy_that_differs_from_the_delivery_settings_gets_the_drift_warning(self):
        self.repo.write(".claude/review/project.yaml", DELIVERY)
        P.init(self.repo.root, show=lambda _: None)
        self.assertEqual(P.problems(self.repo.root), ([], []))
        self.assertEqual(self.deliver(P.load("build", self.repo.root).value)["via"], "pr")
        self.repo.write(".claude/review/project.yaml", DELIVERY.replace("via: pr", "via: merge")
                        .replace("autoMerge: true", "autoMerge: false"))
        errs, warns = P.problems(self.repo.root)
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 2, warns)
        self.assertIn(".discipline/pipelines/build.yaml: the deliver stage's via is \"pr\" but the settings' "
                      "delivery.via is \"merge\"", warns[0])
        self.assertIn("the deliver stage's autoMerge is true but the settings' delivery.autoMerge is false", warns[1])
        self.assertTrue(all("`discipline pipelines diff --default build`" in w for w in warns), warns)
        # A key the copy lacks is missing; the block taken away entirely, nothing to follow.
        value = P.default_value("build")
        warns = P.drift("build", value, {"delivery": {"target": "trunk"}}, "x.yaml")
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("x.yaml: the deliver stage's target is missing but the settings' delivery.target is \"trunk\"",
                      warns[0])
        self.repo.write(".claude/review/project.yaml", "build: {}\n")
        self.assertEqual(P.problems(self.repo.root), ([], []))


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.repo = Folder()

    def tearDown(self):
        self.repo.close()

    def test_show_names_the_source(self):
        r = self.repo.run("show", "review")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("# review: the plugin's default (src/discipline/pipelines/review.yaml)", r.stdout)
        self.assertIn(f"# hash {P.digest(P.default_value('review'))}", r.stdout)
        self.assertIn("role: delta-reviewer", r.stdout)
        self.assertNotIn("# build:", r.stdout)
        self.assertEqual(self.repo.run("init").returncode, 0)
        r = self.repo.run("show")
        self.assertIn("# build: .discipline/pipelines/build.yaml\n", r.stdout)
        self.assertIn("# review: .discipline/pipelines/review.yaml\n", r.stdout)

    def test_show_a_broken_copy_fails_with_its_problem(self):
        text = P.default_file("review").read_text(encoding="utf-8").replace("version: 1", "version: 9")
        self.repo.write(".discipline/pipelines/review.yaml", text)
        r = self.repo.run("show", "review")
        self.assertEqual(r.returncode, 1)
        self.assertIn("PROBLEM  .discipline/pipelines/review.yaml:15: `version` must be 1, not 9", r.stdout)

    def test_init_and_diff_from_the_command_line(self):
        self.repo.write(".claude/review/project.yaml", SETTINGS)
        r = self.repo.run("init")
        self.assertEqual(r.stdout, "wrote .discipline/pipelines/build.yaml\nwrote .discipline/pipelines/review.yaml\n")
        self.assertIn("concurrency: 2", self.repo.read(".discipline/pipelines/build.yaml"))
        r = self.repo.run("init")
        self.assertEqual(r.stdout.count("kept"), 2)
        r = self.repo.run("diff", "--default")
        self.assertEqual(r.stdout, "build: .discipline/pipelines/build.yaml is the default\n"
                                   "review: .discipline/pipelines/review.yaml is the default\n")
        text = self.repo.read(".discipline/pipelines/build.yaml").replace("    idle: 10\n", "    idle: 30\n", 1)
        self.repo.write(".discipline/pipelines/build.yaml", text)
        r = self.repo.run("diff", "--default", "build")
        self.assertIn("-    idle: 10\n+    idle: 30\n", r.stdout)
        self.assertEqual(self.repo.run("diff").returncode, 2)  # --default is required

    def test_help_and_an_unknown_name(self):
        self.assertEqual(self.repo.run("--help").returncode, 0)
        r = self.repo.run("show", "deploy")
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid choice", r.stderr)


if __name__ == "__main__":
    unittest.main()
