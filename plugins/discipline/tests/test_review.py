"""Tests for the review bookkeeping and the lens, spec-rule, AI-eval and handover rules."""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import ai_evals, handover, review, spec_rules  # noqa: E402
from discipline import lenses as lens_profile  # noqa: E402
from test_team import clean_env  # noqa: E402
from test_prompt import command_of, input_of, plan_run, reviewed  # noqa: E402
from test_tasks import TaskRepo  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[1]


def write_ledger(pairs: dict) -> None:
    """Write {unit: {lens: hash or [hashes]}} as ledger rows."""
    rows = [{"unit": u, "lens": l, "hash": h, "at": i}
            for u, lenses in pairs.items() for l, hs in lenses.items()
            for i, h in enumerate([hs] if isinstance(hs, str) else hs)]
    review.LEDGER.write_text("".join(__import__("json").dumps(r) + "\n" for r in rows))


def write_trees(trees: dict) -> None:
    review.TREES.write_text("".join(__import__("json").dumps({"unit": u, "tree": t, "at": 0}) + "\n" for u, t in trees.items()))

# A fixed sample configuration, so these tests don't depend on any project's units.json.
SAMPLE = {
    "lenses": {"security": "s.md", "tests": "t.md", "architecture": "a.md"},
    "globalExclude": ["**/*.png"],
    "roots": ["src/"],
    "units": [
        {"id": "core", "include": ["src/core/**"], "lenses": ["security", "tests", "architecture"]},
        {"id": "web", "include": ["src/web/**"], "lenses": ["tests"]},
    ],
}


class GlobTest(unittest.TestCase):
    def test_single_star_stays_in_segment(self):
        self.assertTrue(review.matches("web/src/features/session.ts", ["web/src/features/*.ts"]))
        self.assertFalse(review.matches("web/src/features/time/x.ts", ["web/src/features/*.ts"]))

    def test_double_star_crosses_segments(self):
        self.assertTrue(review.matches("api/internal/auth/a/b.go", ["api/internal/auth/**"]))
        self.assertTrue(review.matches("web/node_modules/x/y.js", ["**/node_modules/**"]))
        self.assertTrue(review.matches("x.png", ["**/*.png"]))

    def test_literal_characters_are_escaped(self):
        self.assertFalse(review.matches("apiXcoverage", ["api.coverage"]))


class UnitTest(unittest.TestCase):
    # Synthetic units, so these tests don't depend on any repository's layout.
    SAMPLE_UNITS = [
        {"id": "core", "include": ["src/core/**"], "exclude": ["src/core/jobs/**"], "lenses": ["tests"]},
        {"id": "jobs", "include": ["src/core/jobs/**"], "lenses": ["tests"]},
        {"id": "infra", "include": ["deploy/**", ".gitlab-ci.yml", ".jscpd.json"], "lenses": ["security"]},
    ]

    def test_unit_of_respects_excludes(self):
        with mock.patch.dict(review.UNITS, {"units": self.SAMPLE_UNITS}):
            self.assertEqual(review.unit_of("src/core/service.go"), "core")
            self.assertEqual(review.unit_of("src/core/jobs/recurring.go"), "jobs")
            self.assertIsNone(review.unit_of("docs/SPEC.md"))

    def test_unit_of_keeps_leading_dots_of_dotfiles(self):
        # lstrip("./") would turn ".gitlab-ci.yml" into "gitlab-ci.yml" and miss the unit.
        with mock.patch.dict(review.UNITS, {"units": self.SAMPLE_UNITS}):
            self.assertEqual(review.unit_of("deploy/Caddyfile"), "infra")
            self.assertEqual(review.unit_of(".gitlab-ci.yml"), "infra")
            self.assertEqual(review.unit_of(".jscpd.json:3"), "infra")
            self.assertEqual(review.unit_of("./.gitlab-ci.yml"), "infra")
            self.assertEqual(review.unit_of("./deploy/Caddyfile:1"), "infra")



