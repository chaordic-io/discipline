"""Delivery as a pull or merge request (`forge.py`; docs/SPEC.md §6.9 "Delivery as a pull or merge request";
docs/proposals/node-worktrees-and-delivery.md §3.4): the remote URL parser over tricky inputs and a round trip,
the forge chosen from the host and `delivery.forge`, the push refusals, the checks in a word, the brief's
first line, the body from a fixed record set (golden), the records read from a real repository, and the
request node with fake `gh` and `glab` executables recording their arguments (create, edit, ready, view,
auto-merge), pushing to a real bare repository (E5: git is never mocked; only the forges' tools are faked,
as the runners' harnesses are).

`FakeForge` is shared with tests/test_run_build.py and tests/test_runstatus.py."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from discipline import forge  # noqa: E402
from test_team import clean_env  # noqa: E402

# The fake `gh` and `glab`: each call appended to $FAKE_FORGE_LOG as {tool, args}; the requests kept in
# $FAKE_FORGE_STATE ({requests: [...], checks, failOn}); the answers shaped as the real tools' (the JSON
# fields `gh pr view --json` and `glab mr view --output json` give, gh 2.108 and the GitLab API).
FAKE = r'''#!{python}
import json, os, sys
tool, args = os.path.basename(sys.argv[0]), sys.argv[1:]
state_file, log = os.environ["FAKE_FORGE_STATE"], os.environ["FAKE_FORGE_LOG"]
with open(log, "a") as fh:
    fh.write(json.dumps({"tool": tool, "args": args}) + "\n")
state = json.load(open(state_file)) if os.path.exists(state_file) else {}
reqs = state.setdefault("requests", [])
if " ".join(args[:2]) in state.get("failOn", []):
    sys.stderr.write("HTTP 401: Bad credentials\n")
    sys.exit(1)

def opt(name, default=None):
    return args[args.index(name) + 1] if name in args else default

def save():
    json.dump(state, open(state_file, "w"))

def find(n):
    return next(r for r in reqs if r["number"] == int(n))

verb = " ".join(args[:2])
if tool == "gh":
    if verb == "pr list":
        rows = [r for r in reqs if r["head"] == opt("--head") and r["base"] == opt("--base") and r["state"] == "open"]
        print(json.dumps([{"number": r["number"], "url": r["url"], "isDraft": r["draft"]} for r in rows]))
    elif verb == "pr create":
        n = len(reqs) + 1
        reqs.append({"number": n, "head": opt("--head"), "base": opt("--base"), "title": opt("--title"),
                     "body": open(opt("--body-file")).read(), "draft": "--draft" in args, "state": "open",
                     "url": f"https://github.com/o/r/pull/{n}", "auto": None})
        save()
        print(f"https://github.com/o/r/pull/{n}")
    elif verb == "pr edit":
        r = find(args[2])
        r.update(title=opt("--title"), body=open(opt("--body-file")).read())
        save()
    elif verb == "pr ready":
        find(args[2])["draft"] = False
        save()
    elif verb == "pr merge":
        find(args[2])["auto"] = [a for a in args[3:] if a != "--auto"]
        save()
    elif verb == "pr view":
        r = find(args[2])
        print(json.dumps({"number": r["number"], "url": r["url"], "state": r["state"].upper(), "isDraft": r["draft"],
                          "mergeStateStatus": "BLOCKED", "statusCheckRollup": state.get("checks", []),
                          "autoMergeRequest": {"mergeMethod": "SQUASH"} if r["auto"] is not None else None}))
    else:
        sys.exit(2)
else:
    if verb == "mr list":
        rows = [r for r in reqs if r["head"] == opt("--source-branch") and r["base"] == opt("--target-branch")
                and r["state"] == "open"]
        print(json.dumps([{"iid": r["number"], "web_url": r["url"], "draft": r["draft"], "state": "opened"} for r in rows]))
    elif verb == "mr create":
        n = len(reqs) + 1
        reqs.append({"number": n, "head": opt("--source-branch"), "base": opt("--target-branch"), "title": opt("--title"),
                     "body": opt("--description"), "draft": "--draft" in args, "state": "open",
                     "url": f"https://gitlab.com/o/r/-/merge_requests/{n}", "auto": None})
        save()
        print(f"Creating merge request for {opt('--source-branch')} into {opt('--target-branch')} in o/r\n\n"
              f"!{n} {opt('--title')} ({opt('--source-branch')})\n https://gitlab.com/o/r/-/merge_requests/{n}\n")
    elif verb == "mr update":
        r = find(args[2])
        if "--ready" in args:
            r["draft"] = False
        if "--title" in args:
            r.update(title=opt("--title"), body=opt("--description"))
        save()
    elif verb == "mr merge":
        find(args[2])["auto"] = [a for a in args[3:] if a not in ("--auto-merge", "--yes")]
        save()
    elif verb == "mr view":
        r = find(args[2])
        print(json.dumps({"iid": r["number"], "web_url": r["url"], "state": {"open": "opened"}.get(r["state"], r["state"]),
                          "draft": r["draft"], "detailed_merge_status": "ci_still_running",
                          "head_pipeline": state.get("pipeline"), "merge_when_pipeline_succeeds": r["auto"] is not None}))
    else:
        sys.exit(2)
'''


class FakeForge:
    """Fake `gh` and `glab` on PATH (while `start()`ed), a JSON state of their requests and a log of their calls."""

    def __init__(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="fake-forge-"))
        for tool in ("gh", "glab"):
            path = self.dir / "bin" / tool
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(FAKE.replace("{python}", sys.executable))
            path.chmod(0o755)
        self.state_file, self.log_file = self.dir / "state.json", self.dir / "calls.jsonl"
        self.patch = mock.patch.dict(os.environ, {"PATH": f"{self.dir / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
                                                  "FAKE_FORGE_STATE": str(self.state_file),
                                                  "FAKE_FORGE_LOG": str(self.log_file)})

    def start(self) -> "FakeForge":
        self.patch.start()
        return self

    def close(self) -> None:
        self.patch.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def calls(self) -> list[dict]:
        return [json.loads(x) for x in self.log_file.read_text().splitlines()] if self.log_file.is_file() else []

    def verbs(self) -> list[str]:
        return [" ".join([c["tool"], *c["args"][:2]]) for c in self.calls()]

    def state(self) -> dict:
        return json.loads(self.state_file.read_text()) if self.state_file.is_file() else {}

    def set(self, **fields) -> None:
        self.state_file.write_text(json.dumps({**self.state(), **fields}))

    def requests(self) -> list[dict]:
        return self.state().get("requests") or []


def git(cwd, *args, check=True) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True, env=clean_env()).stdout


def with_remote(test: unittest.TestCase, root: Path, url: str = "https://github.com/o/r.git") -> Path:
    """A bare repository `origin` of `root`, reached through `url` (`url.<bare>.insteadOf`), so the forge is
    read from `url`'s host while pushes go to the bare repository (removed after `test`). Returns its path."""
    bare = Path(tempfile.mkdtemp(prefix="remote-")) / "r.git"
    test.addCleanup(shutil.rmtree, bare.parent, True)
    git(bare.parent, "init", "-q", "--bare", "-b", "main", str(bare))
    git(root, "remote", "add", "origin", url)
    git(root, "config", f"url.{bare}.insteadOf", url)
    git(root, "push", "-q", "origin", "main")
    return bare


