"""The gate checks: `discipline check`.

Run by every project's gate (locally and in CI). Problems fail the gate; warnings are printed and
don't. Each check reads only the project's own files:

- the configs (`.agents/profile.yaml`, `.discipline/project.yaml`, `.discipline/units.yaml`): each
  readable, one file per config (a YAML file and its older JSON file both present is a problem), and
  matching its schema (`discipline.config`: a value of the wrong type is a problem naming the file, the
  line and the key; for a setting whose reader falls back on a malformed value, and for a key the schema
  doesn't know, a warning); a config still in the older JSON format is a warning (run
  `discipline config migrate`);
- review units: every file under `roots` belongs to exactly one unit, unit IDs are unique, every lens a
  unit uses is configured, `context` names only lenses the unit uses, `human` (a unit that always needs
  a person before an agent commits a change to it), when set, is true or false;
- the profile: once filled in, the units' lenses are exactly the ones it
  selects, and each custom lens's checklist exists (one without a review-context section is a warning);
  a profile set up with an older discipline version is a warning (run /discipline:upgrade);
- spec rules (`specRules` in the profile): every rule in the spec is named by a test;
- AI evals (`ai`/`aiEvals` in the profile): every prompt has its eval set and facets;
- overlays (`.agents/overlays/`): each is named after a lens, `builder` or a skill (one over 60 lines
  is a warning);
- the decision log: docs/DECISIONS.md is the current index of docs/decisions/ (and each decision has
  an Area, a warning);
- assumptions (docs/assumptions/): open ones, answered ones to process, ones to discuss, unclear answers,
  and spec markers naming no open item (warnings: a question waiting for a person never fails the gate);
- project settings: `affectedGate`, when set, is a command (a string);
  `smoke`, when set, is a command or {"command": a string, "timeout": a positive number of seconds};
- runners (the DAG runner's `runners:` and `run:` in the project settings): their types (the schema), a
  runner or role the mapping names that doesn't exist, and a role its runner can't meet (no schema
  enforcement, no read-only tools for a read-only role, or a runner refused here) are problems;
- delivery (the project settings' `delivery:`): the combinations that can't work are the schema's problems
  (`config.delivery_issues`: `queue: merge-queue` without `via: pr`, ...); a merge queue with `autoMerge` off
  is a warning there too (a run's request then waits for a person to enqueue it);
- pipelines (`.discipline/pipelines/build.yaml` and `review.yaml`, when they exist): the fixed rules of
  `discipline.pipelines` (a known version and stage kinds, every required stage once and in order, `commit`
  after `verify` and `review`, no writing role read-only and no read-only role given write, only accepted
  proposals, every role's runner able to do it) are problems; a key a pipeline doesn't read is a warning;
- tasks (docs/tasks/): readable front matter, a known status, an existing proposal and dependencies, no
  dependency cycle, no two building tasks owning the same paths; blocked tasks, tasks waiting for a
  person's approval and proposals whose status disagrees with their tasks are warnings;
- proposals (docs/proposals/): an accepted one without tasks that names no one in `accepted-by`, one the
  build loop will write tasks for (`toSlice` of `discipline build plan`), and a returned one, with the
  first line of its "Returned" section (warnings);
- commits: `commits.by` and `commits.push` in the project settings agree with the policy
  `.agents/WORKING.md` "Git" states ("The user commits": user, user; "Agents commit as the user":
  agent, user; "Agents commit and push": agent, agent), and are one of their values; since
  `commits.since`, commits without `Task:` or `Proposal:` trailers (warnings: a small fix outside any
  task is legitimate), and commits without a `Verified:` line (warnings; `none (<reason>)` counts as
  one); a policy that lets agents commit with no `commits` setting is a warning;
- work files: on the default branch, work files of merged branches left behind (warnings);
- handover budgets: files every session reads that have grown past their budget (warnings);
- layout (`discipline.paths`): a config or the review records in both their new and their pre-0.9 place is a
  problem; a repository still reading a location from its pre-0.9 place gets one warning that it uses the
  pre-0.9 layout (read there through 0.9.x).
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import (__version__, ai_evals, assumptions, build, config, decisions, handover, lenses, overlays, pipelines,
               paths, proposals, review, runners, spec_rules, tasks, work)


def _older(a: str, b: str) -> bool:
    def parts(v: str) -> tuple:
        return tuple(int(x) if x.isdigit() else 0 for x in v.split(".")[:3])
    return parts(a) < parts(b)


@dataclass
class Result:
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def section(self, name: str, problems: list[str] = (), warnings: list[str] = ()) -> None:
        self.problems += [f"{name}: {p}" for p in problems]
        self.warnings += [f"{name}: {w}" for w in warnings]


def check_units(units: dict, files: list[str]) -> list[str]:
    out = []
    if not units.get("units"):
        return [f"no review units configured in {config.rel('units', review.ROOT)} (run /discipline:bootstrap)"]
    ids = [u["id"] for u in units["units"]]
    out += [f"unit id {i!r} is used more than once" for i in sorted({i for i in ids if ids.count(i) > 1})]
    for u in units["units"]:
        own = u.get("lenses") or []  # a unit without `lenses` is the units schema's problem (`config`)
        unknown = [l for l in own if l not in lenses.names(units)]
        if unknown:
            out.append(f"unit {u['id']} uses lenses that are not configured: {unknown}")
        stray = [l for l in (u.get("context") or {}) if l not in own]
        if stray:
            out.append(f"unit {u['id']} has context for lenses it does not use: {stray}")
        # `human` must be true or false: the units schema's check (`config`), reported with the units.
    for f in files:
        owners = [u["id"] for u in units["units"] if review.unit_files(u, [f])]
        if len(owners) > 1:
            out.append(f"{f} belongs to several units: {owners}")
    uncovered = review.uncovered(files)
    if uncovered:
        more = f" (and {len(uncovered) - 20} more)" if len(uncovered) > 20 else ""
        out.append(f"files under the roots that no unit covers (add them to a unit): {', '.join(uncovered[:20])}{more}")
    return out


# How many commits a commit warning of `discipline check` lists before it says " …".
SHAS_SHOWN = 10


def _commits_warning(shas: list[str], since: str, what: str) -> str:
    """The warning for commits since `since` that `what` (a description in the plural), listing the first
    `SHAS_SHOWN` of them and " …" when there are more: the shared form of every commit warning."""
    shown = ", ".join(shas[:SHAS_SHOWN]) + (" …" if len(shas) > SHAS_SHOWN else "")
    return f"{len(shas)} commits since {since} {what}: {shown}"


def run(root: Path | None = None) -> Result:
    """Every check; the configs' own come first (a config that can't be used stops the rest, which read
    it), their warnings last."""
    root = root or review.ROOT
    res = Result()
    configs = config.report(root)
    if configs.errors:
        res.section("config", configs.errors)
        res.section("config", warnings=configs.old)
        return res
    for issue in configs.issues:
        if issue.level == config.PROBLEM:
            res.section(issue.section, [issue.message])
    checks(root, res)
    if paths.pre09(root):  # once per repository, however many locations are in their old place (§3.5)
        res.section("layout", warnings=[paths.PRE09_WARNING])
    for issue in configs.issues:
        if issue.level == config.WARNING:
            res.section(issue.section, warnings=[issue.message])
    res.section("config", warnings=configs.old)
    return res


def checks(root: Path, res: Result) -> None:
    """The checks after the configs' own (`run`)."""
    units = review.UNITS
    files = review.repo_files()
    res.section("units", check_units(units, files))

    profile = config.load("profile", root, default=None)
    if profile is None:
        res.section("profile", warnings=[f"{config.rel('profile', root)} is missing (run /discipline:bootstrap)"])
        return
    if profile.get("discipline") and _older(str(profile["discipline"]), __version__):
        res.section("profile", warnings=[f"set up with discipline {profile['discipline']}; this is {__version__}: "
                                         "run /discipline:upgrade"])
    if not lenses.is_filled(profile):
        res.section("profile", warnings=[f"{config.rel('profile', root)} is still the template: fill it in, then "
                                         "`discipline lenses apply`"])
    else:
        try:
            lenses.validate(profile, **config.where("profile", root))  # the types with their file and line
            problems = lenses.check(profile, units)
            used = {l for u in units.get("units", []) for l in u.get("lenses") or []}
            unused = [] if problems or not units.get("units") else [l for l in lenses.selected(profile) if l not in used]
            warns = [f"lenses on but used by no unit (add them where they apply): {', '.join(unused)}"] if unused else []
            context = root / ".agents" / "review-context.md"
            text = context.read_text(encoding="utf-8") if context.exists() else ""
            own = [l for l in lenses.custom(profile) if l in lenses.selected(profile)]
            missing = [l for l in own if f"\n## {l}\n" not in text]
            if missing and context.exists():
                warns.append(f"custom lenses without a section in .agents/review-context.md: {', '.join(missing)}")
            res.section("profile", problems, warns)
        except lenses.ProfileError as e:
            res.section("profile", [f"invalid: {e}"])
            return
        cfg = spec_rules.config(profile)
        if cfg is not None:
            res.section("spec rules", spec_rules.problems(spec_rules.report(cfg, root, files)))
        if profile.get("ai"):
            res.section("ai evals", ai_evals.problems(ai_evals.report(profile["aiEvals"], files)))
    res.section("overlays", *overlays.problems(root / ".agents" / "overlays", profile))
    errs, warns = decisions.problems(root / "docs" / "decisions", root / "docs" / "DECISIONS.md")
    res.section("decisions", errs, warns)
    # The project settings' types (`affectedGate`, `smoke`, `commits.*`, `runners`, ...) are the schema's: `run`
    # reports them. What the role mapping names, and whether each runner meets its roles, is checked here.
    project = config.load("project", root, default={}, validate=False)
    res.section("runners", runners.problems(project))
    res.section("pipelines", *pipelines.problems(root))
    res.section("tasks", *tasks.problems())
    found = proposals.all_proposals(root / "docs" / "proposals", root / "docs" / "tasks")
    res.section("proposals", warnings=proposals.warnings(found, proposals.slicing(found)[0]))
    try:
        untraced = build.untraced_commits()
        unstamped = build.unstamped_commits()
        res.section("commits", *build.policy_problems())
    except tasks.TaskError as e:
        res.section("commits", [str(e)])
        untraced, unstamped = [], []
    since = build.settings()["commits"]["since"] if untraced or unstamped else ""
    if untraced:
        res.section("commits", warnings=[_commits_warning(untraced, since, "name no task or proposal (`Task:` / "
                                                          "`Proposal:` trailers), so `discipline trace` can't tie them to "
                                                          "anything")])
    if unstamped:
        res.section("commits", warnings=[_commits_warning(unstamped, since, "have no `Verified:` line saying how they "
                                                          "were checked (`discipline build commit` writes it; for your own "
                                                          "commit, `discipline build stamp` prints it, `Verified: none "
                                                          "(<reason>)` when nothing ran)")])
    res.section("assumptions", warnings=assumptions.warnings())
    left = work.leftovers()
    if left:
        res.section("work files", warnings=[f"on the default branch, work files of merged branches remain: {', '.join(left)} "
                                            "(fold them into STATUS.md and HISTORY.md, then delete them)"])
    branch = work.current_branch()
    newer = work.changed_since(work.file_for(branch)) if branch else []
    if newer:
        res.section("work files", warnings=[f"{len(newer)} files changed after this branch's work file was last updated "
                                            f"({', '.join(newer[:5])}{' …' if len(newer) > 5 else ''}): update its continuation point"])
    res.section("handover", warnings=[f"{line} (trim it: /discipline:working, \"Keeping the handover files small\")"
                                      for line in handover.over_budget_lines(root, units)])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="discipline check", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", action="store_true", help="print the result as JSON")
    a = p.parse_args(argv)
    res = run()
    if a.json:
        print(json.dumps({"problems": res.problems, "warnings": res.warnings}, indent=1))
    else:
        for w in res.warnings:
            print(f"warning  {w}")
        for pr in res.problems:
            print(f"PROBLEM  {pr}")
        print(f"discipline check: {len(res.problems)} problems, {len(res.warnings)} warnings")
    return 1 if res.problems else 0