class StateTest(unittest.TestCase):
    PATHS = ("STATE", "HISTORY", "USAGE", "LEDGER", "RUN", "INDEX", "TREES", "RUNS")

    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = {k: getattr(review, k) for k in self.PATHS}
        review.STATE = self.tmp
        review.HISTORY, review.USAGE = self.tmp / "history.jsonl", self.tmp / "statusline.json"
        review.LEDGER, review.RUN, review.INDEX = self.tmp / "ledger.jsonl", self.tmp / "run.json", self.tmp / "snapshot.index"
        review.TREES, review.RUNS = self.tmp / "trees.jsonl", self.tmp / "runs.jsonl"
        self.units = mock.patch.object(review, "UNITS", SAMPLE)
        self.units.start()
        # `record` lists questions in docs/assumptions/: keep those in the temporary folder too.
        from discipline import assumptions, tasks  # noqa: PLC0415
        self.folders = [mock.patch.object(assumptions, "DIR", self.tmp / "assumptions"),
                        mock.patch.object(tasks, "DIR", self.tmp / "tasks")]
        for f in self.folders:
            f.start()

    def tearDown(self):
        for f in self.folders:
            f.stop()
        self.units.stop()
        for k, v in self.saved.items():
            setattr(review, k, v)

    def write_history(self, *rows):
        review.HISTORY.write_text("".join(__import__("json").dumps(r) + "\n" for r in rows))

    def test_latest_outcome_wins(self):
        a = {"unit": "u", "file": "f", "title": "A", "status": "open"}
        b = {"unit": "u", "file": "f", "title": "B", "status": "open"}
        self.write_history(a, b, {**a, "status": "fixed"})
        self.assertEqual([h["title"] for h in review.latest_open()], ["B"])

    def test_status_counts_use_the_same_latest_outcome_rule(self):
        a = {"unit": "u", "file": "f", "title": "A", "status": "open"}
        b = {"unit": "u", "file": "f", "title": "B", "status": "open"}
        self.write_history(a, b, {**a, "status": "fixed"}, {**b, "status": "rejected"}, {**b, "status": "open"})
        self.assertEqual({k: v["status"] for k, v in review.latest_outcomes().items()},
                         {("u", "f", "A"): "fixed", ("u", "f", "B"): "open"})
        out = io.StringIO()
        with redirect_stdout(out):
            review.cmd_status(argparse.Namespace())
        self.assertIn("{'fixed': 1, 'rejected': 0, 'open': 1, 'question': 0, 'answered': 0}", out.getvalue())
        self.assertEqual([h["title"] for h in review.latest_open()], ["B"])

    def test_assumed_outcomes_are_counted_and_in_the_evidence(self):
        a = {"unit": "u", "lens": "behaviour", "severity": "low", "file": "src/core/a", "title": "Page size?", "status": "assumed",
             "scenario": "spec silent", "fix": "50", "options": ["50", "100"], "at": 1}
        self.write_history(a, {**a, "title": "Fixed one", "status": "fixed", "at": 2})
        with mock.patch.object(review, "all_hashes", return_value={"core": {"security": "x", "tests": "x", "architecture": "x"},
                                                                     "web": {"tests": "x"}}), \
                mock.patch.object(review, "repo_files", return_value=[]):
            out = io.StringIO()
            with redirect_stdout(out):
                review.cmd_status(argparse.Namespace())
            report = review.evidence()
        self.assertIn("built on an assumption: 1", out.getvalue())
        self.assertIn("### Built on an assumption (to be confirmed in docs/assumptions/): 1 (1 low)", report)
        self.assertIn("**Page size?**", report)

    def test_an_open_question_is_carried_with_what_is_needed_to_build_it(self):
        # Defect or question is a finding's `type`, its `kind` the reviewer's slug
        # (docs/decisions/2026-12-08-a-finding-s-kind-is-a-slug-defect-or-question-moves-to-type.md).
        import json
        q = {"unit": "u", "lens": "behaviour", "severity": "low", "file": "f", "line": 2, "title": "Page size?", "status": "open",
             "reason": "not built yet: fixer failed", "scenario": "spec silent", "fix": "50", "options": ["50", "100"],
             "type": "question", "kind": "unwritten-default", "blocking": False, "confirmed": True}
        src = self.tmp / "outcomes.json"
        src.write_text(json.dumps([q, {**q, "title": "A defect", "type": "defect", "kind": "Missing Test", "options": None}]))
        with redirect_stdout(io.StringIO()) as out:
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertNotIn("listed", out.getvalue())  # nothing built yet, nothing to confirm yet
        rows = {r["title"]: r for r in review.carried()}
        self.assertEqual({k: rows["Page size?"][k] for k in ("type", "kind", "options", "blocking", "confirmed", "fix")},
                         {"type": "question", "kind": "unwritten-default", "options": ["50", "100"], "blocking": False,
                          "confirmed": True, "fix": "50"})
        self.assertNotIn("type", rows["A defect"])
        self.assertEqual(rows["A defect"]["kind"], "missing-test")  # a defect keeps its kind, as a slug
        self.assertEqual(review.open_questions(), [])  # not a question waiting for people

    def test_an_open_question_recorded_before_type_existed_is_still_carried_as_one(self):
        """Old history marked an open question with `kind: "question"`; it stays a question, of unknown kind."""
        import json
        q = {"unit": "u", "lens": "behaviour", "severity": "low", "file": "f", "line": 2, "title": "Page size?", "status": "open",
             "reason": "not built yet: fixer failed", "scenario": "spec silent", "fix": "50", "options": ["50", "100"],
             "kind": "question", "blocking": False, "confirmed": True, "at": 1}
        self.write_history(q, {**q, "title": "A defect", "kind": None, "options": None, "at": 2})
        rows = {r["title"]: r for r in review.carried()}
        self.assertEqual({k: rows["Page size?"][k] for k in ("type", "options", "blocking", "confirmed", "fix")},
                         {"type": "question", "options": ["50", "100"], "blocking": False, "confirmed": True, "fix": "50"})
        self.assertNotIn("kind", rows["Page size?"])
        self.assertEqual(set(rows["A defect"]) & {"type", "kind"}, set())
        self.assertEqual([review.finding_kind(h) for h in review.history()], ["unknown", "unknown"])
        # Recorded again (an old outcomes file), the old marker becomes the new form.
        src = self.tmp / "old.json"
        src.write_text(json.dumps([{**q, "title": "Again"}]))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        again = next(h for h in review.history() if h["title"] == "Again")
        self.assertEqual((again["type"], again["kind"]), ("question", None))

    def test_record_lists_for_people_before_writing_the_history(self):
        import json
        from discipline import assumptions  # noqa: PLC0415
        src = self.tmp / "outcomes.json"
        src.write_text(json.dumps([{"unit": "u", "lens": "behaviour", "file": "f", "title": "Q?", "status": "assumed",
                                    "scenario": "s", "fix": "a", "options": ["a", "b"]}]))
        with mock.patch.object(assumptions, "from_review", side_effect=OSError("disk full")), self.assertRaises(OSError):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual(review.history(), [])  # nothing half recorded: running record again is safe
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual([h["status"] for h in review.history()], ["assumed"])

    def test_quota_unknown_never_blocks(self):
        self.assertEqual(review.quota(80)["ok"], True)
        self.assertEqual(review.quota(80)["known"], False)

    def test_quota_without_limits_never_blocks(self):
        import json, time
        review.USAGE.write_text(json.dumps({"captured_at": int(time.time()),
                                            "rate_limits": {"seven_day": {"used_percentage": 99}, "five_hour": {"used_percentage": 99}}}))
        self.assertTrue(review.quota()["ok"])
        self.assertEqual(review.quota()["week"], 99)

    def test_quota_threshold(self):
        import json, time
        snap = {"captured_at": int(time.time()), "rate_limits": {"seven_day": {"used_percentage": 80}}}
        review.USAGE.write_text(json.dumps(snap))
        self.assertFalse(review.quota(80)["ok"])
        self.assertTrue(review.quota(81)["ok"])
        self.assertEqual(review.quota(80)["week"], 80)

    def test_quota_malformed_snapshot_never_blocks(self):
        for body in ("", '{"captured_', "[]", '{"captured_at": "x"}', '{"rate_limits": []}'):
            review.USAGE.write_text(body)
            q = review.quota(80)
            self.assertEqual((q["ok"], q["known"]), (True, False), body)
        review.USAGE.write_text('{"captured_at": null, "rate_limits": {"seven_day": {"used_percentage": 90}}}')
        self.assertEqual((review.quota(80)["ok"], review.quota(80)["week"]), (False, 90))
        review.USAGE.write_text('{"rate_limits": {"seven_day": {"used_percentage": "90"}}}')
        self.assertEqual((review.quota(80)["ok"], review.quota(80)["known"]), (True, False))

    def test_quota_five_hour_limit_only_when_asked(self):
        import json, time
        snap = {"captured_at": int(time.time()),
                "rate_limits": {"seven_day": {"used_percentage": 10}, "five_hour": {"used_percentage": 95}}}
        review.USAGE.write_text(json.dumps(snap))
        self.assertTrue(review.quota(80)["ok"])
        self.assertFalse(review.quota(80, 90)["ok"])
        self.assertTrue(review.quota(80, 96)["ok"])
        self.assertEqual(review.quota(80, 90)["five_hour"], 95)
        snap["rate_limits"] = {"seven_day": {"used_percentage": 10}}  # no 5-hour figure: never blocks
        review.USAGE.write_text(json.dumps(snap))
        self.assertTrue(review.quota(80, 1)["ok"])

    def test_show_lists_open_and_rejected_and_only_recent_fixed(self):
        unit = {"id": "u", "include": ["src/**"], "lenses": ["tests"]}
        rows = [{"unit": "u", "file": "src/a", "title": f"fixed {i}", "status": "fixed"} for i in range(25)]
        rows += [{"unit": "u", "file": "src/a", "title": "kept out", "status": "rejected", "reason": "by design"},
                 {"unit": "u", "file": "src/a", "title": "pending", "status": "open"},
                 {"unit": "u", "file": "src/a", "title": "fixed 0", "status": "open"},  # reopened: latest wins
                 {"unit": "other", "file": "elsewhere", "title": "not ours", "status": "open"}]
        self.write_history(*rows)
        out = io.StringIO()
        with mock.patch.dict(review.UNITS, {"units": [unit]}), \
                mock.patch.object(review, "repo_files", return_value=[]), redirect_stdout(out):
            review.cmd_show(argparse.Namespace(unit="u"))
        text = out.getvalue()
        self.assertIn("kept out — by design", text)
        self.assertIn("[open] (None) src/a: pending", text)
        self.assertIn("[open] (None) src/a: fixed 0", text)
        self.assertIn("(4 older fixed findings not listed)", text)  # 24 fixed, 20 shown
        self.assertNotIn("fixed 4\n", text)
        self.assertIn("fixed 5\n", text)
        self.assertNotIn("not ours", text)

    def test_questions_are_listed_answered_and_never_carried_to_the_fixer(self):
        import json
        src = self.tmp / "outcomes.json"
        q = {"unit": "u", "lens": "behaviour", "severity": "medium", "file": "src/a", "line": 4, "title": "lockout limit?",
             "status": "question", "scenario": "spec is silent", "fix": "keep 5", "options": ["5", "10"]}
        src.write_text(json.dumps([q, {**q, "title": "rounding?"}]))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual([r["title"] for r in review.open_questions()], ["lockout limit?", "rounding?"])
        self.assertEqual(review.carried(), [])
        out = io.StringIO()
        with redirect_stdout(out):
            review.cmd_questions(argparse.Namespace())
        self.assertIn("1. [u] lockout limit? (src/a:4)", out.getvalue())
        self.assertIn("- option: 10", out.getvalue())
        with redirect_stdout(io.StringIO()):
            review.cmd_answer(argparse.Namespace(n=2, reason="half-up; SPEC 3.2, DECISIONS 2026-11-05"))
        self.assertEqual([r["title"] for r in review.open_questions()], ["lockout limit?"])
        answered = review.latest_outcomes()[("u", "src/a", "rounding?")]
        self.assertEqual((answered["status"], answered["options"]), ("answered", ["5", "10"]))
        with self.assertRaises(SystemExit):
            review.cmd_answer(argparse.Namespace(n=5, reason="x"))
        with self.assertRaises(SystemExit):
            review.cmd_answer(argparse.Namespace(n=1, reason="  "))

    def test_record_rejects_unknown_status(self):
        import json
        src = self.tmp / "outcomes.json"
        src.write_text(json.dumps([{"unit": "u", "file": "f", "title": "T", "status": "maybe"}]))
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))

    def test_carried_only_actionable_rows_and_confirmed_flag(self):
        base = {"unit": "u", "lens": "tests", "severity": "low", "file": "f", "line": 3, "status": "open",
                "scenario": "s", "fix": "x", "reason": "r", "run": 1}
        self.write_history(
            {**base, "title": "deferred", "confirmed": True},
            {**base, "title": "unverified", "confirmed": False},
            {**base, "title": "legacy"},  # written before the flag existed
            {**base, "title": "no scenario", "scenario": None, "confirmed": True},
        )
        rows = {r["title"]: r for r in review.carried()}
        self.assertEqual(set(rows), {"deferred", "unverified", "legacy"})
        self.assertEqual({t: r["confirmed"] for t, r in rows.items()},
                         {"deferred": True, "unverified": False, "legacy": False})
        self.assertEqual(set(rows["deferred"]), set(review.CARRY_KEYS))
        self.assertNotIn("reason", rows["deferred"])

    def test_record_keeps_confirmed_flag(self):
        import json
        src = self.tmp / "outcomes.json"
        src.write_text(json.dumps([{"unit": "u", "file": "f", "title": "T", "status": "open",
                                    "scenario": "s", "fix": "x", "confirmed": True}]))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual([r["confirmed"] for r in review.carried()], [True])

    def test_plan_emits_open_and_quota(self):
        import json
        self.write_history({"unit": "u", "lens": "tests", "severity": "low", "file": "f", "line": 1, "title": "T",
                            "status": "open", "scenario": "s", "fix": "x", "confirmed": True, "reason": "r"})
        args = argparse.Namespace(unit=None, lens=None, max_units=1, stop_at=101)
        out = io.StringIO()
        with mock.patch.object(review, "snapshot_tree", return_value="tree"), redirect_stdout(out):
            review.cmd_plan(args)
        plan = json.loads(out.getvalue())
        self.assertEqual(plan["open"], [{"unit": "u", "lens": "tests", "severity": "low", "file": "f", "line": 1,
                                         "title": "T", "scenario": "s", "fix": "x", "confirmed": True}])
        self.assertEqual((plan["quota"]["ok"], plan["quota"]["known"]), (True, False))
        self.assertLessEqual(len(plan["selected"]), 1)
        self.assertEqual(json.loads(review.RUN.read_text())["tree"], "tree")

    @staticmethod
    def project_from(path):
        """The project settings read from the file `path` (as the plan reads .claude/review/project.json)."""
        load = review.config.load
        return mock.patch.object(review.config, "load", lambda name, root=None, default=review.config.MISSING, validate=True:
                                 review.config.load_file(name, path) if name == "project" else load(name, root, default, validate))

    def test_plan_sends_the_affected_gate_as_the_cli_reads_it(self):
        """Regression: the review plan sent `affectedGate` raw, so a backticked placeholder counted as set for
        the fixer but unset for the CLI and the build plan; it now goes through `gate.affected_gate_value`."""
        import json
        args = argparse.Namespace(unit=None, lens=None, max_units=1, stop_at=101)
        for value, sent in (("`<the affected checks>`", ""), ("` pytest --testmon `", "pytest --testmon"),
                            (3, ""), ("go test {files}", "go test {files}")):
            path = self.tmp / "project.json"
            path.write_text(json.dumps({"fixGate": "make lint", "affectedGate": value}))
            out = io.StringIO()
            with self.project_from(path), \
                    mock.patch.object(review, "snapshot_tree", return_value="tree"), redirect_stdout(out):
                review.cmd_plan(args)
            project = json.loads(out.getvalue())["project"]
            self.assertEqual((project["affectedGate"], project["fixGate"]), (sent, "make lint"), value)
        path.write_text(json.dumps({"fixGate": "make lint"}))
        out = io.StringIO()
        with self.project_from(path), \
                mock.patch.object(review, "snapshot_tree", return_value="tree"), redirect_stdout(out):
            review.cmd_plan(args)
        self.assertNotIn("affectedGate", json.loads(out.getvalue())["project"], "an absent key stays absent")

    def test_plans_in_progress_keeps_unfinished_recent_runs_once_each(self):
        now = review.now_ms()
        old = now - review.ACTIVE_FOR_MS - 1
        live = {"started": now - 5, "selected": [{"unit": "a"}], "project": {"name": "p"}, "tree": "t", "hashes": {}}
        run = {"started": now - 1, "selected": [{"unit": "b"}], "otherRuns": [
            live, {**live, "started": now - 1}, {"started": now - 2, "finished": now}, {"started": old},
            {"started": True}, {"started": "x"}, "junk", {**live}]}
        self.assertEqual(review.plans_in_progress(run), [
            {"started": now - 1, "selected": [{"unit": "b"}]},
            {"started": now - 5, "selected": [{"unit": "a"}], "project": {"name": "p"}}])
        self.assertEqual(review.plans_in_progress({**run, "finished": now})[0]["started"], now - 5)
        for nothing in (None, [], {}, {"started": old}, {"started": now, "finished": now, "otherRuns": "x"}):
            self.assertEqual(review.plans_in_progress(nothing), [], nothing)

    def test_a_plan_stopped_at_the_usage_limit_holds_no_units(self):
        import json
        import time
        review.USAGE.write_text(json.dumps({"captured_at": int(time.time()),
                                            "rate_limits": {"seven_day": {"used_percentage": 90}}}))

        def plan(stop_at: float) -> None:
            review.cmd_plan(argparse.Namespace(unit=None, lens=None, max_units=4, stop_at=stop_at))

        with mock.patch.object(review, "snapshot_tree", return_value="tree"), redirect_stdout(io.StringIO()):
            plan(101)
            self.assertTrue(review.active_units())  # a running review keeps builders off its units
            plan(80)  # the workflow stops right after this plan: it never reaches `mark`
        self.assertEqual(review.active_units(), [])
        self.assertTrue(json.loads(review.RUN.read_text())["finished"])

    def mark(self, no_advance: bool) -> dict:
        import json
        uid = review.UNITS["units"][0]["id"]
        lens = review.UNITS["units"][0]["lenses"][0]
        review.save(review.RUN, {"tree": "t", "hashes": {uid: {lens: "old"}}, "selected": []})
        write_ledger({uid: {lens: "old"}})
        with mock.patch.object(review, "all_hashes", return_value={uid: {lens: "new"}}), \
                mock.patch.object(review, "repo_files", return_value=[]), \
                mock.patch.object(review, "snapshot_tree", return_value="tree-after"), redirect_stdout(io.StringIO()):
            review.cmd_mark(argparse.Namespace(pairs=[], no_advance=no_advance))
        return review.reviewed()[uid][lens][-1]

    def test_mark_records_tree_of_fully_current_units(self):
        import json
        u = next(u for u in review.UNITS["units"] if len(u["lenses"]) >= 2)
        review.save(review.RUN, {"tree": "t", "hashes": {}, "selected": []})
        pairs = [f"{u['id']}:{l}" for l in u["lenses"]]
        with mock.patch.object(review, "all_hashes", return_value={u["id"]: {l: "h" for l in u["lenses"]}}), \
                mock.patch.object(review, "repo_files", return_value=[]), \
                mock.patch.object(review, "snapshot_tree", return_value="T1"), redirect_stdout(io.StringIO()):
            review.cmd_mark(argparse.Namespace(pairs=pairs[:1], no_advance=True))
            self.assertNotIn(u["id"], review.latest_trees())  # partially current: no tree
            review.cmd_mark(argparse.Namespace(pairs=pairs, no_advance=True))
        self.assertEqual(review.latest_trees()[u["id"]], "T1")

    def test_plan_offers_diff_review_only_when_every_pending_lens_was_reviewed(self):
        import json
        u = next(u for u in review.UNITS["units"] if len(u["lenses"]) >= 2)
        write_trees({u["id"]: "T0"})
        args = argparse.Namespace(unit=[u["id"]], lens=None, max_units=1, stop_at=101)

        def plan(ledger):
            write_ledger(ledger)
            out = io.StringIO()
            with mock.patch.object(review, "snapshot_tree", return_value="T1"), \
                    mock.patch.object(review, "tree_exists", return_value=True), \
                    mock.patch.object(review, "changed_files", return_value=[]), redirect_stdout(out):
                review.cmd_plan(args)
            return json.loads(out.getvalue())["selected"][0]

        self.assertEqual(plan({u["id"]: {l: "stale" for l in u["lenses"]}}).get("since"), "T0")
        self.assertNotIn("since", plan({u["id"]: {u["lenses"][0]: "stale"}}))

    def test_plan_diffs_a_widened_unit_against_its_base_without_the_files_it_took_in(self):
        # Regression (build loop, 2026-12-30): a file added to a unit after a snapshot that already held it
        # was unchanged since the unit's base, so its diff review saw nothing and marked it unread.
        import json
        u = next(u for u in review.UNITS["units"] if len(u["lenses"]) >= 2)
        write_trees({u["id"]: "T0"})
        write_ledger({u["id"]: {l: "stale" for l in u["lenses"]}})
        out = io.StringIO()
        with mock.patch.object(review, "snapshot_tree", return_value="T1"), \
                mock.patch.object(review, "tree_exists", return_value=True), \
                mock.patch.object(review, "newly_covered", return_value=["lib/new.py"]) as covered, \
                mock.patch.object(review, "differing", return_value=[]), \
                mock.patch.object(review, "tree_without", return_value="T0-lib") as without, \
                mock.patch.object(review, "pin_trees") as pin, \
                mock.patch.object(review, "changed_files", return_value=["lib/new.py"]) as changed, redirect_stdout(out):
            review.cmd_plan(argparse.Namespace(unit=[u["id"]], lens=None, max_units=1, stop_at=101))
        picked = json.loads(out.getvalue())["selected"][0]
        covered.assert_called_once()
        without.assert_called_once_with("T0", ["lib/new.py"])
        pin.assert_called_once_with({"T0-lib"})
        self.assertEqual((picked["since"], picked["newlyCovered"]), ("T0-lib", ["lib/new.py"]))
        self.assertEqual(changed.call_args_list[0].args[0], "T0-lib")
        self.assertNotIn("newlyCoveredChanged", picked)

    def test_plan_names_the_taken_in_files_that_were_also_edited(self):
        # Regression (delta1#1): a taken-in file edited since the base must stay a change of the unit.
        import json
        u = next(u for u in review.UNITS["units"] if len(u["lenses"]) >= 2)
        write_trees({u["id"]: "T0"})
        write_ledger({u["id"]: {l: "stale" for l in u["lenses"]}})
        out = io.StringIO()
        with mock.patch.object(review, "snapshot_tree", return_value="T1"), \
                mock.patch.object(review, "tree_exists", return_value=True), \
                mock.patch.object(review, "newly_covered", return_value=["lib/new.py", "lib/old.py"]), \
                mock.patch.object(review, "differing", return_value=["lib/new.py"]) as differing, \
                mock.patch.object(review, "tree_without", return_value="T0-lib"), \
                mock.patch.object(review, "pin_trees"), \
                mock.patch.object(review, "changed_files", return_value=["lib/new.py", "lib/old.py"]), redirect_stdout(out):
            review.cmd_plan(argparse.Namespace(unit=[u["id"]], lens=None, max_units=1, stop_at=101))
        picked = json.loads(out.getvalue())["selected"][0]
        differing.assert_called_once_with("T0", "T1", ["lib/new.py", "lib/old.py"])
        self.assertEqual((picked["newlyCovered"], picked["newlyCoveredChanged"]),
                         (["lib/new.py", "lib/old.py"], ["lib/new.py"]))

    def test_requeue_makes_reviewed_pairs_due_again_in_full(self):
        import json
        write_ledger({"core": {"security": "h", "tests": "h"}})
        write_trees({"core": "T0"})
        hashes = {"core": {"security": "h", "tests": "h", "architecture": "h"}, "web": {"tests": "h"}}
        with mock.patch.object(review, "all_hashes", return_value=hashes), \
                mock.patch.object(review, "repo_files", return_value=[]), redirect_stdout(io.StringIO()) as out:
            review.cmd_requeue(argparse.Namespace(lens=["security", "architecture"], unit=None, reason="checklist now covers X"))
        self.assertIn("requeued 1 pairs", out.getvalue())  # architecture was never reviewed: nothing to undo
        ledger = review.reviewed()
        self.assertEqual(ledger["core"], {"security": [], "tests": ["h"]})
        self.assertEqual(review.pair_state("core", "security", "h", ledger, review.baselined()), "stale")
        self.assertEqual(review.pair_state("core", "tests", "h", ledger, review.baselined()), "ok")
        self.assertEqual(review.pair_state("core", "architecture", "h", ledger, review.baselined()), "never")
        out = io.StringIO()
        with mock.patch.object(review, "all_hashes", return_value=hashes), \
                mock.patch.object(review, "repo_files", return_value=[]), \
                mock.patch.object(review, "snapshot_tree", return_value="T1"), \
                mock.patch.object(review, "tree_exists", return_value=True), redirect_stdout(out):
            review.cmd_plan(argparse.Namespace(unit=["core"], lens=["security"], max_units=1, stop_at=101))
        picked = json.loads(out.getvalue())["selected"][0]
        self.assertEqual((picked["lenses"], picked["reason"]), (["security"], "changed"))
        self.assertNotIn("since", picked)  # a requeued pair is reviewed in full, not as a diff
        rows = [json.loads(l) for l in review.LEDGER.read_text().splitlines()]
        rows.append({"unit": "core", "lens": "security", "hash": "h", "at": rows[-1]["at"] + 1})
        review.LEDGER.write_text("".join(json.dumps(r) + "\n" for r in rows))
        self.assertEqual(review.reviewed()["core"]["security"], ["h"])  # reviewed again: current

    def test_requeue_refuses_unknown_lenses_and_units(self):
        for args in ({"lens": ["speed"], "unit": None}, {"lens": ["tests"], "unit": ["nope"]}):
            with self.assertRaises(SystemExit, msg=repr(args)):
                review.cmd_requeue(argparse.Namespace(reason="r", **args))

    def test_branches_merged_by_union_combine_their_reviews(self):
        """Two branches each reviewed the unit at different content; git's union merge concatenates their
        rows in any order. Each content counts as reviewed, and the latest tree wins by time."""
        import json
        branch_a = [{"unit": "core", "lens": "tests", "hash": "A", "at": 200}]
        branch_b = [{"unit": "core", "lens": "tests", "hash": "B", "at": 100}]
        review.LEDGER.write_text("".join(json.dumps(r) + "\n" for r in branch_a + branch_b))
        self.assertEqual(review.reviewed()["core"]["tests"], ["B", "A"])  # time order, not file order
        review.TREES.write_text(json.dumps({"unit": "core", "tree": "TA", "at": 200}) + "\n"
                                + json.dumps({"unit": "core", "tree": "TB", "at": 100}) + "\n")
        self.assertEqual(review.latest_trees(), {"core": "TA"})
        with mock.patch.object(review, "all_hashes", return_value={"core": {"security": "x", "tests": "B", "architecture": "x"},
                                                                     "web": {"tests": "x"}}), \
                mock.patch.object(review, "repo_files", return_value=[]), redirect_stdout(io.StringIO()) as out:
            review.cmd_status(argparse.Namespace())
        core = next(l for l in out.getvalue().splitlines() if l.startswith("core"))
        self.assertEqual(core.split()[1:], ["never", "ok", "never"])

    def test_history_latest_outcome_follows_time_not_file_order(self):
        import json
        later = {"unit": "u", "file": "f", "title": "T", "status": "fixed", "at": 300}
        earlier = {"unit": "u", "file": "f", "title": "T", "status": "open", "at": 100}
        review.HISTORY.write_text(json.dumps(later) + "\n" + json.dumps(earlier) + "\n")  # union merge order
        self.assertEqual(review.latest_outcomes()[("u", "f", "T")]["status"], "fixed")

    def test_a_kind_is_always_a_short_kebab_case_slug_or_nothing(self):
        slug = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
        tricky = ["missing-test", "Missing Test", "  n+1 query  ", "UNVALIDATED_input", "--x--", "a--b", "ü-umlaut",
                  "", "   ", "---", "日本語", "x" * 100, "a-" * 30, "tab\tand\nnewline", "SQL-injection!", "e9: logged as error"]
        rng = __import__("random").Random(7)
        alphabet = "aZ09 -_.:/!\t\nüß+"
        tricky += ["".join(rng.choice(alphabet) for _ in range(rng.randint(0, 60))) for _ in range(500)]
        for value in tricky:
            out = review.slug(value)
            if out is None:
                continue
            self.assertRegex(out, slug, repr(value))
            self.assertLessEqual(len(out), review.KIND_MAX, repr(value))
            self.assertEqual(review.slug(out), out, repr(value))  # idempotent: a slug read back is the same slug
        self.assertEqual(review.slug("Missing Test"), "missing-test")
        self.assertEqual(review.slug("a-" * 30), ("a-" * 20).rstrip("-"))  # cut, never ending in a hyphen
        for nothing in ("", "---", "日本語", None, 3, ["x"]):
            self.assertIsNone(review.slug(nothing), repr(nothing))

    def test_kinds_round_trip_through_the_history_and_rows_without_one_read_as_unknown(self):
        import json
        base = {"unit": "core", "lens": "tests", "file": "src/core/a.py", "status": "fixed"}
        src = self.tmp / "o.json"
        src.write_text(json.dumps([{**base, "title": "A", "kind": "missing-test"}, {**base, "title": "B", "kind": "N+1 Query"},
                                   {**base, "title": "C"}, {**base, "title": "D", "kind": "!!"}]))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        written = [json.loads(line) for line in review.HISTORY.read_text().splitlines()]
        self.assertEqual([(r["kind"], r["type"]) for r in written],
                         [("missing-test", "defect"), ("n-1-query", "defect"), (None, "defect"), (None, "defect")])
        self.assertEqual([review.finding_kind(h) for h in review.history()], ["missing-test", "n-1-query", "unknown", "unknown"])
        # Old history, recorded before kinds existed, stays readable: every row of unknown kind.
        self.write_history({**base, "title": "Old", "at": 1}, {**base, "title": "Older", "status": "open", "at": 2})
        self.assertEqual([review.finding_kind(h) for h in review.history()], ["unknown", "unknown"])
        with self.assertRaises(SystemExit):
            src.write_text(json.dumps([{**base, "title": "E", "type": "nit"}]))
            review.cmd_record(argparse.Namespace(file=str(src)))

    def test_show_names_each_earlier_finding_s_kind_so_reviewers_reuse_it(self):
        self.write_history({"unit": "core", "lens": "tests", "file": "src/core/a.py", "line": 3, "title": "No test for refunds",
                            "status": "fixed", "kind": "missing-test", "at": 1},
                           {"unit": "core", "lens": "security", "file": "src/core/b.py", "title": "Old finding", "status": "rejected", "at": 2})
        with mock.patch.object(review, "repo_files", return_value=[]), redirect_stdout(io.StringIO()) as out:
            review.cmd_show(argparse.Namespace(unit="core"))
        self.assertIn("- [fixed] (tests/missing-test) src/core/a.py:3 No test for refunds", out.getvalue())
        self.assertIn("- [rejected] (security) src/core/b.py: Old finding", out.getvalue())

    def plan_run(self, started: int, units=("core", "web")) -> None:
        review.save(review.RUN, {"tree": "t", "hashes": {}, "started": started,
                                 "selected": [{"unit": u, "lenses": ["tests"], "reason": "changed"} for u in units]})

    def test_record_logs_the_planned_run_once(self):
        import json
        started = review.now_ms() - 60_000
        self.plan_run(started)
        src = self.tmp / "o.json"
        flake = {"lens": "tests", "unit": "core", "file": "src/core/a.py", "title": "T"}
        src.write_text(json.dumps({"outcomes": [{"unit": "core", "file": "src/core/a.py", "title": "T", "status": "fixed",
                                                 "kind": "missing-test"}],
                                   "run": {"agents": 9, "repairs": 1, "flakes": [flake]}}))
        with redirect_stdout(io.StringIO()) as out:
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertIn("recorded 1", out.getvalue())
        [run] = review.runs()
        self.assertEqual({k: run[k] for k in ("loop", "started", "agents", "units", "repairs", "flakes")},
                         {"loop": "review", "started": started, "agents": 9, "units": ["core", "web"], "repairs": 1, "flakes": [flake]})
        self.assertTrue(run["run"].startswith("review-") and run["run"].endswith("Z"), run["run"])
        self.assertGreaterEqual(run["finished"], started)
        self.assertEqual(review.history()[0]["kind"], "missing-test")
        # Recording again (a retried record step) adds the outcomes again but never the run.
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual(len(review.RUNS.read_text().splitlines()), 1)
        # A list of outcomes (the format before run info existed) still logs a run, with nothing counted.
        self.plan_run(started + 1000, units=("web",))
        src.write_text(json.dumps([{"unit": "web", "file": "src/web/x", "title": "U", "status": "open"}]))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        later = review.runs()[-1]
        self.assertEqual((later["units"], later["agents"], later["repairs"], later["flakes"]), (["web"], None, None, []))

    def test_record_after_a_run_that_ended_at_the_plan_logs_no_run(self):
        # SPEC §6: a review run that ends before its Record step is not logged, even by a later hand-run
        # `record`.
        import json
        import time
        src = self.tmp / "o.json"
        src.write_text(json.dumps([{"unit": "core", "file": "f", "title": "T", "status": "fixed"}]))
        review.USAGE.write_text(json.dumps({"captured_at": int(time.time()),
                                            "rate_limits": {"seven_day": {"used_percentage": 90}}}))
        with mock.patch.object(review, "snapshot_tree", return_value="tree"), redirect_stdout(io.StringIO()):
            review.cmd_plan(argparse.Namespace(unit=None, lens=None, max_units=4, stop_at=80))  # usage guard
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertFalse(review.RUNS.exists())
        # Nothing to review (no unit selected, no open finding): the workflow returns before Record.
        review.USAGE.unlink()
        with mock.patch.object(review, "snapshot_tree", return_value="tree"), \
                mock.patch.object(review, "all_hashes", return_value={}), \
                mock.patch.object(review, "repo_files", return_value=[]), redirect_stdout(io.StringIO()):
            review.cmd_plan(argparse.Namespace(unit=["none-such"], lens=None, max_units=4, stop_at=101))
            self.assertEqual(json.loads(review.RUN.read_text())["selected"], [])
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertFalse(review.RUNS.exists())
        # A run that already reached `mark` is not logged again by a later `record` either.
        self.plan_run(review.now_ms())
        review.finish_run(review.load(review.RUN, None))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertFalse(review.RUNS.exists())

    def test_record_without_a_planned_run_logs_no_run_and_a_bad_run_records_nothing(self):
        import json
        src = self.tmp / "o.json"
        src.write_text(json.dumps({"outcomes": [{"unit": "core", "file": "f", "title": "T", "status": "fixed"}], "run": {"agents": 3}}))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertFalse(review.RUNS.exists())  # outcomes recorded by hand, no loop run
        self.plan_run(review.now_ms())
        before = review.HISTORY.read_text()
        for bad in ({"agents": -1}, {"agents": "nine"}, {"repairs": True}, {"flakes": "x"}, {"units": "core"}):
            src.write_text(json.dumps({"outcomes": [{"unit": "core", "file": "f", "title": "U", "status": "fixed"}], "run": bad}))
            with self.assertRaises(SystemExit, msg=repr(bad)), redirect_stdout(io.StringIO()):
                review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual(review.HISTORY.read_text(), before)
        self.assertFalse(review.RUNS.exists())

    STEP = {"role": "reviewer", "label": "review:core", "model": "opus", "promptHash": "a1" * 32, "inputs": {"unit": "core"},
            "result": "ok", "started": 1765211000200, "seconds": 42, "tokens": None, "cost": None, "billing": "unknown"}

    def test_record_writes_the_run_s_steps_with_its_id_and_tree_once(self):
        """Task harness-independence/02 (docs/SPEC.md §6.1)."""
        import json
        self.plan_run(review.now_ms() - 60_000)
        src = self.tmp / "o.json"
        verifier = {**self.STEP, "role": "skeptic", "label": "verify:core", "model": "default", "promptHash": None,
                    "inputs": {"scope": "core", "findings": ["core#1"], "tree": "mine"}, "result": "no-verdicts"}
        src.write_text(json.dumps({"outcomes": [{"unit": "core", "file": "f", "title": "T", "status": "fixed"}],
                                   "run": {"agents": 3, "steps": [self.STEP, verifier]}}))
        with redirect_stdout(io.StringIO()) as out:
            review.cmd_record(argparse.Namespace(file=str(src)))
        [run] = review.runs()
        self.assertIn(f"logged run {run['run']} in runs.jsonl with 2 steps", out.getvalue())
        self.assertNotIn("steps", run)  # the run's line is as before
        steps = review.steps()
        self.assertEqual(steps[0], {"kind": "step", "run": run["run"], **self.STEP, "seconds": 42.0,
                                    "inputs": {"unit": "core", "tree": "t"}})  # the plan's tree
        self.assertEqual(steps[1]["inputs"]["tree"], "mine")  # a step's own tree is kept
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        self.assertEqual((len(review.runs()), len(review.steps())), (1, 2))  # recording again writes nothing twice

    def test_a_malformed_step_is_refused_and_nothing_is_recorded(self):
        import json
        src = self.tmp / "o.json"
        for planned in (False, True):  # refused whether or not there is a run to log
            if planned:
                self.plan_run(review.now_ms())
            for bad in ({"role": ""}, {"label": 1}, {"promptHash": "x"}, {"inputs": []}, {"result": "OK!"},
                        {"started": -1}, {"seconds": False}, {"tokens": "many"}, {"cost": -0.5}, {"billing": "card"}):
                src.write_text(json.dumps({"outcomes": [{"unit": "core", "file": "f", "title": "U", "status": "fixed"}],
                                           "run": {"agents": 2, "steps": [{**self.STEP, **bad}]}}))
                with self.assertRaises(SystemExit, msg=repr(bad)) as e, redirect_stdout(io.StringIO()):
                    review.cmd_record(argparse.Namespace(file=str(src)))
                self.assertIn("bad step in", str(e.exception.code), bad)
        self.assertFalse(review.HISTORY.exists())
        self.assertFalse(review.RUNS.exists())

    def test_steps_skip_a_torn_line_and_read_any_log(self):
        # records#3: the runner's step history reads through `steps()`, so `steps()` skips a torn line
        # (a crash mid-write) and reads a log given by path; every other reader stays strict.
        import json
        step = review.step_row("review-a", self.STEP)
        review.RUNS.parent.mkdir(parents=True, exist_ok=True)
        review.RUNS.write_text(json.dumps(step) + "\n[1, 2]\n{broken\n\n")
        self.assertEqual(review.steps(), [step])
        self.assertEqual(review.steps(review.RUNS), [step])
        with self.assertRaises(json.JSONDecodeError):
            review.read_jsonl(review.RUNS)
        self.assertEqual(review.timed_seconds([step, {**step, "seconds": None}, {**step, "seconds": True},
                                               {**step, "role": "other", "seconds": 4}], step["role"]),
                         [float(step["seconds"])])

    def test_a_log_from_before_steps_and_one_mixing_every_line_read_as_before(self):
        import json
        loop = {"run": "review-a", "loop": "review", "started": 100, "finished": 160, "agents": 4, "units": ["core"],
                "repairs": 0, "flakes": []}
        gate = {"kind": "gate", "started": 120, "seconds": 9.5, "passed": True, "scope": "full", "tree": "t", "tasks": [], "step": "commit"}
        review.RUNS.write_text(json.dumps(loop) + "\n" + json.dumps(gate) + "\n")
        before = (review.runs(), review.gates())
        self.assertEqual((before, review.steps()), (([loop], [gate]), []))
        step = review.step_row("review-a", self.STEP)
        with review.RUNS.open("a") as fh:  # a union merge may put a run's steps anywhere
            fh.write(json.dumps(step) + "\n")
        review.RUNS.write_text(json.dumps(step) + "\n" + review.RUNS.read_text())
        self.assertEqual((review.runs(), review.gates()), before)
        self.assertEqual(review.steps(), [step, step])
        # A step line names its run, yet a run with that id is still logged (only a loop run's line counts).
        self.assertTrue(review.append_run({**loop, "run": "review-b"}, [{**step, "run": "review-b"}]))
        self.assertFalse(review.append_run(loop, [step]))

    def test_runs_read_in_start_order_whatever_the_file_order(self):
        import json
        rows = [{"run": "review-b", "loop": "review", "started": 200}, {"run": "build-a", "loop": "build", "started": 100}]
        review.RUNS.write_text("".join(json.dumps(r) + "\n" for r in rows))  # as a union merge may leave them
        self.assertEqual([r["run"] for r in review.runs()], ["build-a", "review-b"])
        self.assertEqual(review.run_id("review", 1765211000123), "review-2025-12-08T16:23:20.123Z")

    def test_record_stamps_rows_in_order(self):
        import json
        src = self.tmp / "o.json"
        src.write_text(json.dumps([{"unit": "u", "file": "f", "title": t, "status": "open"} for t in "ab"]))
        with redirect_stdout(io.StringIO()):
            review.cmd_record(argparse.Namespace(file=str(src)))
        rows = review.history()
        self.assertEqual([r["title"] for r in rows], ["a", "b"])
        self.assertLess(rows[0]["at"], rows[1]["at"])

    def test_mark_advances_pairs_current_at_plan(self):
        self.assertEqual(self.mark(no_advance=False), "new")

    def test_mark_no_advance_keeps_unreviewed_fixer_changes_stale(self):
        self.assertEqual(self.mark(no_advance=True), "old")