def heads(bare: Path) -> list[str]:
    return git(bare, "for-each-ref", "--format=%(refname)", "refs/heads").split()


RECORD = {
    "run": "20270101-120000-0001", "branch": "discipline/run/20270101-120000-0001", "target": "main", "proposal": "",
    "proposalTitle": "",
    "tasks": [{"id": "invoicing/01", "title": "Numbers", "brief": "Invoice numbers without gaps."},
              {"id": "invoicing/02", "title": "Pages", "brief": ""}],
    "gates": [{"commit": "0123456789ab", "subject": "Numbers", "verified": "gate"},
              {"commit": "ba9876543210", "subject": "Pages", "verified": "gate (cached)"}],
    "assumptions": [{"id": "invoicing#a3", "question": "Gaps in numbers?", "task": "invoicing/01"}],
    "review": {"runs": 1, "counts": {"found": 3, "fixed": 2, "rejected": 1, "open": 0, "questions": 1, "assumed": 1}},
    "cost": 1.5, "seconds": 3725.0, "waiting": [],
}

GOLDEN = """Run `20270101-120000-0001`, from `discipline/run/20270101-120000-0001` into `main`.

## Tasks

- **invoicing/01** Numbers: Invoice numbers without gaps.
- **invoicing/02** Pages

## Review

- 3 findings: 2 fixed, 1 rejected, 0 open; 1 questions, 1 built on an assumption

## Assumptions built

- invoicing#a3 (invoicing/01): Gaps in numbers?

## Gate

- `0123456789ab` Numbers: Verified: gate
- `ba9876543210` Pages: Verified: gate (cached)

## Cost and time

- cost $1.50, time 1 h 2 min (run `20270101-120000-0001`)

Written by discipline from the run's records; a person merges it unless `delivery.autoMerge` is true.
"""


