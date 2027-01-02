# Running the review loop

- **In Claude Code,** run `/discipline:review-loop`, with arguments such as `{ "maxUnits": 4 }`,
  `{ "units": ["auth"] }` or `{ "maxUnits": 26 }`. To keep capacity for other work, add a usage stop for
  that run: `{ "stopAt": <weekly %> }` and/or `{ "stopAt5h": <5-hour %> }` (needs the usage guard). Workflows only run
  when the user opts in.
- **What a run does:** reviewers and verifiers run as the `discipline:review-reader` agent type, which has
  no editing tools, and the plugin's hook blocks any write it attempts, through Bash included. Before fixing, `discipline review touched` checks that they changed nothing in the reviewed
  units; if they did, the run fixes and marks nothing and lists the files. A critical or high security
  or supply-chain finding that the verifier refutes goes to a second, independent verifier; if the two
  disagree, the fixer gets it. The run's result lists these as `disputed`.
- **Why this changed:** each reviewer, skeptic and delta reviewer gets, for its units, the reason for
  each change since the last review (`discipline review context <unit>`): the tasks built into the unit
  (brief, acceptance tests, proposal, the assumptions their builders listed), the commits made outside
  the build loop (message, and the tasks and proposals their trailers name), and what is uncommitted.
  Reviewers judge the change against that intent as well as through the lenses, don't raise the listed
  assumptions again, and treat a change in behaviour nothing on record explains as worth a finding.
- **The checks come from before the change:** a unit is reviewed under the lenses, lens context,
  project checklists, overlays and `.agents/review-context.md` of its base (the task being built's
  base, else the tree it was last reviewed at), read through `discipline review checklist <lens> --unit
  <unit>` and `discipline review specifics --unit <unit>`; an edit to them applies from the next
  change, and reviewers are told when a change edits the checks themselves.
- **Questions:** where `docs/SPEC.md`, `docs/decisions/` and the proposals don't settle a behaviour
  (or contradict each other), reviewers report a question with options and a recommendation instead
  of a defect. A verifier checks that the documents really don't answer it. Unless the question is
  blocking (a very high bar: the wrong answer would change the direction of the product or of a large
  piece of work, or destroy what can't be recovered), the fixer builds the recommended option, with
  tests; the run's result lists it under `assumed`. Blocking questions, and those the fixer rejected,
  get nothing built and are listed under `questions`; a blocking one holds back the tasks in its unit.
  Both are listed in `docs/assumptions/<proposal>.md` (`discipline assumptions`), where people answer
  by ticking; an agent processes each answer into a decision and runs `discipline assumptions settle`,
  which also closes the review question. A question whose build was put off (a usage stop, a failed
  fixer, the delta limit) or that no verifier could judge stays open and is built, or verified again,
  by the next run. Reviewers see every question, so none is asked twice. Open questions recorded
  before 0.6 are still closed with `discipline review answer N --reason "<the answer; where it is recorded>"`.
- **Progress:** `discipline review status`, a units × lenses matrix of ok, baseline, stale and never.
- **Existing code:** `discipline review baseline --reason "<why>" [--unit ID ...]` accepts the current
  content of every pair that isn't current yet, without reviewing it. From then on a change to a unit is
  reviewed as a diff against that baseline: the changed code with its context, not the whole unit.
  Status and evidence show such pairs as `baseline`, never as `ok`, with the reason, so nobody
  mistakes them for reviewed code. To sweep the old code later, review the riskiest units on purpose,
  one run at a time (`{ "units": ["auth"] }`): `plan` picks a unit up once it changes, and a full
  review of a baselined unit is a run with that unit named.
- **Evidence:** `discipline review evidence [--since <date>]`: coverage with dates, and every finding
  with its scenario, fix, verifier's reasoning and the snapshot it was reviewed at, as Markdown for a
  pull request or an audit.
- **Open findings:** `discipline review open`. The next run fixes the confirmed ones first and verifies the
  others again.
- **A unit's history:** `discipline review show <unit>`.
- **State:** `.discipline/review/` (`.claude/review/` in a repository set up before 0.9): commit `ledger.jsonl`, `history.jsonl` and `trees.jsonl` so the review
  state is shared (they are append-only and merge across branches by keeping both sides); `run.json`, `snapshot.index` and `outcomes.tmp.json` are per-run scratch files,
  all kept out of git by the `.gitignore` lines `discipline init` adds. The local gate cache (each passing
  gate run, keyed by the code it ran on; deleting it loses only time) is `discipline/gate.jsonl` in git's
  common directory (`git rev-parse --git-common-dir`), outside every tree and shared by all worktrees; an
  older `.claude/review/gate.jsonl` is still read while the new file is missing, and never written.
  Reviewed trees are pinned locally under `refs/review/trees/`; another clone recovers its diff bases from
  the commits.