class GitRepoCase(unittest.TestCase):
    """A real temporary git repository with one unit `u` (UNIT) under a/."""

    UNIT = {"id": "u", "include": ["a/**"], "lenses": ["tests"]}

    def setUp(self):
        import subprocess
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        self.patches = [
            mock.patch.object(review, "ROOT", self.root),
            mock.patch.object(review, "UNITS", {"lenses": {l: f"{l}.md" for l in self.UNIT["lenses"]},
                                                "globalExclude": ["**/*.png"], "roots": ["a/"], "units": [self.UNIT]}),
            mock.patch.object(review, "INDEX", self.root / ".git" / "review.index"),
            # review runs git in this process: it must not reach the outer repository through GIT_DIR (E5).
            mock.patch.dict(os.environ, clean_env(), clear=True),
        ]
        for p in self.patches:
            p.start()
        self.env = {**review._SNAPSHOT_ID}
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, env=clean_env())

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def commit(self, files: dict[str, bytes]) -> str:
        for name, data in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        review._git("add", "-A")
        review._git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "c", env=self.env)
        return review._git("rev-parse", "HEAD^{tree}").decode().strip()

    def working_hash(self) -> str:
        return review.unit_hash(review.unit_files(self.UNIT, review.repo_files()))


class GitBaseTest(GitRepoCase):
    """Review bases against a real temporary git repository: pinning and recovery."""

    def test_hash_at_tree_equals_working_tree_hash(self):
        tree = self.commit({"a/x.txt": b"1\n", "a/y/z.txt": b"\x00bin", "b/other.txt": b"o", "a/logo.png": b"p"})
        self.assertEqual(review.unit_hash_at(self.UNIT, review.tree_entries(tree)), self.working_hash())

    def test_recover_finds_the_commit_with_the_reviewed_content(self):
        reviewed_tree = self.commit({"a/x.txt": b"1"})
        reviewed = self.working_hash()
        self.commit({"a/x.txt": b"2"})
        self.commit({"b/unrelated.txt": b"u"})  # newer commit, same unit content as the one before
        self.assertEqual(review.recover_bases({"u": reviewed}), {"u": reviewed_tree})
        self.assertEqual(review.recover_bases({"u": "0" * 16}), {})  # never reviewed content: no base

    def test_recover_without_commits_finds_nothing(self):
        self.assertEqual(review.recover_bases({"u": "0" * 16}), {})

    def test_pin_keeps_recorded_trees_alive_and_never_drops_another_branchs(self):
        t1 = self.commit({"a/x.txt": b"1"})
        t2 = self.commit({"a/x.txt": b"2"})
        refs = lambda: set(review._git("for-each-ref", "--format=%(refname)", review.TREE_REFS).decode().split())
        review.pin_trees({t1, t2})
        self.assertEqual(refs(), {review.TREE_REFS + t1, review.TREE_REFS + t2})
        review.pin_trees({t2, "f" * 40})  # a tree that doesn't exist is skipped, not an error
        # Pinning only adds: another branch's pins (t1) survive a pin call that doesn't know them.
        self.assertEqual(refs(), {review.TREE_REFS + t1, review.TREE_REFS + t2})
        # A pinned tree survives an aggressive gc even once no branch points at it.
        review._git("update-ref", "-d", "HEAD")
        review._git("reflog", "expire", "--expire=now", "--all")
        review._git("gc", "-q", "--prune=now")
        self.assertTrue(review.tree_exists(t2))

    def test_record_pins_the_tree_findings_were_raised_on(self):
        # The escaped-defects signal places a finding on its `run` tree (SPEC §6.1): `record` keeps it from gc.
        import json
        import tempfile
        raised = self.commit({"a/x.txt": b"1"})
        self.commit({"a/x.txt": b"2"})
        state = Path(tempfile.mkdtemp())
        from discipline import assumptions  # noqa: PLC0415 -- record lists questions there; keep them in the temp folder
        with mock.patch.multiple(review, STATE=state, RUN=state / "run.json", HISTORY=state / "history.jsonl",
                                 RUNS=state / "runs.jsonl"), mock.patch.object(assumptions, "DIR", state / "assumptions"):
            review.save(review.RUN, {"tree": raised, "hashes": {}, "selected": []})
            src = state / "o.json"
            src.write_text(json.dumps([{"unit": "u", "file": "a/x.txt", "line": 1, "title": "T", "status": "fixed"}]))
            with redirect_stdout(io.StringIO()):
                review.cmd_record(argparse.Namespace(file=str(src)))
        review._git("update-ref", "-d", "HEAD")
        review._git("reflog", "expire", "--expire=now", "--all")
        review._git("gc", "-q", "--prune=now")
        self.assertTrue(review.tree_exists(raised))

    def test_pin_does_not_sign_even_when_the_developer_signs_commits(self):
        t = self.commit({"a/x.txt": b"1"})
        # A signing setup that always fails: pinning must not try to sign the snapshot commit.
        review._git("config", "commit.gpgsign", "true")
        review._git("config", "gpg.program", "false")
        self.commit({"a/x.txt": b"2"})  # the test helper itself ignores the setting too
        review.pin_trees({t})
        self.assertEqual(review._git("for-each-ref", "--format=%(refname)", review.TREE_REFS).decode().split(), [review.TREE_REFS + t])

    def test_plan_reviews_a_diff_against_a_recovered_base(self):
        import json
        base = self.commit({"a/x.txt": b"1", "a/same.txt": b"s", "a/gone.txt": b"g", "b/other.txt": b"o"})
        reviewed = self.working_hash()
        (self.root / "a" / "x.txt").write_bytes(b"changed")
        (self.root / "a" / "gone.txt").unlink()
        (self.root / "a" / "new.txt").write_bytes(b"n")
        (self.root / "b" / "other.txt").write_bytes(b"outside the unit")
        state = Path(self.root / ".git" / "state")
        state.mkdir()
        with mock.patch.multiple(review, LEDGER=state / "ledger.jsonl", TREES=state / "trees.jsonl",
                                 RUN=state / "run.json", HISTORY=state / "history.jsonl", USAGE=state / "usage.json"):
            write_ledger({"u": {"tests": ["older", reviewed]}})
            write_trees({"u": "e" * 40})  # recorded base pruned long ago
            out = io.StringIO()
            with redirect_stdout(out):
                review.cmd_plan(argparse.Namespace(unit=None, lens=None, max_units=4, stop_at=101))
            selected = json.loads(out.getvalue())["selected"]
            self.assertEqual(selected[0]["since"], base)
            # Only the unit's added and changed files: what a diff review must read (a deleted one cannot be).
            self.assertEqual(selected[0]["changed"], ["a/new.txt", "a/x.txt"])
            self.assertEqual(review.latest_trees(), {"u": base})