class ParseTest(unittest.TestCase):
    def test_remote_urls(self):
        cases = {
            "https://github.com/o/r.git": ("github.com", "o/r"),
            "https://GitHub.com/o/r": ("github.com", "o/r"),
            "https://user:tok@gitlab.com/group/sub/r.git/": ("gitlab.com", "group/sub/r"),
            "http://gitlab.example.com:8080/g/r.git": ("gitlab.example.com", "g/r"),
            "ssh://git@github.com:22/o/r.git": ("github.com", "o/r"),
            "git+ssh://git@gitlab.com/g/r": ("gitlab.com", "g/r"),
            "git://github.com/o/r.git": ("github.com", "o/r"),
            "git@github.com:o/r.git": ("github.com", "o/r"),
            "github.com:o/r": ("github.com", "o/r"),
            "git@[::1]:o/r.git": ("::1", "o/r"),
            "  git@gitlab.com:g/r.git\n": ("gitlab.com", "g/r"),
            "/srv/git/r.git": ("", "/srv/git/r.git"),
            "../r": ("", "../r"),
            "./a:b": ("", "./a:b"),
            "~/r.git": ("", "~/r.git"),
            "C:\\repos\\r": ("", "C:\\repos\\r"),
            "file:///srv/r.git": ("", "/srv/r.git"),
            "": ("", ""),
        }
        for url, want in cases.items():
            self.assertEqual(forge.parse_remote(url), want, url)

    def test_every_form_of_a_remote_reads_back_its_host_and_path(self):
        """Round trip: a host and a path written in each URL form git accepts parse back to themselves."""
        hosts = ["github.com", "gitlab.com", "git.example.org", "a-b.c0.io"]
        paths = ["o/r", "group/sub/r", "o/r.name", "O_1/r-2"]
        forms = ["https://{h}/{p}.git", "https://{h}/{p}", "ssh://git@{h}/{p}.git", "ssh://{h}:2222/{p}",
                 "git@{h}:{p}.git", "{h}:{p}", "http://u:pw@{h}:80/{p}/"]
        for h in hosts:
            for p in paths:
                for f in forms:
                    url = f.format(h=h, p=p)
                    self.assertEqual(forge.parse_remote(url), (h, p), url)

    def test_the_forge_from_the_host_and_the_override(self):
        self.assertEqual(forge.forge_for("github.com"), "github")
        self.assertEqual(forge.forge_for("gitlab.com", "github"), "gitlab", "a known host wins over the override")
        self.assertEqual(forge.forge_for("git.corp.example"), "")
        self.assertEqual(forge.forge_for("git.corp.example", "gitlab"), "gitlab")
        self.assertEqual(forge.forge_for("git.corp.example", "bitbucket"), "")
        self.assertEqual(forge.forge_for("", True), "")

    def test_push_refusals(self):
        self.assertIn("commits.push: agent", forge.push_refusal("discipline/run/x", "main", "main", False))
        self.assertEqual(forge.push_refusal("discipline/run/x", "main", "main", True), "")
        self.assertEqual(forge.push_refusal("discipline/proposal/p", "main", "", True), "")
        for branch, target, default in [("main", "main", "main"), ("discipline/run/x", "discipline/run/x", "main"),
                                        ("discipline/x", "main", "discipline/x"), ("feature", "main", "main"),
                                        ("discipline/", "main", "main")]:
            self.assertIn("is not a branch a request pushes", forge.push_refusal(branch, target, default, True), branch)

    def test_checks_in_a_word(self):
        ok = {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS"}
        self.assertEqual(forge.gh_checks([]), "none")
        self.assertEqual(forge.gh_checks(None), "none")
        self.assertEqual(forge.gh_checks([ok, {**ok, "conclusion": "SKIPPED"}]), "passing")
        self.assertEqual(forge.gh_checks([ok, {**ok, "status": "IN_PROGRESS", "conclusion": ""}]), "pending")
        self.assertEqual(forge.gh_checks([ok, {**ok, "conclusion": "FAILURE"}, {**ok, "status": "QUEUED"}]), "failing")
        self.assertEqual(forge.gh_checks([{"__typename": "StatusContext", "state": "PENDING"}]), "pending")
        self.assertEqual(forge.gh_checks([{"__typename": "StatusContext", "state": "ERROR"}, ok]), "failing")
        self.assertEqual(forge.gh_checks(["junk"]), "none")
        self.assertEqual([forge.gl_checks(s) for s in (None, "success", "failed", "running", "canceled", "manual")],
                         ["none", "passing", "failing", "pending", "failing", "passing"])

    def test_the_brief_s_first_line(self):
        text = "# T\n\n## Brief\n\n<!-- a comment\nover lines -->\n<!-- one -->\n  First line of it.\nSecond.\n"
        self.assertEqual(forge.brief_line(text), "First line of it.")
        self.assertEqual(forge.brief_line("## Brief\n\n## Tests\nx\n"), "", "an empty brief")
        self.assertEqual(forge.brief_line("no brief\n"), "")
        self.assertEqual(forge.brief_line("## Briefly\nnot it\n## Brief\nit\n"), "it")

    def test_the_body_from_a_fixed_record_set(self):
        self.assertEqual(forge.body(RECORD), GOLDEN)
        self.assertEqual(forge.title(RECORD), "Run 20270101-120000-0001: invoicing/01, invoicing/02")
        one = {**RECORD, "tasks": RECORD["tasks"][:1]}
        self.assertEqual(forge.title(one), "invoicing/01: Numbers")
        empty = forge.body({**RECORD, "tasks": [], "gates": [], "assumptions": [], "review": {}, "cost": None, "seconds": None})
        for line in ("- none committed yet", "- no review ran in this run", "- none\n", "no commit carries",
                     "cost unknown, time unknown"):
            self.assertIn(line, empty)
        proposal = {**RECORD, "proposal": "invoicing", "proposalTitle": "Invoicing", "branch": "discipline/proposal/invoicing",
                    "waiting": ["invoicing/03 is ready"]}
        self.assertEqual(forge.title(proposal), "Invoicing")
        text = forge.body(proposal)
        self.assertTrue(text.startswith("Proposal `invoicing`, from `discipline/proposal/invoicing` into `main`.\n\n"
                                        "**Not ready yet:** the proposal's last task isn't done:\n- invoicing/03 is ready\n"), text)

    def test_state_text(self):
        self.assertEqual(forge.state_text({"forge": "github", "number": 4, "state": "open", "checks": "passing",
                                           "autoMerge": True, "url": "https://x/4"}),
                         "pull request #4 (open, checks passing, merges itself) https://x/4")
        self.assertEqual(forge.state_text({"forge": "gitlab", "number": 7, "state": "merged", "draft": False}),
                         "merge request !7 (merged)")
        self.assertEqual(forge.state_text({"forge": "github", "number": 1, "state": "open", "draft": True}),
                         "pull request #1 (open, draft, checks none)")


class RequestTest(unittest.TestCase):
    """The request node against a real repository and a bare remote, with the fake forge tools."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, clean_env(), clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.fake = FakeForge().start()
        self.addCleanup(self.fake.close)
        self.root = Path(tempfile.mkdtemp(prefix="forge-repo-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        git(self.root, "init", "-q", "-b", "main")
        for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"), ("commit.gpgsign", "false")):
            git(self.root, "config", k, v)
        self.write("docs/tasks/invoicing/01-numbers.md",
                   "---\ntitle: Numbers\nproposal: docs/proposals/invoicing.md\nstatus: built\n---\n\n## Brief\n\n"
                   "<!-- what to build -->\nInvoice numbers without gaps.\nMore.\n")
        self.write("docs/proposals/invoicing.md", "---\ntitle: 'Invoicing:   numbers and pages'\nstatus: building\n---\n")
        self.write("README.md", "r\n")
        self.commit("set up")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, message):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", message)

    def branch_with_a_task(self, branch="discipline/run/r1"):
        git(self.root, "checkout", "-q", "-b", branch)
        self.write("src/numbers.py", "n = 1\n")
        self.write("docs/assumptions/invoicing.md",
                   "# Assumptions\n\n## Open\n\n- [ ] **A1. Gaps in numbers?** — built (task invoicing/01 · src/numbers.py)\n"
                   "  - [ ] Allow\n- [ ] **A2. Other?** — built (task invoicing/09 · x)\n")
        self.commit("Numbers\n\nTask: invoicing/01\nProposal: invoicing\nVerified: gate")
        self.write("src/more.py", "m = 1\n")
        self.commit("Record run r1\n\nVerified: none (records only)")
        git(self.root, "checkout", "-q", "main")

    def test_the_records_read_from_the_branch(self):
        self.branch_with_a_task()
        rec = forge.gather(self.root, "discipline/run/r1", "main", run="r1", reviews=[{"counts": {"found": 2, "fixed": 1}},
                                                                                    {"counts": {"fixed": 1, "open": True}}],
                           cost=0.25, seconds=61)
        self.assertEqual(rec["tasks"], [{"id": "invoicing/01", "title": "Numbers", "brief": "Invoice numbers without gaps."}])
        self.assertEqual([(g["subject"], g["verified"]) for g in rec["gates"]],
                         [("Numbers", "gate"), ("Record run r1", "none (records only)")])
        self.assertEqual(rec["assumptions"], [{"id": "invoicing#a1", "question": "Gaps in numbers?", "task": "invoicing/01"}])
        self.assertEqual(rec["review"], {"runs": 2, "counts": {"found": 2, "fixed": 2}}, "a non-number count is left out")
        rec = forge.gather(self.root, "discipline/run/r1", "main", proposal="invoicing")
        self.assertEqual(rec["proposalTitle"], "Invoicing: numbers and pages")
        self.assertEqual(forge.title(rec), "Invoicing: numbers and pages")

    def test_a_pull_request_is_created_then_edited_then_set_to_merge_itself(self):
        bare = with_remote(self, self.root)
        self.branch_with_a_task()
        rec = forge.gather(self.root, "discipline/run/r1", "main", run="r1")
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec, agents_push=True)
        self.assertEqual((out["state"], out["forge"], out["number"], out["created"], out["how"]),
                         ("delivered", "github", 1, True, "pull request"), out)
        self.assertEqual(out["url"], "https://github.com/o/r/pull/1")
        self.assertEqual(out["request"], {"forge": "github", "number": 1, "url": "https://github.com/o/r/pull/1", "state": "open",
                                          "draft": False, "checks": "none", "autoMerge": False, "mergeable": "blocked"})
        # Pushed: the run's branch, under its own name, and nothing else (the target is as it was).
        self.assertEqual(heads(bare), ["refs/heads/discipline/run/r1", "refs/heads/main"])
        self.assertEqual(git(bare, "rev-parse", "discipline/run/r1"), git(self.root, "rev-parse", "discipline/run/r1"))
        calls = self.fake.calls()
        self.assertEqual(calls[0], {"tool": "gh", "args": ["pr", "list", "--head", "discipline/run/r1", "--base", "main",
                                                           "--state", "open", "--json", "number,url,isDraft"]})
        create = calls[1]["args"]
        self.assertEqual(create[:9], ["pr", "create", "--base", "main", "--head", "discipline/run/r1", "--title",
                                      "invoicing/01: Numbers", "--body-file"])
        self.assertEqual(len(create), 9 + 1, "not a draft")
        self.assertEqual(self.fake.requests()[0]["body"], forge.body(rec))
        self.assertEqual(calls[2]["args"], ["pr", "view", "1", "--json", forge.GH_FIELDS])
        # The second time: edited, not created again; then set to merge itself by integrate's method.
        self.fake.set(checks=[{"__typename": "CheckRun", "status": "COMPLETED", "conclusion": "SUCCESS"}])
        rec2 = {**rec, "cost": 2.0}
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec2, agents_push=True, auto=True,
                                    integrate="squash")
        self.assertEqual((out["state"], out["number"], out["created"], out["autoMerge"]), ("delivered", 1, False, "squash"))
        self.assertEqual(self.fake.verbs()[3:], ["gh pr list", "gh pr edit", "gh pr merge", "gh pr view"])
        edit = self.fake.calls()[4]["args"]
        self.assertEqual(edit[:5], ["pr", "edit", "1", "--title", "invoicing/01: Numbers"])
        self.assertEqual(self.fake.calls()[5]["args"], ["pr", "merge", "1", "--auto", "--squash"])
        self.assertEqual(len(self.fake.requests()), 1)
        self.assertIn("cost $2.00", self.fake.requests()[0]["body"])
        self.assertEqual((out["request"]["checks"], out["request"]["autoMerge"]), ("passing", True))

    def test_a_draft_is_marked_ready_once_the_proposal_is_done(self):
        with_remote(self, self.root)
        self.branch_with_a_task("discipline/proposal/invoicing")
        rec = forge.gather(self.root, "discipline/proposal/invoicing", "main", proposal="invoicing", waiting=["invoicing/02 is ready"])
        out = forge.deliver_request(self.root, "discipline/proposal/invoicing", "main", rec, agents_push=True, ready=False,
                                    auto=True, integrate="squash")
        self.assertEqual((out["state"], out["request"]["draft"]), ("delivered", True))
        self.assertIn("--draft", self.fake.calls()[1]["args"])
        self.assertNotIn("gh pr merge", self.fake.verbs(), "a draft never merges itself")
        out = forge.deliver_request(self.root, "discipline/proposal/invoicing", "main", {**rec, "waiting": []}, agents_push=True,
                                    auto=True, integrate="squash")
        self.assertEqual(self.fake.verbs()[3:], ["gh pr list", "gh pr edit", "gh pr ready", "gh pr merge", "gh pr view"])
        self.assertEqual((out["request"]["draft"], out["request"]["autoMerge"]), (False, True))

    def test_a_merge_request_through_glab(self):
        bare = with_remote(self, self.root, "git@gitlab.com:g/r.git")
        self.branch_with_a_task()
        rec = forge.gather(self.root, "discipline/run/r1", "main", run="r1")
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec, agents_push=True, auto=True, integrate="rebase")
        self.assertEqual((out["state"], out["forge"], out["number"], out["how"], out["url"]),
                         ("delivered", "gitlab", 1, "merge request", "https://gitlab.com/o/r/-/merge_requests/1"), out)
        self.assertIn("refs/heads/discipline/run/r1", heads(bare))
        calls = self.fake.calls()
        self.assertEqual(calls[0]["args"], ["mr", "list", "--source-branch", "discipline/run/r1", "--target-branch", "main",
                                            "--output", "json"])
        self.assertEqual(calls[1]["args"], ["mr", "create", "--source-branch", "discipline/run/r1", "--target-branch", "main",
                                            "--title", "invoicing/01: Numbers", "--description", forge.body(rec), "--yes"])
        self.assertEqual(calls[2]["args"], ["mr", "merge", "1", "--auto-merge", "--yes", "--rebase"])
        self.assertEqual(calls[3]["args"], ["mr", "view", "1", "--output", "json"])
        self.assertEqual(out["request"]["state"], "open")
        self.assertEqual(out["request"]["autoMerge"], True)
        self.fake.set(pipeline={"status": "failed"})
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec, agents_push=True)
        self.assertEqual(self.fake.verbs()[4:], ["glab mr list", "glab mr update", "glab mr view"])
        self.assertEqual(self.fake.calls()[5]["args"][:5], ["mr", "update", "1", "--title", "invoicing/01: Numbers"])
        self.assertEqual(out["request"]["checks"], "failing")
        # merge by default is glab's own method (no flag)
        forge.auto_merge(self.root, "gitlab", 1, "merge")
        self.assertEqual(self.fake.calls()[-1]["args"], ["mr", "merge", "1", "--auto-merge", "--yes"])

    def test_a_merge_queue_is_entered_through_auto_merge_on_both_forges(self):
        """`queue: merge-queue` (§3.4, §Q-a 6, 7): GitHub's `gh pr merge --auto` with no method flag (the queue sets
        it; gh 2.108's help), GitLab's the same `glab mr merge --auto-merge` (its merge trains take auto-merge)."""
        with_remote(self, self.root)
        self.branch_with_a_task()
        rec = forge.gather(self.root, "discipline/run/r1", "main", run="r1")
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec, agents_push=True, auto=True,
                                    integrate="squash", queue="merge-queue")
        self.assertEqual((out["state"], out["queue"], out["autoMerge"]), ("delivered", "merge-queue", "squash"), out)
        self.assertEqual(self.fake.calls()[2]["args"], ["pr", "merge", "1", "--auto"])
        self.assertIn("enters the queue once its checks pass", self.fake.requests()[0]["body"])
        self.assertTrue(out["request"]["autoMerge"])
        # GitLab: a merge train takes the request through auto-merge, with integrate's method as without a queue.
        forge.auto_merge(self.root, "gitlab", 1, "squash", "merge-queue")
        self.assertEqual(self.fake.calls()[-1], {"tool": "glab", "args": ["mr", "merge", "1", "--auto-merge", "--yes", "--squash"]})
        forge.auto_merge(self.root, "github", 1, "rebase", "local")
        self.assertEqual(self.fake.calls()[-1]["args"], ["pr", "merge", "1", "--auto", "--rebase"], "no queue: the method")

    def test_a_merge_train_through_glab_and_the_queue_read_from_the_settings(self):
        with_remote(self, self.root, "git@gitlab.com:g/r.git")
        self.write(".claude/review/project.yaml", "delivery:\n  via: pr\n  queue: merge-queue\n  autoMerge: true\n")
        self.commit("settings")
        self.branch_with_a_task()
        rec = forge.gather(self.root, "discipline/run/r1", "main", run="r1")
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec, agents_push=True, auto=True,
                                    integrate="merge")
        self.assertEqual((out["state"], out["forge"], out["queue"]), ("delivered", "gitlab", "merge-queue"), out)
        self.assertEqual(self.fake.calls()[2]["args"], ["mr", "merge", "1", "--auto-merge", "--yes"])
        self.assertIn("a merge train on GitLab", self.fake.requests()[0]["body"])

    def test_a_queue_without_auto_merge_waits_for_a_person(self):
        with_remote(self, self.root)
        self.branch_with_a_task()
        rec = forge.gather(self.root, "discipline/run/r1", "main", run="r1")
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", rec, agents_push=True, queue="merge-queue")
        self.assertEqual(out["state"], "delivered")
        self.assertNotIn("gh pr merge", self.fake.verbs(), "nothing enqueues it")
        self.assertIn("a person adds it (`delivery.autoMerge` is off)", self.fake.requests()[0]["body"])
        self.assertEqual(forge.project_queue(self.root), "local", "no settings: no queue")

    def test_without_agents_pushing_nothing_is_pushed_and_no_forge_is_called(self):
        bare = with_remote(self, self.root)
        self.branch_with_a_task()
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", {"tasks": []}, agents_push=False)
        self.assertEqual(out["state"], "stopped")
        self.assertIn("needs `commits.push: agent`", out["reason"])
        self.assertEqual((heads(bare), self.fake.calls()), (["refs/heads/main"], []))

    def test_the_target_and_the_default_branch_are_never_pushed(self):
        bare = with_remote(self, self.root)
        git(self.root, "fetch", "-q", "origin")
        git(self.root, "remote", "set-head", "origin", "main")
        before = git(bare, "rev-parse", "main")
        self.write("x.py", "x = 1\n")
        self.commit("on main")
        for branch, target in (("main", "release"), ("discipline/run/r1", "discipline/run/r1")):
            out = forge.deliver_request(self.root, branch, target, {"tasks": []}, agents_push=True)
            self.assertIn("is not a branch a request pushes", out["reason"], branch)
        self.assertEqual((git(bare, "rev-parse", "main"), self.fake.calls()), (before, []))

    def test_an_unknown_host_needs_delivery_forge(self):
        bare = with_remote(self, self.root, "https://git.corp.example/o/r.git")
        self.branch_with_a_task()
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", {"tasks": []}, agents_push=True)
        self.assertEqual(out["state"], "stopped")
        self.assertIn("neither github.com nor gitlab.com: set `delivery.forge`", out["reason"])
        self.assertEqual((heads(bare), self.fake.calls()), (["refs/heads/main"], []))
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", {"tasks": []}, agents_push=True, override="gitlab")
        self.assertEqual((out["state"], out["forge"]), ("delivered", "gitlab"), out)

    def test_no_remote_a_failing_tool_and_a_missing_one_stop_with_the_reason(self):
        self.branch_with_a_task()
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", {"tasks": []}, agents_push=True)
        self.assertEqual((out["state"], out["reason"]), ("stopped", "no git remote to push the request's branch to"))
        with_remote(self, self.root)
        self.fake.set(failOn=["pr list"])
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", {"tasks": []}, agents_push=True)
        self.assertIn("`gh pr list` failed: HTTP 401: Bad credentials", out["reason"])
        with mock.patch.dict(os.environ, {"PATH": "/nonexistent"}):
            with self.assertRaises(forge.ForgeError) as e:
                forge.view(self.root, "gitlab", 1)
        self.assertIn("`glab` is not installed", str(e.exception))

    def test_a_rejected_push_stops_the_request(self):
        bare = with_remote(self, self.root)
        self.branch_with_a_task()
        # The remote's branch has moved on to something else: a push that isn't a fast-forward is refused, never forced.
        other = Path(tempfile.mkdtemp(prefix="other-"))
        self.addCleanup(shutil.rmtree, other, True)
        git(other, "clone", "-q", str(bare), "c")
        c = other / "c"
        for k, v in (("user.email", "o@example.invalid"), ("user.name", "o")):
            git(c, "config", k, v)
        git(c, "checkout", "-q", "-b", "discipline/run/r1")
        (c / "theirs").write_text("t\n")
        git(c, "add", "-A")
        git(c, "commit", "-q", "-m", "theirs")
        git(c, "push", "-q", "origin", "discipline/run/r1")
        theirs = git(bare, "rev-parse", "discipline/run/r1")
        out = forge.deliver_request(self.root, "discipline/run/r1", "main", {"tasks": []}, agents_push=True)
        self.assertEqual(out["state"], "stopped")
        self.assertIn("could not push discipline/run/r1", out["reason"])
        self.assertEqual((git(bare, "rev-parse", "discipline/run/r1"), self.fake.calls()), (theirs, []))


if __name__ == "__main__":
    unittest.main()