class ContextTest(GitRepoCase):
    """Lens context: a contract outside the unit makes only the contracts lens stale."""

    UNIT = {"id": "u", "include": ["a/**"], "lenses": ["tests", "contracts"], "context": {"contracts": ["api/**"]}}

    def test_context_change_restales_only_its_lens(self):
        self.commit({"a/x.txt": b"1", "api/openapi.yaml": b"v1", "b/other.txt": b"o"})
        before = review.all_hashes(review.repo_files())["u"]
        # Without context the lens hash is the unit hash, so older ledgers stay valid.
        self.assertEqual(before["tests"], self.working_hash())
        (self.root / "api" / "openapi.yaml").write_bytes(b"v2")
        (self.root / "b" / "other.txt").write_bytes(b"changed, but neither in the unit nor its context")
        after = review.all_hashes(review.repo_files())["u"]
        self.assertEqual(after["tests"], before["tests"])
        self.assertNotEqual(after["contracts"], before["contracts"])

    def test_a_lost_base_is_recovered_with_its_context_files(self):
        # A unit with lens context whose recorded base is gone (made in another clone: the pins are local)
        # used to get a full review every run, too large for one reviewer to finish, so its tasks never
        # committed (build loop, 2026-12-29). Every pending lens's hash, context included, must match.
        reviewed_tree = self.commit({"a/x.txt": b"1", "api/openapi.yaml": b"v1"})
        reviewed = review.all_hashes(review.repo_files())["u"]
        self.assertEqual(review.unit_hash_at(self.UNIT, review.tree_entries(reviewed_tree), ["api/**"]),
                         reviewed["contracts"])
        self.commit({"a/x.txt": b"2"})
        self.commit({"a/x.txt": b"1", "api/openapi.yaml": b"v2"})  # the unit as reviewed, its contract not
        wanted = {"u": {"tests": {reviewed["tests"]}, "contracts": {reviewed["contracts"]}}}
        self.assertEqual(review.recover_bases(wanted), {"u": reviewed_tree})
        # The unit's own content alone is not enough: no commit has the reviewed contract with another unit.
        self.assertEqual(review.recover_bases({"u": {"contracts": {"0" * 16}, "tests": {reviewed["tests"]}}}), {})
        self.assertEqual(review.recover_bases({"u": {}}), {})
        # The hashes are matched under the definitions the review is judged by, not units.json's.
        elsewhere = {**self.UNIT, "include": ["c/**"]}  # under it, the unit's content never matched the review
        self.assertEqual(review.recover_bases(wanted, units=[elsewhere]), {})

    def test_files_a_unit_took_in_after_its_base_are_read_in_full(self):
        # Regression (build loop, 2026-12-30): a module the unit's definition took in after the base was
        # snapshotted was unchanged since that base, so the diff review had nothing to read and marked it.
        import json
        old = {"units": [{"id": "u", "include": ["a/**"]}]}
        base = self.commit({"a/x.txt": b"1", "lib/new.py": b"code", "b/other.txt": b"o",
                            ".claude/review/units.json": json.dumps(old).encode()})
        widened = {"id": "u", "include": ["a/**", "lib/**"], "lenses": ["tests"]}
        now = review.snapshot_tree()
        self.assertEqual(review.changed_files(base, now, widened), [])  # what the plan used to give
        self.assertEqual(review.newly_covered(widened, base), ["lib/new.py"])
        fixed = review.tree_without(base, ["lib/new.py"])
        self.assertEqual(review.changed_files(fixed, now, widened), ["lib/new.py"])
        self.assertEqual(sorted(review.tree_entries(fixed)), [".claude/review/units.json", "a/x.txt", "b/other.txt"])
        # A unit as it was, or a base with no units.json, takes in nothing.
        self.assertEqual(review.newly_covered({"id": "u", "include": ["a/**"]}, base), [])
        bare = self.commit({".claude/review/units.json": b"not json"})
        self.assertEqual(review.newly_covered(widened, bare), [])
        # A lens's context counts as covered too: a contract the unit now names is read in full.
        ctx = self.commit({".claude/review/units.json": json.dumps(old).encode(), "api/openapi.yaml": b"v1"})
        self.assertEqual(review.newly_covered({**widened, "context": {"contracts": ["api/**"]}}, ctx),
                         ["api/openapi.yaml", "lib/new.py"])
        # Which taken-in files changed since the base: an edited one, not an untouched one (delta1#1).
        self.assertEqual(review.differing(base, now, ["lib/new.py"]), [])
        edited = self.commit({"a/x.txt": b"1", "lib/new.py": b"code v2", "lib/more.py": b"m", "b/other.txt": b"o",
                              ".claude/review/units.json": json.dumps(old).encode()})
        self.assertEqual(review.differing(base, edited, ["lib/new.py", "lib/more.py", "b/other.txt", "lib/new.py"]),
                         ["lib/more.py", "lib/new.py"])

    def test_newly_covered_over_old_definitions_that_differ_or_are_malformed(self):
        # The base's units.json is read as data from an older tree: anything it can't say counts as not covered.
        import json

        def base_with(units) -> str:
            return self.commit({"a/x.txt": b"1", "lib/new.py": b"code", "b/other.txt": b"o",
                                ".claude/review/units.json": json.dumps({"units": units}).encode()})
        widened = {"id": "u", "include": ["a/**", "lib/**"], "lenses": ["tests"]}
        # An old `exclude` that hid a file the unit now covers: the file was taken in.
        hid = base_with([{"id": "u", "include": ["a/**", "lib/**"], "exclude": ["lib/new.py"]}])
        self.assertEqual(review.newly_covered(widened, hid), ["lib/new.py"])
        # Malformed patterns cover nothing: every file the unit covers now is read in full.
        bad = base_with([{"id": "u", "include": "a/**", "context": ["lib/**"]}])
        self.assertEqual(review.newly_covered(widened, bad), ["a/x.txt", "lib/new.py"])
        # Patterns that aren't strings are skipped, the rest still count.
        mixed = base_with([{"id": "u", "include": ["a/**", 3, None], "context": {"tests": "lib/**"}}])
        self.assertEqual(review.newly_covered(widened, mixed), ["lib/new.py"])
        # A unit the old units.json doesn't know (a renamed id): every file it covers now.
        renamed = base_with([{"id": "old-name", "include": ["a/**", "lib/**"]}, "not a unit"])
        self.assertEqual(review.newly_covered(widened, renamed), ["a/x.txt", "lib/new.py"])

    def test_a_snapshot_never_records_its_own_index_or_lock(self):
        # Regression: `git add -A` with the private index saw that index's own `.lock` (the ignore line
        # names only snapshot.index), so the snapshot recorded it; a worktree read from that tree then
        # had the lock checked out, and every later snapshot there failed.
        self.commit({"a/x.txt": b"1", ".gitignore": b".claude/review/snapshot.index\n"})
        index = self.root / ".claude" / "review" / "snapshot.index"  # where it lives in a real project
        index.parent.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(review, "INDEX", index):
            review.snapshot_tree()  # the second snapshot also has an index to lock
            tree = review.snapshot_tree()
        paths = subprocess.run(["git", "ls-tree", "-r", "--name-only", tree], cwd=self.root,
                               capture_output=True, text=True, check=True).stdout.split()
        self.assertIn("a/x.txt", paths)
        self.assertEqual([p for p in paths if "snapshot.index" in p], [])

    def test_diff_scope_includes_context(self):
        base = self.commit({"a/x.txt": b"1", "api/openapi.yaml": b"v1"})
        (self.root / "api" / "openapi.yaml").write_bytes(b"v2")
        now = review.snapshot_tree()
        self.assertEqual(review.changed_files(base, now, self.UNIT), ["api/openapi.yaml"])
        # The unit's own changes leave the context out: the plan's `ownChanged`.
        self.assertEqual(review.changed_files(base, now, self.UNIT, with_context=False), [])

    def test_touched_lists_changes_since_plan_within_the_units(self):
        import json
        base = self.commit({"a/x.txt": b"1", "b/other.txt": b"o"})
        state = Path(self.root / ".git" / "state")
        state.mkdir()
        with mock.patch.multiple(review, RUN=state / "run.json"):
            review.save(review.RUN, {"tree": base, "hashes": {}, "selected": []})
            (self.root / "a" / "x.txt").write_bytes(b"written by a reviewer")
            (self.root / "b" / "other.txt").write_bytes(b"another session's work")
            out = io.StringIO()
            with redirect_stdout(out):
                review.cmd_touched(argparse.Namespace(unit=["u"]))
            self.assertEqual(json.loads(out.getvalue()), ["a/x.txt"])
            out = io.StringIO()
            with redirect_stdout(out):
                review.cmd_touched(argparse.Namespace(unit=None))
            self.assertEqual(json.loads(out.getvalue()), ["a/x.txt", "b/other.txt"])


class ProfileTest(unittest.TestCase):
    """The rules that turn .agents/profile.json into lenses (scripts/review/lenses.py)."""

    BASE = {"product": "x", "kinds": ["web-app"], "languages": ["en"], "interfaces": [], "performance": "normal",
            "overrides": {"add": {}, "remove": {}}}

    def lenses(self, **changes):
        return {l for l, on, _ in lens_profile.decide({**self.BASE, **changes}) if on}

    def test_core_lenses_always_on(self):
        core = {"security", "behaviour", "tests", "architecture", "duplication", "simplicity", "supply-chain"}
        self.assertTrue(core <= self.lenses(kinds=["cli"], performance="minor"))

    def test_localisation_needs_a_user_interface_and_several_languages(self):
        self.assertNotIn("localisation", self.lenses())
        self.assertIn("localisation", self.lenses(languages=["en", "de"]))
        self.assertIn("localisation", self.lenses(kinds=["internal-tool"], languages=["en", "sv"]))
        self.assertNotIn("localisation", self.lenses(kinds=["public-api", "library"], languages=["en", "de"]))

    def test_contracts_need_an_interface(self):
        self.assertNotIn("contracts", self.lenses(kinds=["static-site"]))
        self.assertIn("contracts", self.lenses(kinds=["mobile-app"], interfaces=["mobile-backend"]))
        self.assertIn("contracts", self.lenses(kinds=["library"], interfaces=["published-library"]))

    def test_ai_lens_needs_a_mode_and_eval_locations(self):
        self.assertNotIn("ai", self.lenses())
        evals = {"prompts": ["prompts/**"], "evals": "evals/{name}"}
        self.assertIn("ai", self.lenses(ai=["rag", "agentic"], aiEvals=evals))
        for bad in ({"ai": ["chatbot"], "aiEvals": evals}, {"ai": ["rag"]}, {"ai": [], "aiEvals": evals},
                    {"ai": ["rag"], "aiEvals": {"prompts": ["p/**"], "evals": "evals/"}}, {"ai": "rag"}):
            with self.assertRaises(lens_profile.ProfileError, msg=repr(bad)):
                self.lenses(**bad)

    def test_performance_off_only_when_minor(self):
        self.assertIn("performance", self.lenses(performance="critical"))
        self.assertNotIn("performance", self.lenses(performance="minor"))

    def test_overrides_win_and_need_a_reason(self):
        on = self.lenses(overrides={"add": {"localisation": "launching in Germany next quarter"},
                                    "remove": {"duplication": "generated SDK only"}})
        self.assertIn("localisation", on)
        self.assertNotIn("duplication", on)
        with self.assertRaises(lens_profile.ProfileError):
            self.lenses(overrides={"add": {"localisation": ""}})
        with self.assertRaises(lens_profile.ProfileError):
            self.lenses(overrides={"add": {"speed": "typo"}})

    GDPR = {"gdpr": {"checklist": ".claude/agents/gdpr-reviewer.md", "why": "EU personal data"}}

    def test_custom_lenses_follow_the_built_in_ones_and_can_be_removed(self):
        decided = lens_profile.decide({**self.BASE, "customLenses": {**self.GDPR, "a11y": {
            "checklist": "review/a11y.md", "why": "public sector", "secondOpinion": True}}})
        self.assertEqual([l for l, _, _ in decided][-2:], ["gdpr", "a11y"])
        self.assertEqual(dict((l, why) for l, _, why in decided)["gdpr"], "custom: EU personal data")
        self.assertIn("gdpr", self.lenses(customLenses=self.GDPR))
        self.assertNotIn("gdpr", self.lenses(customLenses=self.GDPR, overrides={"add": {}, "remove": {"gdpr": "paused"}}))
        self.assertEqual(lens_profile.second_opinion({"customLenses": {"a11y": {"secondOpinion": True}, **self.GDPR}}),
                         ["security", "supply-chain", "a11y"])

    def test_custom_lenses_are_validated(self):
        for bad in ({"security": {"checklist": "x.md", "why": "w"}},          # a built-in name
                    {"GDPR": {"checklist": "x.md", "why": "w"}},              # not a lens name
                    {"gdpr": {"checklist": "x.md", "why": " "}},              # no reason
                    {"gdpr": {"checklist": "/etc/x.md", "why": "w"}},         # outside the repository
                    {"gdpr": {"checklist": "../x.md", "why": "w"}},
                    {"gdpr": {"checklist": "x.md", "why": "w", "secondOpinion": "yes"}},
                    {"gdpr": {"checklist": "x.md", "why": "w", "severity": "high"}},
                    {"gdpr": "x.md"}, ["gdpr"]):
            with self.assertRaises(lens_profile.ProfileError, msg=repr(bad)):
                self.lenses(customLenses=bad)

    def test_checklist_of_a_custom_lens_is_the_repository_file(self):
        profile = {"customLenses": self.GDPR}
        self.assertEqual(lens_profile.checklist_path("gdpr", profile), lens_profile.ROOT / ".claude/agents/gdpr-reviewer.md")
        self.assertEqual(lens_profile.checklist_path("security", profile).name, "security-auditor.md")
        with self.assertRaises(lens_profile.ProfileError):
            lens_profile.checklist_path("speed", profile)

    def test_invalid_values_are_reported_together(self):
        with self.assertRaises(lens_profile.ProfileError) as e:
            lens_profile.decide({**self.BASE, "kinds": ["webapp"], "interfaces": ["rest"], "performance": "fast"})
        for word in ("webapp", "rest", "performance"):
            self.assertIn(word, str(e.exception))

    def test_spec_rules_config_is_validated_with_the_profile(self):
        self.lenses(specRules=None)
        self.lenses(specRules={"tests": ["**/*_test.go"], "exempt": {"R-1": "manual"}})
        for bad in ({}, {"tests": []}, {"tests": ["x"], "pattern": "("}, {"tests": ["x"], "exempt": {"R-1": ""}}, "yes"):
            with self.assertRaises(lens_profile.ProfileError, msg=repr(bad)):
                self.lenses(specRules=bad)

    def test_apply_keeps_units_and_drops_disabled_lenses(self):
        units = {"lenses": dict(lens_profile.CATALOGUE), "globalExclude": [], "roots": [], "units": [
            {"id": "web", "include": ["web/**"], "lenses": ["security", "localisation", "contracts"],
             "context": {"contracts": ["api/**"]}},
        ]}
        new, removed, unused = lens_profile.apply(self.BASE, units)
        self.assertEqual(list(new["lenses"]), ["security", "behaviour", "tests", "architecture", "duplication", "simplicity", "performance", "supply-chain"])
        self.assertEqual(new["units"][0]["lenses"], ["security"])
        self.assertNotIn("context", new["units"][0])
        self.assertEqual(removed, {"web": ["localisation", "contracts"]})
        self.assertEqual(unused, ["behaviour", "tests", "architecture", "duplication", "simplicity", "performance", "supply-chain"])
        self.assertEqual(units["units"][0]["lenses"], ["security", "localisation", "contracts"])  # input untouched



class SpecRulesTest(unittest.TestCase):
    """Every spec rule pinned by a test (scripts/review/spec_rules.py)."""

    def setUp(self):
        import tempfile
        self.root = Path(tempfile.mkdtemp())

    def write(self, files: dict[str, str]) -> list[str]:
        for name, text in files.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_text(text)
        return sorted(files)

    def report(self, files, **cfg):
        return spec_rules.report(spec_rules.config({"specRules": {"tests": ["tests/**"], **cfg}}), self.root, files)

    def test_whole_ids_only(self):
        rx = spec_rules.id_regex(spec_rules.DEFAULTS["pattern"])
        self.assertEqual(spec_rules.ids_in("**R-3.2.1** and R-3.2, (R-10).", rx), {"R-3.2.1", "R-3.2", "R-10"})
        self.assertEqual(spec_rules.ids_in("XR-1 R-1a R-1-b PR-2 version 1.R-3", rx), set())
        self.assertEqual(spec_rules.ids_in("ends a sentence: R-4.", rx), {"R-4"})

    def test_untested_unknown_and_stale_exempt(self):
        files = self.write({
            "docs/SPEC.md": "**R-1** Invoices are numbered.\n**R-2** Totals round half-up.\n**R-2.1** Per line.\n**R-3** Support replies within a day.\n",
            "tests/invoice_test.go": "// pins R-1\nfunc TestRounding_R_2() {} // R-2\n",
            "tests/old_test.go": "// R-9 was removed from the spec\n",
            "src/main.go": "// R-2.1 mentioned in code, not in a test\n",
        })
        rep = self.report(files, exempt={"R-3": "a support promise", "R-7": "gone"})
        self.assertEqual(rep["rules"], 4)
        self.assertEqual(rep["untested"], ["R-2.1"])  # R-2 does not pin R-2.1; code is not a test
        self.assertEqual(rep["unknown"], {"R-9": ["tests/old_test.go"]})
        self.assertEqual(rep["staleExempt"], ["R-7"])
        self.assertEqual(len(spec_rules.problems(rep)), 3)

    def test_an_id_defined_twice_is_a_problem(self):
        files = self.write({"docs/SPEC.md": "**R-1** a\n**R-2** b (merged from branch x)\n**R-2** c (from branch y)\nsee R-1\n",
                            "tests/t.txt": "R-1 R-2\n"})
        rep = self.report(files)
        self.assertEqual(rep["duplicates"], ["R-2"])
        self.assertIn("defined more than once", spec_rules.problems(rep)[0])

    def test_clean_report_and_missing_spec(self):
        files = self.write({"docs/SPEC.md": "R-1 x\n", "tests/a.test.ts": "it('R-1', ...)\n"})
        self.assertEqual(spec_rules.problems(self.report(files)), [])
        self.assertIn("not found", spec_rules.problems(self.report(files, spec="docs/NOPE.md"))[0])



class AiEvalsTest(unittest.TestCase):
    """Every prompt has its eval set and facets (scripts/review/ai_evals.py)."""

    CFG = {"prompts": ["prompts/**"], "evals": "evals/{name}",
           "facets": {"prompts/search/**": ai_evals.FACETS["rag"], "prompts/agents/**": ai_evals.FACETS["agentic"]}}

    def test_missing_sets_facets_and_duplicates(self):
        files = [
            "prompts/search/answer.md", "evals/answer/query.yaml", "evals/answer/retrieval/cases.jsonl",
            "evals/answer/answers.yaml",  # not the `answer` facet: a facet is a whole name
            "prompts/agents/book.md",
            "prompts/draft-email.txt", "evals/draft-email.yaml",
            "prompts/a/summary.md", "prompts/b/summary.md", "evals/summary/output.yaml",
        ]
        rep = ai_evals.report(self.CFG, files)
        self.assertEqual(rep["prompts"], 4)
        self.assertEqual(rep["missing"], {
            "answer": ["evals/answer/answer"],
            "book": ["evals/book", "evals/book/safety", "evals/book/task", "evals/book/trajectory"],
        })
        self.assertEqual(rep["duplicates"], {"summary": ["prompts/a/summary.md", "prompts/b/summary.md"]})
        self.assertEqual(len(ai_evals.problems(rep)), 3)

    def test_complete(self):
        files = ["prompts/search/q.md", "evals/q/query.yaml", "evals/q/retrieval.yaml", "evals/q/answer/x.jsonl"]
        self.assertEqual(ai_evals.problems(ai_evals.report(self.CFG, files)), [])



class HandoverTest(unittest.TestCase):
    """Size budgets for the files every session reads (scripts/review/handover.py)."""

    def setUp(self):
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        (self.root / ".agents").mkdir()
        (self.root / "docs").mkdir()

    def test_over_budget_by_lines_including_every_work_file(self):
        (self.root / ".agents/STATUS.md").write_text("x\n" * 151)
        (self.root / "CLAUDE.md").write_text("x\n" * 10)
        (self.root / ".agents/work").mkdir()
        (self.root / ".agents/work/feature--a.md").write_text("x\n" * 81)
        (self.root / ".agents/work/main.md").write_text("x\n" * 5)
        self.assertEqual(handover.over_budget_lines(self.root, {}), [
            ".agents/STATUS.md: 151 lines (budget 150)",
            ".agents/work/feature--a.md: 81 lines (budget 80)",
        ])
        # A project can change a budget; files that don't exist are not reported.
        self.assertEqual(handover.over_budget_lines(self.root, {"handoverBudgets": {
            ".agents/STATUS.md": {"lines": 200}, ".agents/work/*.md": {"lines": 100}}}), [])



@unittest.skipUnless(shutil.which("node"), "node is not installed")
class RealSkipsTest(unittest.TestCase):
    """The workflow's skip filter (review-loop.js realSkips), run with node on its own source."""

    def real_skips(self, skipped, changed, since="t"):
        import json
        candidates = [PLUGIN / "workflows" / "review-loop.js", PLUGIN.parents[1] / "kit" / "claude" / "workflows" / "review-loop.js"]
        src = next(c for c in candidates if c.exists()).read_text()
        m = re.search(r"^const realSkips = \(r\) => \{\n.*?^\}\n", src, re.S | re.M)
        self.assertIsNotNone(m, "realSkips not found in review-loop.js")
        r = {"rev": {"skipped": skipped}, "sel": {"since": since, "changed": changed}}
        script = f"{m.group(0)}\nprocess.stdout.write(JSON.stringify(realSkips({json.dumps(r)})))"
        out = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True).stdout
        return json.loads(out)

    def test_a_skip_naming_a_changed_file_in_free_text_counts(self):
        changed = ["api/internal/foo/service.go", "web/src/x.ts"]
        skipped = [
            "api/internal/foo/service.go: read lines 1-2000 only",
            "partially read api/internal/foo/service.go",
            "api/internal/foo/service.go",
            "`web/src/x.ts` (too long).",
            "/workspace/api/internal/foo/service.go (truncated)",
        ]
        self.assertEqual(self.real_skips(skipped, changed), skipped)

    def test_a_skip_naming_only_unchanged_files_does_not_count(self):
        changed = ["web/src/x.ts", "a/b.go"]
        skipped = ["web/src/x.tsx (unchanged)", "web/src/x.ts.snap", "a/b.go_test (unchanged)", "other/c.go"]
        self.assertEqual(self.real_skips(skipped, changed), [])

    def test_a_full_review_counts_every_skip(self):
        self.assertEqual(self.real_skips(["anything"], ["a/x.go"], since=None), ["anything"])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class WorkflowBookkeepingTest(unittest.TestCase):
    """What review-loop.js records for each finding, run end to end by tests/run_workflow.js with scripted agents."""

    PLAN = {"lenses": ["behaviour", "tests"], "quota": {"ok": True, "known": False}, "open": [],
            "selected": [{"unit": "core", "lenses": ["behaviour"], "reason": "never reviewed"}], "remainingUnits": 0, "uncovered": []}
    # Defect or question is a finding's `type`; its `kind` is the reviewer's slug
    # (docs/decisions/2026-12-08-a-finding-s-kind-is-a-slug-defect-or-question-moves-to-type.md).
    DEFECT = {"lens": "behaviour", "severity": "medium", "file": "src/a.py", "title": "D1", "type": "defect", "kind": "off-by-one",
              "scenario": "s", "fix": "f"}
    QUESTION = {"lens": "behaviour", "severity": "low", "file": "src/a.py", "title": "Q1", "type": "question", "kind": "unwritten-default",
                "scenario": "unclear", "fix": "50", "options": ["50", "100"], "blocking": False}

    def run_loop(self, fix, findings=None, verdicts=None, plan=None, args=None, extra=None):
        import json
        findings = [self.DEFECT, self.QUESTION, {**self.QUESTION, "title": "Q2"}] if findings is None else findings
        verdicts = [{"index": 0, "real": True, "reason": "yes"}, {"index": 1, "real": True, "reason": "open"}] if verdicts is None else verdicts
        responses = {"plan": plan or self.PLAN, "review:core": {"findings": findings, "coverage": [], "skipped": []},
                     "verify:core": {"verdicts": verdicts}, "touched": {"files": []}, "fix": fix,
                     "delta:1": {"findings": [], "coverage": [], "skipped": []}, **(extra or {})}
        stdin = json.dumps({"script": str(PLUGIN / "workflows" / "review-loop.js"), "args": args or {}, "responses": responses})
        out = subprocess.run(["node", str(PLUGIN / "tests" / "run_workflow.js")], input=stdin, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        res = json.loads(out.stdout)
        return {o["title"]: o for o in res["result"]["outcomes"]}, res["prompts"], res["result"]

    def cli(self, prompts: dict, label: str, plan: dict | None = None) -> str:
        """The prompt the agent of step `label` acts on: the `discipline prompt` command it runs (task
        harness-independence/01 moved the text there from review-loop.js), with the plan's run.json and the
        input the workflow wrote, in a temporary repository."""
        return reviewed(prompts, plan or self.PLAN, [label])[label]

    def build_section(self, prompt: str) -> str:
        return prompt.split("Questions to build on their recommended option", 1)[1].split("\nFix each one.", 1)[0] \
            if "Questions to build on their recommended option" in prompt else ""

    def test_findings_keep_their_kind_and_type_and_the_run_is_passed_to_record(self):
        import json
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [{"id": "core#2"}], "gatePassing": True, "gateFailures": []}
        outcomes, prompts, result = self.run_loop(fix=fix)
        self.assertEqual({t: (o["kind"], o["type"]) for t, o in outcomes.items()},
                         {"D1": ("off-by-one", "defect"), "Q1": ("unwritten-default", "question"), "Q2": ("unwritten-default", "question")})
        review = self.cli(prompts, "review:core")
        self.assertIn("Give each finding a `kind`", review)
        self.assertIn('report type="question"', review)
        # The record step writes the outcomes and the run in one file for `review record`.
        written = json.loads(prompts["record"].split("is interpolated):\n", 1)[1].split("\n2. Run", 1)[0])
        self.assertEqual([o["title"] for o in written["outcomes"]], [o["title"] for o in result["outcomes"]])
        # The run and its agent steps (docs/SPEC.md §6.1, task harness-independence/02).
        self.assertEqual(written["run"], {**result["run"], "steps": result["steps"]})
        self.assertIn("discipline review record .claude/review/outcomes.tmp.json", prompts["record"])
        # Every agent the run spawned is counted, the record step included; Q2 got no verdict from two verifiers.
        self.assertEqual(result["run"], {"agents": len(prompts), "repairs": 0,
                                         "flakes": [{"lens": "behaviour", "unit": "core", "file": "src/a.py", "title": "Q2"}]})
        self.assertIn("verify-again:core", prompts)

    def test_every_agent_gets_its_prompt_from_the_cli_with_the_inputs_only_the_loop_has(self):
        """Task harness-independence/01: each agent runs `discipline prompt <role>` first; the findings and the
        delta reviewer's lists reach the command through a file named for the run, written by the fixer itself
        or, for a read-only agent, by an `input:` step before it, never in a shell argument."""
        import json
        security = {**self.DEFECT, "lens": "security", "severity": "high", "title": "S1"}
        plan = {**self.PLAN, "run": 1765211000123, "secondOpinion": ["security"]}
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [{"id": "core#2"}], "gatePassing": True, "gateFailures": []}
        verdicts = [{"index": 0, "real": True, "reason": "yes"}, {"index": 1, "real": True, "reason": "open"},
                    {"index": 2, "real": True, "reason": "open"}, {"index": 3, "real": False, "reason": "guarded"}]
        _, prompts, result = self.run_loop(fix=fix, plan=plan, findings=[self.DEFECT, self.QUESTION, {**self.QUESTION, "title": "Q2"}, security],
                                           verdicts=verdicts, extra={"verify2:core": {"verdicts": [{"index": 0, "real": False, "reason": "no"}]}})
        file = ".claude/build/prompts/{}.json".format
        # The reviewer names its run (docs/SPEC.md §6.6: a nested run's plan never gives this run's prompts; review-loop#1).
        self.assertEqual(command_of(prompts["review:core"]), ["reviewer", "core", "--run", "1765211000123"])
        expected = {"verify:core": ["skeptic", "--input", file("verify-core")], "verify2:core": ["second-verifier", "--input", file("verify2-core")],
                    "fix": ["fixer", "--input", file("fix")], "delta:1": ["delta-reviewer", "--input", file("delta-1")]}
        for label, args in expected.items():
            self.assertEqual(command_of(prompts[label]), args, label)
            written = input_of(prompts, label, args[-1])
            self.assertEqual(json.loads(written)["run"], plan["run"], label)  # another run's file is refused
            # A reader can't write: its input is in the step before it, not in its own prompt; the fixer writes its own.
            self.assertEqual(written in prompts[label], label == "fix", label)
        self.assertEqual([f["title"] for f in json.loads(input_of(prompts, "verify:core", file("verify-core")))["findings"]], ["D1", "Q1", "Q2", "S1"])
        self.assertEqual([f["title"] for f in json.loads(input_of(prompts, "verify2:core", file("verify2-core")))["findings"]], ["S1"])
        fixed = json.loads(input_of(prompts, "fix", file("fix")))
        self.assertEqual(([f["title"] for f in fixed["findings"]], [f["title"] for f in fixed["assume"]], fixed["waiting"]), (["D1"], ["Q1", "Q2"], []))
        delta = json.loads(input_of(prompts, "delta:1", file("delta-1")))
        self.assertEqual((delta["units"], delta["fixedUnits"], delta["lenses"]), (["core"], ["core"], [{"lens": "behaviour", "unit": "core"}]))
        for label in ("verify:core", "verify2:core", "delta:1"):
            self.assertIn(f"input:{label}", prompts)
        self.assertEqual(result["run"]["agents"], len(prompts))  # the input steps are counted too

    def test_a_second_verifier_without_a_verdict_is_asked_again_and_then_the_finding_goes_to_the_fixer(self):
        """Review finding review-loop#1: a refuted high security finding whose second verifier got no prompt
        (its input not written, `discipline prompt second-verifier` failing, no result) is asked once more and,
        still without a second verdict, marked flaky and sent to the fixer, never recorded as rejected
        (docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md)."""
        import json
        security = {**self.DEFECT, "lens": "security", "severity": "high", "title": "S1"}
        plan = {**self.PLAN, "run": 1765211000123, "secondOpinion": ["security"]}
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []}
        for second in ({"verdicts": []}, None, {"verdicts": [{"index": 3, "real": True, "reason": "wrong index"}]}):
            with self.subTest(second=second):
                outcomes, prompts, result = self.run_loop(
                    fix=fix, plan=plan, findings=[security], verdicts=[{"index": 0, "real": False, "reason": "guarded"}],
                    extra={"verify2:core": second, "verify2-again:core": second})
                self.assertIn("verify2-again:core", prompts)
                self.assertEqual(command_of(prompts["verify2-again:core"]), ["second-verifier", "--input", ".claude/build/prompts/verify2-again-core.json"])
                self.assertNotEqual(outcomes["S1"]["status"], "rejected", outcomes["S1"])
                written = json.loads(input_of(prompts, "fix", ".claude/build/prompts/fix.json"))
                self.assertEqual([f["title"] for f in written["findings"]], ["S1"])
                self.assertEqual(result["run"]["flakes"], [{"lens": "security", "unit": "core", "file": "src/a.py", "title": "S1"}])
        # A second verifier that answers the retry decides: refuted by both, the finding is rejected.
        outcomes, prompts, _ = self.run_loop(
            fix=fix, plan=plan, findings=[security], verdicts=[{"index": 0, "real": False, "reason": "guarded"}],
            extra={"verify2:core": {"verdicts": []}, "verify2-again:core": {"verdicts": [{"index": 0, "real": False, "reason": "no"}]}})
        self.assertEqual(outcomes["S1"]["status"], "rejected")
        self.assertNotIn("fix", prompts)

    def test_steps_whose_labels_match_never_share_an_input_file(self):
        """Review finding review-loop#2: a unit with the id `carried` is verified alongside the carried open
        findings, under the same label `verify:carried`; each skeptic still reads a file of its own, holding
        its own findings."""
        plan = {**self.PLAN, "selected": [{"unit": "carried", "lenses": ["behaviour"], "reason": "never reviewed"}],
                "open": [{**self.DEFECT, "unit": "core", "title": "Old", "confirmed": False}]}
        fix = {"fixed": [], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []}
        _, _, result = self.run_loop(fix=fix, plan=plan, findings=[self.DEFECT], verdicts=[{"index": 0, "real": False, "reason": "no"}],
                                     extra={"review:carried": {"findings": [self.DEFECT], "coverage": [], "skipped": []}})
        skeptics = [s["inputs"] for s in result["steps"] if s["label"] == "verify:carried"]
        self.assertEqual(sorted(i["findings"][0] for i in skeptics), ["carried#1", "open#1"])
        self.assertEqual(len({i["input"] for i in skeptics}), 2, skeptics)
        writers = [s["label"] for s in result["steps"] if s["label"] == "input:verify:carried"]
        self.assertEqual(len(writers), 2)

    def test_every_agent_step_is_recorded_with_its_role_model_hash_inputs_and_result(self):
        """Task harness-independence/02 (docs/SPEC.md §6.1): one step per spawned agent, the record step aside;
        the reviewers get the model asked for; a reader without a prompt, a verifier without verdicts and a
        fixer without a passing gate say so in their result; tokens and cost unknown."""
        import json
        digest = "cd" * 32
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [{"id": "core#2"}], "gatePassing": False, "gateFailures": ["x"],
               "promptHash": digest}
        plan = {**self.PLAN, "run": 1765211000123}
        _, prompts, result = self.run_loop(fix=fix, plan=plan, args={"reviewModel": "opus"}, extra={
            "review:core": {"findings": [self.DEFECT, self.QUESTION, {**self.QUESTION, "title": "Q2"}], "coverage": [], "skipped": [],
                            "promptHash": digest},
            "verify-again:core": {"verdicts": []}})
        steps = result["steps"]
        self.assertEqual(sorted(s["label"] for s in steps), sorted(p for p in prompts if p != "record"))
        self.assertEqual(len(steps), result["run"]["agents"] - 1)
        by = {s["label"]: s for s in steps}
        self.assertEqual({k: by["review:core"][k] for k in ("role", "model", "promptHash", "inputs", "result")},
                         {"role": "reviewer", "model": "opus", "promptHash": digest,
                          "inputs": {"unit": "core", "lenses": ["behaviour"]}, "result": "ok"})
        self.assertEqual({k: by["verify:core"][k] for k in ("role", "model", "promptHash", "inputs")},
                         {"role": "skeptic", "model": "default", "promptHash": None,
                          "inputs": {"scope": "core", "findings": ["core#1", "core#2", "core#3"], "input": ".claude/build/prompts/verify-core.json"}})
        self.assertEqual((by["verify-again:core"]["inputs"]["findings"], by["verify-again:core"]["result"]), (["core#3"], "no-verdicts"))
        self.assertEqual({k: by["fix"][k] for k in ("role", "promptHash", "inputs", "result")},
                         {"role": "fixer", "promptHash": digest, "result": "gate-failing",
                          "inputs": {"findings": ["core#1"], "assume": ["core#2"], "input": ".claude/build/prompts/fix.json"}})
        self.assertEqual((by["delta:1"]["role"], by["delta:1"]["model"], by["delta:1"]["inputs"]["units"]), ("delta-reviewer", "opus", ["core"]))
        self.assertEqual((by["input:verify:core"]["role"], by["plan"]["role"], by["plan"]["result"]), ("command", "command", "ok"))
        for s in steps:
            self.assertEqual((s["tokens"], s["cost"], s["billing"]), (None, None, "unknown"), s["label"])
        for label in ("review:core", "verify:core", "fix", "delta:1"):
            self.assertIn("--json | grep -o '\"hash\": \"[0-9a-f]*\"'", prompts[label], label)
        # What the workflow sends, the real record command takes: each step a line of its own with the run's
        # id and tree; recording again writes nothing twice (round trip).
        repo = TaskRepo()
        try:
            repo.write(".claude/review/run.json", json.dumps({"started": plan["run"], "tree": "t" * 40, "selected": plan["selected"]}))
            repo.write("o.json", prompts["record"].split("is interpolated):\n", 1)[1].split("\n2. Run", 1)[0])
            for _ in range(2):
                r = repo.run("review", "record", "o.json")
                self.assertEqual(r.returncode, 0, r.stderr)
            lines = [json.loads(x) for x in (repo.root / ".claude/review/runs.jsonl").read_text().splitlines()]
            logged = [x for x in lines if x.get("kind") == "step"]
            self.assertEqual([x["label"] for x in logged], [s["label"] for s in steps])
            self.assertEqual({(x["run"], x["inputs"]["tree"]) for x in logged}, {(lines[0]["run"], "t" * 40)})
        finally:
            repo.close()

    def test_a_reviewer_or_delta_reviewer_that_got_no_prompt_reviewed_nothing(self):
        no_prompt = {"findings": [], "coverage": [], "skipped": ["no prompt: unit core is not in the review run's plan"]}
        _, prompts, result = self.run_loop(fix=None, extra={"review:core": no_prompt})
        self.assertEqual((result["failedUnits"], result["marked"]), (["core"], 0))
        self.assertEqual([s["result"] for s in result["steps"] if s["label"] == "review:core"], ["no-prompt"])  # harness-independence/02
        self.assertNotIn("verify:core", prompts)
        self.assertIn('in `skipped` one entry, "no prompt: " followed by its error', prompts["review:core"])
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []}
        _, prompts, result = self.run_loop(fix=fix, findings=[self.DEFECT], extra={"delta:1": no_prompt})
        self.assertEqual((result["failedUnits"], result["marked"]), (["core"], 0))  # the fix is not delta-reviewed

    def test_the_schema_asks_every_finding_for_a_kind(self):
        text = (PLUGIN / "workflows" / "review-loop.js").read_text()
        schema = text.split("const findingSchema", 1)[1].split("})", 1)[0]
        self.assertIn("kind: { type: 'string', pattern: '^[a-z0-9]+(-[a-z0-9]+)*$'", schema)
        self.assertIn("type: { type: 'string', enum: ['defect', 'question']", schema)
        self.assertIn("'kind'", schema.split("required:", 1)[1])

    def test_a_second_fix_pass_counts_as_a_repair_and_silent_verifiers_as_flakes(self):
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []}
        regression = {**self.DEFECT, "title": "R1", "kind": "regression"}
        outcomes, prompts, result = self.run_loop(fix=fix, findings=[self.DEFECT], verdicts=[], extra={
            "delta:1": {"findings": [regression], "coverage": [], "skipped": []},
            "fix:delta1": {"fixed": ["delta1#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []},
            "delta:2": {"findings": [], "coverage": [], "skipped": []}})
        self.assertEqual((outcomes["R1"]["status"], outcomes["R1"]["kind"]), ("fixed", "regression"))
        self.assertEqual(result["run"]["repairs"], 1)
        self.assertEqual(result["run"]["flakes"], [{"lens": "behaviour", "unit": "core", "file": "src/a.py", "title": "D1"}])
        self.assertEqual(result["run"]["agents"], len(prompts))

    def test_questions_put_off_by_a_failed_fixer_stay_open_and_are_built_next_run(self):
        outcomes, prompts, _ = self.run_loop(fix=None)
        q1 = outcomes["Q1"]
        self.assertEqual((q1["status"], q1["type"], q1["kind"], q1["confirmed"], q1["options"]),
                         ("open", "question", "unwritten-default", True, ["50", "100"]))
        self.assertEqual(outcomes["D1"]["status"], "open")
        # The next run: the open question is carried (as review.carried() gives it) and built on its recommendation.
        carried = {k: q1.get(k) for k in ("unit", "lens", "severity", "file", "line", "title", "scenario", "fix", "confirmed",
                                          "type", "kind", "options", "blocking")}
        plan = {**self.PLAN, "selected": [], "open": [carried]}
        outcomes, prompts, _ = self.run_loop(fix={"fixed": [], "rejected": [], "assumed": [{"id": "open#1"}], "gatePassing": True,
                                                  "gateFailures": []}, plan=plan)
        self.assertIn("Q1", self.build_section(self.cli(prompts, "fix", plan)))
        self.assertEqual(outcomes["Q1"]["status"], "assumed")

    def test_an_unverified_question_is_not_built_but_kept_open_to_verify_again(self):
        outcomes, prompts, result = self.run_loop(fix={"fixed": ["core#1"], "rejected": [], "assumed": [{"id": "core#2"}],
                                                       "gatePassing": True, "gateFailures": []})
        fixer = self.build_section(self.cli(prompts, "fix"))
        self.assertNotIn("Q2", fixer)
        self.assertIn("Q1", fixer)
        q2 = outcomes["Q2"]
        self.assertEqual((q2["status"], q2["type"], q2["confirmed"]), ("open", "question", False))
        self.assertEqual((outcomes["Q1"]["status"], outcomes["D1"]["status"]), ("assumed", "fixed"))
        self.assertEqual([a["title"] for a in result["assumed"]], ["Q1"])

    def test_a_verifier_without_a_verdict_is_asked_again(self):
        # docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [{"id": "core#2"}], "gatePassing": True, "gateFailures": []}
        outcomes, prompts, result = self.run_loop(fix=fix, findings=[self.DEFECT, self.QUESTION], verdicts=[],
                                                  extra={"verify-again:core": {"verdicts": [{"index": 0, "real": True, "reason": "yes"},
                                                                                            {"index": 1, "real": True, "reason": "open"}]}})
        self.assertIn("#0", self.cli(prompts, "verify-again:core"))
        self.assertEqual((outcomes["D1"]["status"], outcomes["Q1"]["status"]), ("fixed", "assumed"))
        self.assertEqual(result["verifierFlakes"], [])

    def test_a_defect_nobody_refuted_is_fixed_and_a_silent_verifier_is_reported_as_a_flake(self):
        # docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md: "Defects
        # should be fixed, always, if we believe it is a defect. Flakes need to be investigated."
        fix = {"fixed": ["core#1"], "rejected": [], "assumed": [], "gatePassing": True, "gateFailures": []}
        outcomes, prompts, result = self.run_loop(fix=fix, findings=[self.DEFECT, self.QUESTION], verdicts=[])
        fixer = self.cli(prompts, "fix")
        self.assertIn("D1", fixer.split("Findings:", 1)[1].split("Questions", 1)[0])
        self.assertEqual(outcomes["D1"]["status"], "fixed")
        self.assertEqual((outcomes["Q1"]["status"], outcomes["Q1"]["confirmed"]), ("open", False))  # questions still wait
        self.assertNotIn("Q1", self.build_section(fixer))
        self.assertEqual(sorted(f["title"] for f in result["verifierFlakes"]), ["D1", "Q1"])

    def test_a_question_the_fixer_judges_blocking_is_recorded_blocking(self):
        outcomes, _, result = self.run_loop(fix={
            "fixed": ["core#1"], "gatePassing": True, "gateFailures": [], "assumed": [],
            "rejected": [{"id": "core#2", "justification": "would delete data",
                          "question": {"unclear": "deleting is final", "options": ["void", "delete"], "recommended": "void"}}]})
        q1 = outcomes["Q1"]
        self.assertEqual((q1["status"], q1["blocking"], q1["scenario"], q1["fix"]), ("question", True, "deleting is final", "void"))
        self.assertEqual([q["blocking"] for q in result["questions"]], [True])

    def test_a_question_the_fixer_rejects_on_purpose_stays_a_question(self):
        outcomes, _, _ = self.run_loop(fix={"fixed": ["core#1"], "gatePassing": True, "gateFailures": [], "assumed": [],
                                            "rejected": [{"id": "core#2", "justification": "the spec settles it"}]})
        self.assertEqual((outcomes["Q1"]["status"], outcomes["Q1"]["blocking"]), ("question", False))

    def test_a_finding_reported_assumed_without_a_question_is_recorded_assumed(self):
        outcomes, _, result = self.run_loop(fix={"fixed": [], "rejected": [], "assumed": [{"id": "core#1"}, {"id": "core#2"}],
                                                 "gatePassing": True, "gateFailures": []})
        d1 = outcomes["D1"]
        self.assertEqual((d1["status"], d1["scenario"], d1["fix"]), ("assumed", "s", "f"))
        self.assertNotIn("did not report", d1["reason"])
        self.assertEqual(sorted(a["title"] for a in result["assumed"]), ["D1", "Q1"])

    def test_a_question_put_off_by_the_usage_guard_stays_open(self):
        quota = {"ok": False, "known": True, "week": 99, "five_hour": None, "ageSeconds": 1}
        import json
        responses_plan = {**self.PLAN, "quota": {"ok": True, "known": True, "week": 10, "five_hour": None, "ageSeconds": 1}}
        stdin = json.dumps({"script": str(PLUGIN / "workflows" / "review-loop.js"), "args": {"stopAt": 90}, "responses": {
            "plan": responses_plan, "review:core": {"findings": [self.QUESTION], "coverage": [], "skipped": []},
            "verify:core": {"verdicts": [{"index": 0, "real": True, "reason": "open"}]}, "touched": {"files": []},
            "quota:fix": quota}})
        out = subprocess.run(["node", str(PLUGIN / "tests" / "run_workflow.js")], input=stdin, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        q1 = json.loads(out.stdout)["result"]["outcomes"][0]
        self.assertEqual((q1["status"], q1["type"], q1["confirmed"]), ("open", "question", True))



# ---------------------------------------------------------------- covering new files (`review cover`)

COVER_YAML = """\
# The review units. A person's comments and layout: `review cover` keeps every byte of them.
lenses: [tests]
globalExclude:
  - '**/*.png'
roots:
  - src/
  - README.md

units:
  - id: core      # the core
    include:
      - src/core/**
      - "src/shared/one.py"   # quoted on purpose
      # the shared helpers core owns
      - src/shared/two.py
    exclude:
      - src/core/vendor/**
    lenses: [tests]
  - id: web
    include: [src/web/**, src/shared/three.py]
    lenses:
      - tests
"""

COVER_JSON = """{
  "_comment": "the review units",
  "lenses": {"tests": "t.md"},
  "globalExclude": ["**/*.png"],
  "roots": ["src/", "README.md"],
  "units": [
    {"id": "core", "include": [
        "src/core/**",
        "src/shared/one.py",
        "src/shared/two.py"
      ], "exclude": ["src/core/vendor/**"], "lenses": ["tests"]},
    {"id": "web", "include": ["src/web/**", "src/shared/three.py"], "lenses": ["tests"]}
  ]
}
"""

COVER_FILES = ["src/core/a.py", "src/core/b.py", "src/shared/one.py", "src/shared/two.py", "src/shared/three.py",
               "src/web/w.py", "src/web/x.py", "docs/notes.md"]


class CoverCase(unittest.TestCase):
    """A real temporary git repository with the units of COVER_YAML (or COVER_JSON) and COVER_FILES
    committed (`self.base`, the commit), the units read from its file as the command reads them."""

    UNITS_TEXT, UNITS_REL, FILES = COVER_YAML, ".claude/review/units.yaml", COVER_FILES

    def setUp(self):
        import tempfile
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        self.patches = [mock.patch.object(review, "ROOT", self.root), mock.patch.object(review, "_UNITS", []),
                        mock.patch.dict(os.environ, clean_env(), clear=True)]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)
        self.git("init", "-q", "-b", "main")
        self.write(self.UNITS_REL, self.UNITS_TEXT)
        for f in self.FILES:
            self.write(f, f"# {f}\n")
        self.base = self.commit()

    def git(self, *args: str) -> str:
        return review._git(*args, env=review._SNAPSHOT_ID).decode()

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD").strip()

    def units_text(self) -> str:
        return (self.root / self.UNITS_REL).read_bytes().decode()

    def include(self, uid: str) -> list[str]:
        from discipline import config  # noqa: PLC0415
        units = config.load("units", self.root, validate=False)["units"]
        return next(u["include"] for u in units if u["id"] == uid)

    def cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(PLUGIN / "bin" / "discipline"), "review", "cover", *args], cwd=self.root,
                              capture_output=True, text=True, env=clean_env())


class CoverRuleTest(CoverCase):
    """docs/proposals/tasks-cover-their-files.md §3.1, §3.2 over a table of layouts."""

    def test_the_rule_over_layouts(self):
        new = {
            # (new file): (unit, candidates, the words the reason has)
            "src/shared/four.py": ("core", [], "2 of 3 covered files in src/shared/ are in core"),  # a majority
            "src/top.py": (None, [], "no file in src/ or its parents up to src/ is in a unit"),
        }
        self.write("src/tied/a1.py", "")
        self.write("src/tied/b1.py", "")
        self.write("src/plain/sub/q.py", "")
        self.write(self.UNITS_REL, self.UNITS_TEXT.replace("      - src/shared/two.py\n",
                                                           "      - src/shared/two.py\n      - src/tied/a1.py\n")
                   .replace("src/shared/three.py]", "src/shared/three.py, src/tied/b1.py, src/plain/p.py]"))
        self.write("src/plain/p.py", "")
        new.update({
            "src/tied/c1.py": (None, ["core", "web"], "a tie in src/tied/: 1 of 2 covered files each in core and web"),
            "src/plain/sub/q.py": ("web", [], "1 of 1 covered files in src/plain/ are in web"),  # an empty folder defers
        })
        for f in new:
            self.write(f, "")
        by_folder = review.covered_by_folder(review.repo_files())
        for f, (uid, candidates, words) in new.items():
            with self.subTest(f):
                got = review.choose_unit(f, by_folder)
                self.assertEqual((got["unit"], got["candidates"]), (uid, candidates))
                self.assertIn(words, got["reason"])
        self.assertEqual(review.choose_unit("docs/notes.md")["reason"], "it is outside the roots")

    def test_the_root_folder_of_a_path(self):
        cases = {"src/a/b.py": "src", "README.md": "", "docs/x.md": None}
        for path, folder in cases.items():
            with self.subTest(path):
                self.assertEqual(review.root_folder(path), folder)
        with mock.patch.object(review, "UNITS", {"roots": ["src/", "src/lib/**", "app/*.py"], "units": []}, create=True):
            self.assertEqual(review.root_folder("src/lib/x/y.py"), "src/lib")
            self.assertEqual(review.root_folder("app/main.py"), "app")

    def test_a_new_folder_is_added_once_as_a_glob(self):
        self.write("src/shared/cases/one.yaml", "")
        self.write("src/shared/cases/deeper/two.yaml", "")
        result = review.cover()
        self.assertEqual([(r["file"], r["unit"], r["path"]) for r in result["added"]],
                         [("src/shared/cases/deeper/two.yaml", "core", "src/shared/cases/**"),
                          ("src/shared/cases/one.yaml", "core", "src/shared/cases/**")])
        self.assertEqual(self.include("core")[-1:], ["src/shared/cases/**"])
        self.assertEqual(review.uncovered(review.repo_files()), [])

    def test_a_file_beside_others_gets_its_exact_path_never_a_glob(self):
        # src/shared/ holds covered files: `src/shared/**` would match them too.
        self.write("src/shared/new.py", "")
        result = review.cover()
        self.assertEqual([r["path"] for r in result["added"]], ["src/shared/new.py"])

    def test_refusals_write_nothing(self):
        self.write("src/shared/new.py", "")
        self.write("src/logo.png", "")
        self.write("docs/more.md", "")
        before = self.units_text()
        cases = {"src/core/a.py": "it is already in unit 'core'", "src/logo.png": "the global exclude",
                 "docs/more.md": "it is outside the roots", "src/missing.py": "no such file"}
        for f, words in cases.items():
            with self.subTest(f):
                result = review.cover([f, "src/shared/new.py"])
                self.assertEqual(result["added"], [])
                self.assertEqual([r["file"] for r in result["refused"]], [f])
                self.assertIn(words, result["refused"][0]["reason"])
        result = review.cover(["src/shared/new.py"], unit="nope")
        self.assertIn("unknown unit 'nope' (the units: core, web)", result["refused"][0]["reason"])
        self.assertEqual(self.units_text(), before)

    def test_an_absolute_path_is_taken_as_its_repository_path_and_one_outside_is_refused(self):
        # Review finding review-loop#3: cover()'s absolute-path branches and the "git ignores it" refusal.
        import tempfile  # noqa: PLC0415
        self.write("src/shared/new.py", "")
        relative = review.cover(["src/shared/new.py"], dry_run=True)
        absolute = review.cover([str(self.root / "src/shared/new.py")], dry_run=True)
        self.assertEqual(absolute["refused"], [])
        self.assertEqual(absolute["added"], relative["added"])
        self.assertEqual([a["file"] for a in absolute["added"]], ["src/shared/new.py"])
        before = self.units_text()
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / "x.py").write_text("")
        result = review.cover([str(outside / "x.py"), "src/shared/new.py"])
        self.assertEqual(result["added"], [])
        self.assertEqual(result["refused"], [{"file": str(outside / "x.py"), "reason": "it is outside the repository"}])
        self.assertEqual(self.units_text(), before)

    def test_a_file_git_ignores_is_refused(self):
        self.write("src/.gitignore", "ignored.py\n")
        self.write("src/ignored.py", "")
        self.write("src/shared/new.py", "")
        before = self.units_text()
        result = review.cover(["src/ignored.py", "src/shared/new.py"])
        self.assertEqual(result["added"], [])
        self.assertEqual(result["refused"], [{"file": "src/ignored.py", "reason": "git ignores it"}])
        self.assertEqual(self.units_text(), before)

    def test_a_unit_whose_exclude_takes_the_file_back_leaves_it_open(self):
        self.write(self.UNITS_REL, self.UNITS_TEXT.replace("src/core/vendor/**", "src/shared/four.py"))
        self.write("src/shared/four.py", "")
        result = review.cover()
        self.assertEqual(result["added"], [])
        self.assertIn("its exclude leaves it out", result["open"][0]["reason"])


class CoverCommandTest(CoverCase):
    """`discipline review cover` (§3.3) on units.yaml, editing it in place."""

    def test_exactly_the_paths_are_appended_and_every_other_byte_kept(self):
        self.write("src/shared/four.py", "")
        self.write("src/web/forms/f.py", "")  # covered by src/web/** already
        self.write("src/tied/a1.py", "")
        out = self.cli("--dry-run")
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertEqual(self.units_text(), COVER_YAML, "--dry-run writes nothing")
        self.assertIn("src/shared/four.py: src/shared/four.py would be added to core (2 of 3 covered files in "
                      "src/shared/ are in core)", out.stdout)
        out = self.cli()
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("src/tied/a1.py: no unit chosen (no file in src/tied/ or its parents up to src/ is in a "
                      "unit); choose one: discipline review cover src/tied/a1.py --unit <id>", out.stdout)
        self.assertEqual(self.units_text(), COVER_YAML.replace(
            "      - src/shared/two.py\n", "      - src/shared/two.py\n      - src/shared/four.py\n"))
        out = self.cli("src/tied/a1.py", "--unit", "web")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("src/tied/a1.py: src/tied/** added to web (--unit)", out.stdout)
        self.assertIn("include: [src/web/**, src/shared/three.py, src/tied/**]\n", self.units_text())
        kept = self.units_text()
        out = self.cli()
        self.assertEqual((out.returncode, out.stdout), (0, "every file under the roots is in a unit\n"))
        self.assertEqual(self.units_text(), kept, "a second run changes nothing")

    def test_unit_overrides_the_rule_and_refusals_exit_2(self):
        self.write("src/shared/four.py", "")
        out = self.cli("src/shared/four.py", "--unit", "web", "--json")
        self.assertEqual(out.returncode, 0, out.stderr)
        import json
        self.assertEqual(json.loads(out.stdout)["added"], [{"file": "src/shared/four.py", "unit": "web",
                                                            "path": "src/shared/four.py", "reason": "--unit"}])
        kept = self.units_text()
        out = self.cli("src/shared/four.py", "--unit", "web")
        self.assertEqual(out.returncode, 2)
        self.assertIn("src/shared/four.py: refused: it is already in unit 'web'", out.stderr)
        self.assertIn("nothing written to .claude/review/units.yaml", out.stderr)
        out = self.cli("--unit", "nope")
        self.assertEqual(out.returncode, 2)
        self.assertIn("refused: unknown unit 'nope'", out.stderr)
        self.assertEqual(self.units_text(), kept)

    def test_a_tie_names_both_candidates(self):
        self.write(self.UNITS_REL, COVER_YAML.replace("src/shared/three.py]", "src/shared/three.py, src/shared/3b.py]"))
        self.write("src/shared/3b.py", "")
        self.write("src/shared/four.py", "")
        out = self.cli()
        self.assertEqual(out.returncode, 1)
        self.assertIn("a tie in src/shared/: 2 of 4 covered files each in core and web", out.stdout)
        self.assertIn("discipline review cover src/shared/four.py --unit <core|web>", out.stdout)

    def test_discipline_check_fails_before_and_passes_after(self):
        from test_team import Repo  # noqa: PLC0415
        r = Repo()
        self.addCleanup(shutil.rmtree, r.root, True)
        units = r.read_config("units")
        units["units"][0]["include"] = ["src/a.py", "src/b.py"]
        r.write_config("units", units)
        r.commit("explicit paths")
        r.write("src/c.py", "c = 1\n")
        before = r.run("check")
        self.assertNotEqual(before.returncode, 0)
        self.assertIn("files under the roots that no unit covers (add them to a unit): src/c.py", before.stdout)
        out = r.run("review", "cover")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("src/c.py: src/c.py added to core (2 of 2 covered files in src/ are in core)", out.stdout)
        after = r.run("check")
        self.assertEqual(after.returncode, 0, after.stdout + after.stderr)


class CoverJsonTest(CoverCase):
    """The same on the older units.json, edited in place."""

    UNITS_TEXT, UNITS_REL = COVER_JSON, ".claude/review/units.json"

    def test_exactly_the_paths_are_appended_and_every_other_byte_kept(self):
        self.write("src/shared/four.py", "")
        self.write("src/tied/a1.py", "")
        out = self.cli()
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertEqual(self.units_text(), COVER_JSON.replace('"src/shared/two.py"\n',
                                                               '"src/shared/two.py",\n        "src/shared/four.py"\n'))
        out = self.cli("src/tied/a1.py", "--unit", "web")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn('"include": ["src/web/**", "src/shared/three.py", "src/tied/**"]', self.units_text())
        kept = self.units_text()
        self.assertEqual(self.cli().returncode, 0)
        self.assertEqual(self.units_text(), kept, "a second run changes nothing")


class CoverConfigsInYamlShapeTest(CoverCase):
    """The regression: configs-in-yaml/01 added a module beside others, its test module and a new folder of
    test cases, none in a unit, and the build loop stopped for a person (2026-12-30). §3.1's examples: the
    unit with most modules in the folder takes each, and the new folder goes in as `<folder>/**`; the
    change passes `tasks.units_change_refusal` for a task that doesn't own the units."""

    UNITS_REL = ".claude/review/units.yaml"
    UNITS_TEXT = """\
lenses: [tests]
globalExclude: []
roots:
  - plugins/discipline/
units:
  - id: review-loop
    include:
      - plugins/discipline/src/discipline/review.py
      - plugins/discipline/tests/test_review.py
    lenses: [tests]
  - id: records
    include:
      - plugins/discipline/src/discipline/frontmatter.py
      - plugins/discipline/src/discipline/tasks.py
      - plugins/discipline/tests/test_frontmatter.py
      - plugins/discipline/tests/test_tasks.py
    lenses: [tests]
"""

    FILES = [f"plugins/discipline/{f}" for f in ("src/discipline/review.py", "src/discipline/frontmatter.py",
                                                 "src/discipline/tasks.py", "tests/test_review.py",
                                                 "tests/test_frontmatter.py", "tests/test_tasks.py")]

    def test_the_new_module_its_tests_and_its_cases_go_to_records(self):
        from discipline import tasks  # noqa: PLC0415
        added = ["plugins/discipline/src/discipline/yamlconf.py", "plugins/discipline/tests/test_yamlconf.py",
                 "plugins/discipline/tests/yaml_cases/case.yaml", "plugins/discipline/tests/yaml_cases/bad/tab.yaml"]
        for f in added:
            self.write(f, "")
        self.assertNotEqual(review.uncovered(review.repo_files()), [])
        result = review.cover(added)
        self.assertEqual((result["open"], result["refused"]), ([], []))
        self.assertEqual({r["unit"] for r in result["added"]}, {"records"})
        self.assertIn("2 of 3 covered files in plugins/discipline/src/discipline/ are in records",
                      result["added"][0]["reason"])
        self.assertEqual(self.include("records")[4:], ["plugins/discipline/src/discipline/yamlconf.py",
                                                       "plugins/discipline/tests/test_yamlconf.py",
                                                       "plugins/discipline/tests/yaml_cases/**"])
        self.assertEqual(review.uncovered(review.repo_files()), [])
        self.assertEqual(tasks.units_change_refusal(self.base, [*added, self.UNITS_REL]), "")


if __name__ == "__main__":
    unittest.main()
