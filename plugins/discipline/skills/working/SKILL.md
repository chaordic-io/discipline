---
name: working
description: The way of working with coding agents - the request loop (clarify, proposal, spec first, tests, verify, review, write it down, report), tasks and the build queue, assumptions built on and confirmed later, the verification flow, delegation, several sessions on one repository, review-loop practice, keeping the handover files small, reporting, and lessons learned. Use at the start of sizeable work, before delegating, when verifying or reporting, when running or acting on the review loop, and at the end of a phase or session.
---
# How we work

How the agent sessions in a repository work with the user and with each other. It is generic:
project-specific facts belong in `CLAUDE.md` (rules and commands), `.agents/ENVIRONMENT.md` (machine),
`.agents/USER.md` (the user) and `.agents/WORKING.md` (this project's git policy and its own lessons).
Commands are the `discipline` CLI from the plugin; `discipline help` lists them.

## Roles

- **The user** owns the product and makes the product decisions. They read reports and answer
  questions; they don't want to babysit.
- **The main session** orchestrates: it clarifies, writes proposals and specs, delegates sizeable work,
  runs the slow suites, reviews, and reports. It may also implement directly.
- **Subagents** do bounded work from a self-contained brief and report back. Reviewer agents are
  read-only.

## The loop for each request

1. **Clarify only what is genuinely the user's call** (see "Deciding, assuming, asking"). First check
   whether it was already decided (`discipline decisions search <words>`, the spec, the proposals,
   STATUS.md); if so, apply that and cite it. Otherwise ask with concrete options and a recommendation
   (the recommended option first). Technical, reversible choices invisible to users are decided without
   asking, recorded, and mentioned in the report.
2. **Proposal for features.** A new feature starts as `docs/proposals/<NAME>.md` (template in
   `docs/proposals/TEMPLATE.md`): the request summarised (quoting the user only where their words settle
   the scope or a choice), how it serves the purpose in `docs/SPEC.md`
   section 0 (a feature that crosses a non-goal makes that the first open question), the current state
   with file references,
   options with trade-offs, the open questions with a recommended answer each, and numbered build
   steps. Statements about laws, standards or third-party behaviour cite their source and are marked
   *(verify)* until checked against the primary source. Batch the questions; build only once they are
   answered. When the user accepts it, record the acceptance with `discipline proposals accept <name>
   --by <person>` on their word, naming them (never on your own judgement), and commit it on its own
   with the trailers the command prints. Accepting the proposal is the approval to build all of it: its
   build steps become tasks in `docs/tasks/` (see "Tasks and the queue"), written by the build loop once
   the acceptance is committed, or by you in a session.
3. **Spec first.** Read the relevant `docs/SPEC.md` section, change the behaviour, update the spec, and
   add a decision in `docs/decisions/` (`--kind product`): trigger, decision, alternatives turned
   down, spec reference.
4. **Implement with tests in the same change.** A regression test for every fix, checked to fail
   without the fix where that is possible.
5. **Verify** (next section). The gate must pass before anything is called done.
6. **Review.** After each phase or sizeable feature, run `/discipline:review-loop`, then the full gate
   once more. On a branch, review before the pull request: the loop then reviews only that branch's
   changes, and a clean merge needs no second review. A workflow spends many agents' worth of tokens,
   so it runs only with the user's opt-in: when `CLAUDE.md` ("Review loop") records a standing
   permission (for everyone, or for this person in their `.agents/USER.local.md`), run it without
   asking, within the limits recorded there; otherwise propose the run and wait for the go-ahead.
7. **Write it down as you go.** Record each user decision, design answer and backlog item the moment it
   is made, not at the end. Record the substance, not the conversation: what was decided, who decided
   and when. Quote someone only where their exact words carry what a summary would lose (a condition, a
   limit, an answer outside the options offered); "go with that" or "take your recommendations" is
   recorded as accepted (the ticks, `--by people`, the date), never quoted. Product and technical
   decisions go as files in `docs/decisions/`
   (`discipline decisions new "<title>" --kind … --by …`), with what was turned down and what was
   tried and abandoned; this branch's continuation point in its work file (`discipline work`), and, before
   a step that edits files, that step and its files under "In progress" (back to "nothing" when it is
   done); the shared
   roadmap and shared open questions in `.agents/STATUS.md`; build conventions in
   the proposal's "Built" list. A decision that exists only in chat is lost on a crash or a context
   reset.
8. **Report** (see Reporting) and continue with the next item unless a decision needs the user.

## Deciding, assuming, asking

Ambiguity filled with an unspoken assumption is how a product drifts away from what its users wanted.
The defence is to keep every assumption visible until the user has confirmed or rejected it.

- **Look before asking.** Before putting a question to the user, check whether it is already answered:
  `discipline decisions search <words>` (decisions and answered review questions), the spec, the
  proposals, the open questions in `STATUS.md` and `discipline review questions`. An answer that exists
  is applied and cited (the decision's file), never asked again. If the new request conflicts with an
  earlier decision, don't ask from scratch: ask "this would change <decision>: keep it, or replace it?",
  and a replacement gets a new decision that names it in the old one's `superseded-by`.
- **Look before designing.** Before proposing or building a design, list the technical decisions for
  the area (`discipline decisions list --kind technical --area <area>`) and search for the approach
  (`discipline decisions search <words>`, which also finds proposals, dropped ones included). An
  alternative turned down or an approach tried and abandoned is not proposed again unless the reason
  it was dropped no longer holds; then say why, and the new decision supersedes the old one.
- **What an agent decides, and records:** technical choices that are reversible and invisible to users
  (a library within the chosen stack, an internal name, a file layout, an index). Small ones (a name, a
  layout) are conventions: in the decision's "Conventions taken during the build", or *(convention)* in
  a proposal. Anything someone could reasonably revisit or get wrong again (a dependency, a data
  store, a boundary or layering rule, a protocol or format, a pattern the code is to follow, a
  performance or security trade-off, an approach that was tried and abandoned) is a technical decision
  of its own: `discipline decisions new "<title>" --kind technical --by agent`, with the alternatives
  turned down and why, mentioned in the report so a developer can revisit it.
- **Technical decisions people take part in are recorded too.** `--by together --people <names>` when
  a developer and an agent settled it in conversation; `--by people --people <names>` when developers
  decided without an agent (an agent told of one records it, naming them). `--by agent` is only for
  what an agent may decide alone; a product decision is never `agent`. Until people answer, an open
  product question is an assumption in `docs/assumptions/` (below), not a decision.
- **What the user decides, always:** anything that changes what a user sees or can do, money, permissions
  and roles, personal or tenant data, legal or contractual behaviour, cost, external commitments
  (APIs others depend on), and anything hard to undo (data migrations, deletions, published formats).
  Also anything that crosses a non-goal or a success measure in spec section 0. Deciding is theirs;
  waiting for them is not required: while an accepted proposal is built, the agent builds its
  recommendation as an assumption, and they confirm or change it.
- **When the spec is silent, build the recommendation, record it, raise it.** Work on an accepted
  proposal doesn't stop for a question the proposal didn't foresee, whether a builder meets it or the
  review loop does: build the option you would recommend, with tests, and make it easy to see and to
  change later:
  - list it in the proposal's checklist: `discipline assumptions add "<question>" --proposal <name>
    --task <id> --where <file> --option "<recommended>" --option "<other>" … --context "<what the spec
    leaves open>"` (the recommended option first, built and ticked). The review loop lists its own
    questions there by itself, under the proposal whose task last changed the unit;
  - in the spec, mark the text that rests on it with the marker the command prints,
    `(assumed <YYYY-MM-DD>, not confirmed; docs/assumptions/<proposal>.md#aN)`; never write an
    assumption as settled text;
  - name it in the task's "Built" section and in the report.

  **Blocking is a very high bar.** Only when building the wrong answer would take the product, or a
  large and long-running piece of work, in a different direction, or would destroy what can't be
  recovered (data people need deleted, money moved, messages sent to people outside). Wording, defaults,
  limits, and an option or a feature that can be changed, switched off or removed later are never
  blocking; where access or security is concerned, build the more restrictive option, which can be
  loosened later. A blocking question is added with `--blocking --task <id>`: nothing is built, that
  task waits, and every task that doesn't depend on it carries on.

  **People answer in the checklist, whenever suits them.** `docs/assumptions/<proposal>.md` is theirs
  to read at any time: ticking a question confirms the ticked (built) option; ticking another option
  instead asks for a change; "Other:" takes a few words, a link to a longer description, or "discuss in
  chat". **Processing answers** is the same for both loops (`discipline assumptions` lists them; the
  session start says when there are any):
  - **confirmed:** record the decision (`discipline decisions new … --kind product --by people
    --people <who answered>`; git says who ticked it), update the spec text and drop its marker, then
    `discipline assumptions settle <proposal>#aN --decision <file>`;
  - **changed** (or the answer to a question nothing was built for): the same, and `settle` turns it into
    work: the task a blocking question held back carries the answer itself; otherwise
    `settle … --owns <paths>` creates a task in the proposal, approved by the answer (no other approval);
  - **link:** read what it points to; that is the answer;
  - **discuss in chat:** don't process it; raise it with the user in this session, and once agreed,
    tick the agreed option (or have them tick it) and process it as above;
  - **unclear** (no option or several ticked): ask in the report.

  At the end of each proposal, point the user to its checklist with the number still open.
- **Behaviour nobody wrote down is an assumption too.** A default, a state, a side effect or an error
  case the spec doesn't mention, added because the code "needed" it, gets the same treatment.
- **Agents you delegate to** report every assumption they made (see Delegation), and you list them; the
  review loop's fixer builds the recommendation of the questions it meets and the loop lists them, except
  blocking ones, which it hands back.

## Tasks and the queue

A task is one build step of an accepted proposal, in a file of its own: `docs/tasks/<proposal>/<NN>-<slug>.md`,
its id `<proposal>/<NN>`. One file each, so branches and sessions never conflict over statuses.

- **From proposal to tasks.** When a proposal is accepted, turn its "Build steps" into tasks as
  `/discipline:tasks` says (`discipline doc tasks` outside Claude Code): it first checks that the
  proposal says why, and for each step what to build, where and what done looks like, and returns one
  that doesn't to its author (`discipline proposals return`) instead of guessing; then one task per
  step (`discipline tasks new`), each with its brief. Splitting the steps is technical work: no second
  approval.
- **The queue** is the accepted proposals, oldest first, each one's tasks in order.
  `discipline tasks plan` names the next task that can start (`--max N` for several at once, with
  paths that don't overlap): its proposal is accepted, every task it depends on is done, no blocking
  assumption holds it, no other task or branch owns its paths, and no review run is working on its units.
  Link a dependency where a task builds on another's code, and between tasks of one proposal that own
  the same path (`discipline check` reports an unordered pair): it then waits until that one is
  reviewed; elsewhere that is needless between tasks one builder does in order.
- **Building one:** `discipline tasks start <id>` (it snapshots the tree, and moves the proposal to
  `building`), build it with tests, then `discipline tasks built <id>`. That checks it before marking it
  built: its acceptance tests exist and changed, code didn't change without a test (`--no-tests
  "<reason>"` waives it, recorded), with `--strict` nothing changed outside what it owns (a task that
  doesn't own `units.yaml` may still add paths to it covering only the files it added), and the
  project's gate passes. It records the units the task changed, for the review loop.
- **Done means reviewed.** A built task is done once every lens of every unit it changed has been
  reviewed since (`discipline tasks list` works this out from the review ledger). So the loop is: build
  a task, run the review loop over what it changed (it picks those units up by itself, as changed),
  then plan the next. A task that depends on another waits until that one is done, not only built, so
  the review loop's fixes never land under work built on top. When every task of a proposal is done,
  set the proposal's status to `built`, and run the retro (`/discipline:retro`, or
  `discipline doc retro` outside Claude Code): it reads the method's signals (`discipline retro`) and, where they show
  something worth changing, writes a proposal of changes to the project's own files for the user to
  accept or not. It changes nothing else.
- **Only the review loop fixes findings.** Builders build; the loop's fixer fixes what reviewers found.
  Each change is then either "built for task X" or "fixed for finding Y".
- **The build loop** (`/discipline:build-loop`) runs all of this unattended: it plans, builds each task
  with a builder confined to the task's paths (`discipline:builder`), verifies it with `discipline tasks
  built --strict`, lists the builders' assumptions, runs the review loop over what it built, and commits
  when `commits.by` in `.claude/review/project.yaml` is `agent`, then pushes the branch to its upstream
  (`discipline build push`, never forced, never the default branch unless `commits.pushDefault`) when
  `commits.push` is `agent`. It stops when nothing is ready, when a task still fails verification after
  one repair, when a push fails (the commit stays), or at the usage or task limit. Before each round it
  processes answered assumptions (`discipline doc answers`), then writes the tasks of accepted
  proposals that have none (`toSlice` in `discipline build plan`: accepted by a person, committed), one
  agent each following `/discipline:tasks` (committed on their own when agents commit), or returns a
  thin one with its questions; then it reviews and commits tasks built earlier and still awaiting
  review (`reviewPending`) before building anything new; when that review doesn't complete it stops
  with nothing built. With `build.concurrency` above 1, tasks
  whose paths don't overlap are built in parallel worktrees (the code must be committed first). With
  `build.batch` above one task and an `affectedGate`, it builds a batch before it reviews: each task
  verified with `discipline tasks built --strict --affected` (a task depending on one in the batch may
  join it), then one review of the batch's units, one full gate and one commit with every task's
  trailers. The batch closes at its task or changed-lines limit, at a task marked `alone`, when nothing
  more is ready, or at the task limit (at the usage limit the loop stops with the batch verified, not
  reviewed or committed); a batch whose full gate fails gets one repair over all its tasks, and if it
  still fails nothing is committed and its tasks go back to building. Raise the batch size only when
  the retro's first-time-quality signal (`quality`) proposes it, and lower it when it says so.
- **The loops outside Claude Code, or several at once:** `discipline run build` and `discipline run
  review` run the same loops as a graph in the CLI, each run in a worktree and branch of its own
  (`.discipline/worktrees/<run>/`), claiming its tasks and units and delivering each gated commit to the
  target as the project's `delivery:` settings say (by merge when there are none); detached unless
  `--foreground`, with an optional `--budget
  steps=N,minutes=M,usd=X`. Follow them with `discipline run status` (`--watch`; a run id for its
  nodes), and use `discipline run stop`, `discipline run resume` and `discipline run deliver` as it says.
  What a run does is in `.discipline/pipelines/` (`discipline pipelines show`). Its agents get their
  harness's full permissions, so start one only where that is acceptable. In a Claude Code session,
  `/discipline:build-loop` and `/discipline:review-loop` stay the way to run them.
- **How a run's work is delivered** (`delivery:` in `.claude/review/project.yaml`; choose it with
  `/discipline:upgrade`, which runs `discipline delivery detect` and asks only when the CI files don't
  say): merged into the target batch by batch (`unit: run`, `via: merge`, also what no block means), or
  rebased with every commit gated again (`integrate: rebase`); or, where unfinished work must not reach
  the target, collected on a proposal branch (`unit: proposal`, `discipline/proposal/<name>`) that lands
  once the proposal's last task is done, squashed into one gated commit with `integrate: squash`; or, where
  every commit on the target reaches users, pushed as a pull request (GitHub) or merge request (GitLab)
  with `via: pr`, which a person merges (or adds to the merge queue) unless `autoMerge` is on, through the merge queue
  when `queue: merge-queue`. A run never
  moves the target under `via: pr`, and pushes only when `commits.push` is `agent`: who pushes is the
  project's setting, so read it rather than assume either way. A run ended "delivered as pull request #N"
  is done; the request's review and CI are the people's and the forge's, and `discipline run status`
  shows its state.
- **Commits name what they cover,** whoever commits: `Task: <id>` and `Proposal: <name>` trailers at the
  end of the message (`discipline build commit` writes them), per task or per proposal as
  `.agents/WORKING.md` says.
- **A fix says what it fixes,** whoever commits: a `Fixes: <commit | task id>` trailer (several comma
  separated) in the same final paragraph, naming the commit or the task whose work it corrects, so
  `discipline retro` can count the defects that got past review (its `escaped` signal) and `discipline
  trace` shows it. `discipline build commit` writes it for a fix task: one whose answered assumption
  changed what was built, or that names what it fixes in its front matter (`fixes:`, `discipline tasks
  new --fixes`); add it yourself to a fix you commit by hand.
- **Commits say how they were verified,** whoever commits: a `Verified:` trailer naming what ran on the
  committed tree (`gate`, `gate (cached)`, `review`, `smoke`, `affected`), or `Verified: none (<reason>)` when
  nothing did. It goes at the end of the message, in the same final paragraph as `Task:`/`Proposal:`
  and any other trailers: the tools read it only there (e.g. `git commit --trailer "$(discipline build
  stamp)"`). `discipline build commit` writes it; for any other commit, `discipline build stamp` prints
  it from the records (it runs nothing and reads only what `discipline gate` recorded: run `discipline
  gate` first, not the gate command by hand), and `--none "<reason>"` gives the reason when nothing
  ran. Never write a check that didn't run.
- **Units that always need a person** (`human: true` in `.claude/review/units.yaml`; the project
  chooses them, typically billing, user data, security, logging in, credentials): a task that changes
  one is built, verified and reviewed as usual, then waits as `approval` in `discipline tasks list`
  until a person approves it (`discipline build approve <task> [--by <name>]`). The approval holds for
  the code of the whole working tree, not only the task's: any code change after it, even in another
  task's files, needs approving again (records under `docs/`, `.agents/` and `.claude/review/` may
  change). `discipline build commit` refuses it until then, and commits it with an `Approved-by:`
  trailer. The build loop goes on with other tasks meanwhile; the tasks depending on it wait. Never
  approve on a person's behalf: the plugin's guard denies `discipline build approve` to every subagent.
- **Waiting on people** is rare: a blocking assumption holds back the task it names, and the tasks whose
  paths cover the unit a blocking review question is about, until it is settled (the bar is in "Deciding,
  assuming, asking"). `discipline tasks set <id> blocked --reason "..."` is for anything else outside
  the agents' hands (an account, a key, a supplier); set it `ready` when that arrives.
- **Answers become tasks the same way, whichever loop raised the question:** `discipline assumptions
  settle` hands an answer to the task it held back, or creates a task for it (`from:` names the
  assumption; the answer approves it, even when the proposal was already `built`).
- **A team tracker (Jira, Linear, GitHub issues).** No field is owned by both sides. The tracker owns
  that the work exists, its priority, who is responsible and whether it is dropped; the repository owns
  the spec, the decisions, the proposal, the tasks' paths and dependencies, and their engineering state.
  A proposal or task names its issue in `tracker:`. Coming in, a new or re-prioritised issue becomes a
  proposal (status `proposal`) or a draft task here; it never makes a task ready by itself. Going out,
  `discipline tasks list --json` gives each task's state, and the assumptions and blocked tasks go to
  the issue as comments, through the tracker's connector. An answer given in the tracker counts once it
  is recorded here (a decision, the spec), as any other answer.

## Verification flow

Done means verified, not written. In order of cost:

1. **Targeted checks while iterating:** the single test file or package, the linter for the part touched.
2. **The gate** (`make check` or the project's equivalent): lint with no warnings, type checks, unit and
   integration tests with coverage thresholds, property and fuzz tests, real services through
   containers, a check that generated code is current, a duplication check, vulnerability scans, and
   the review-unit coverage test (`discipline check`). The gate is the only definition
   of done. While building, run `discipline gate --affected` when the project has an `affectedGate`
   (only the checks the change affects); every commit still passes the full gate, which is not run
   again on code it already passed on.
3. **Slow suites, run by the main session after the agents finish:** the browser end-to-end suite
   against the production build, and a smoke test of the production image or deployment through the
   critical path (sign-up → core action → document → email → public link → isolation). One at a time
   when they share Docker. When the product calls models: the eval suite, on every prompt or model
   change and before a release, compared with the last recorded scores per facet; a drop below the
   thresholds is a failure like a red test.
4. **Visual check for UI work:** screenshots at phone, tablet and desktop widths (and dark mode),
   looked at, not just generated. Check that nothing scrolls sideways.
5. **Claims tests:** where copy makes statements about the product (marketing site, docs, legal texts),
   tests read the product's source and fail when a claim stops being true. Copy claimed ahead of a build
   is recorded as such and re-checked before launch.
6. **Conformance evidence for rules:** rule engines (compliance, tax, payment formats) get case files
   that cite the source of each expected result, run as tests, with generated evidence documents.
7. **The review loop** (below): independent read-only reviewers with a skeptic pass.
8. **Verify agents' claims** that matter (legal citations, standards, prices, external behaviour)
   against primary sources before relying on them.

**Every failure is investigated**, whether this change caused it or not: red gates, flaky tests,
unhandled errors and error logs in test output, warnings. Since only real failures are logged as
errors, an error log in a test run is a failure. Find the root cause, fix it with a regression test, report it
plainly (what failed, why, what fixed it). Never call it "unrelated" or "pre-existing", and never re-run
until green as the fix. If a test expectation was wrong, say so and correct the test, with the reasoning.

## Delegation

- **One background agent per sizeable piece of work**, with a self-contained brief (it knows nothing
  else):
  - the user's request verbatim;
  - the decisions already made, and what has been ruled out;
  - the files to start from;
  - the rules: "do NOT commit" (the delegating session commits, if `.agents/WORKING.md` lets agents
    commit, after checking the work), "the gate must pass", "don't run the slow suites (I will)";
  - what to report: files changed, tests and their numbers, decisions for the user, and every
    assumption made where the brief, the spec and the decisions were silent (none may be written into
    the spec as settled; see "Deciding, assuming, asking").
- **Never let two agents edit the same area.** When the review loop runs over some units, queue work
  that touches them. Unrelated areas can run in parallel: tasks whose `owns` don't overlap
  (`discipline tasks plan --max N`), each delegated with its task file as the brief.
- **Sequence-numbered files** (migrations): take the next number at the moment the file is created,
  and have a test that enforces contiguous numbering.
- **Agents' results are claims.** Check what matters: run the gate yourself, read the diff, look at
  the screenshots.

## Several people and sessions on one repository

Several people, each with their own sessions, work on branches; several sessions may also share one
checkout (separate terminals or panes, e.g. a terminal multiplexer for agents).

- **One work file per branch:** `.agents/work/<branch>.md` (`discipline work`) holds the branch's
  continuation point and state, and in its header who works on it, its roadmap item and the
  directories it owns, so branches never overwrite each other's. `discipline work --list` shows every
  branch in flight, read from git. `.agents/STATUS.md` holds only what everyone shares: the roadmap and
  the shared open questions. (Don't list branches in a shared file: two branches adding a row conflict
  on every merge.)
- **Split by ownership:** each branch or session owns directories and never edits another's. Write the
  directories into the work file's "Owns", and check `discipline work --list` before starting.
- **Files that merge by themselves:** decisions are one file each (`docs/decisions/`; regenerate the
  index with `discipline decisions index` after a merge), and the append-only files (the review
  ledger, history, trees and runs log, `.agents/HISTORY.md`) are merged by keeping both sides
  (`.gitattributes`). Spec rule IDs are the exception: two branches can both take "the next" ID, and
  the gate fails on the duplicate; renumber one on the second branch.
- **Shared files** (`CLAUDE.md`, the Makefile, CI config, `units.yaml`, `.agents/STATUS.md`,
  `docs/SPEC.md`): change them only in small, separate edits, or batch the changes as a merge step.
  Re-read before editing; someone else may have changed them.
- **Review on the branch, gate on the pull request:** run the review loop on the branch before its
  pull request, put `discipline review evidence --since <the branch's start date>` in the pull
  request's description, and let CI run the gate on every pull request. The review ledger is keyed by content,
  so what was reviewed on a branch stays reviewed after a clean merge; only units whose merged content
  differs from both sides are due again. A run with `delivery.via: pr` does this itself: its branch (a
  proposal branch with `unit: proposal`) is reviewed and gated before it is pushed, and its pull or merge
  request's description is written from the records (tasks, review outcome, assumptions, the gate, cost);
  review that request as you would a colleague's.
- **Merges can break what git doesn't see.** Two branches that each pass the gate can fail together
  (one changes a shared helper's signature, the other adds callers of the old one). Before merging
  the second of two parallel branches, merge the default branch into it and run the gate there, or
  have CI run the gate on the merged result. A gate that fails after a merge is fixed first, like any
  other failure.
- **When a branch merges:** move what it did to `HISTORY.md` (a dated entry at the end), anything still
  open to `STATUS.md`, and delete its work file. On the
  default branch, the gate warns about work files left behind.
- **Questions have an owner:** review questions and product decisions go to the person `CLAUDE.md`
  names ("Review loop"), not to whoever happened to run the loop.
- **Cross-session requests** (e.g. "the sign-up page needs a terms checkbox") go as a written brief in a
  proposal, then as a short message to the other session if a channel exists, never as an edit to its
  area.
- **Concurrent gates** share Docker and CPU: don't run two heavy suites at once.

## Review-loop practice

- Status: `discipline review status`; open findings: `discipline review open`; a unit's history:
  `discipline review show <unit>`; usage: `discipline review quota`.
- A finding is rejected only with a written reason; reviewers see the history, so nothing is repeated.
- **Reviewers know why the code changed.** The loop gives reviewers, skeptics and the delta reviewer,
  under "Why this changed", the reason for each change in their units since the last review
  (`discipline review context <unit>`): the tasks that built it with their brief, acceptance tests,
  proposal and listed assumptions, or the messages and trailers of the commits made outside the build
  loop. So write the reason down where the loop finds it: the task's brief, or the commit message.
  The checks that judge a change (units' lenses and context, checklists, overlays, the review context,
  the gate commands) are read from before it; an edit to them applies from the next change.
- Findings left `open` by the delta limit are fixed in a follow-up, with tests, and recorded as fixed.
- New directory or package: add it to a unit in `units.yaml`; the gate fails on uncovered files.
- The product changed shape (a second language, a mobile client, a public API, a published package):
  update `.agents/profile.yaml`, run `discipline lenses apply`, add the new lens to the
  units where it applies, and record it in `docs/decisions/`. The gate fails until units and profile
  agree.
- A run that reports `assumed` built those questions on their recommended option; `questions` got
  nothing built (blocking, or rejected by the fixer). The loop lists both in `docs/assumptions/` for
  the person who answers them (`CLAUDE.md`, "Review loop"): tell them in your report, and don't copy
  the items into `STATUS.md`. When they answer by ticking, process each answer as in "Deciding,
  assuming, asking": a decision in `docs/decisions/`, the spec updated, then `discipline assumptions
  settle` (which also closes the review question and turns an answer asking for a change into a
  task). Open questions recorded before 0.6 are closed with `discipline review answer N --reason "..."`.
- A run that reports `strayWrites` fixed and marked nothing: look at those files with `git diff`, keep
  or revert them, and run again. A run that reports `disputed` findings sent serious findings to the
  fixer although one verifier refuted them; read the fixer's reasoning for each.
- The review loop comes with the plugin; a plugin update takes effect after `/reload-plugins` or in a
  new session. Running it is described in the plugin's `skills/bootstrap/reference/review-loop.md`.

## Keeping the handover files small

Every session reads `CLAUDE.md`, `STATUS.md`, its branch's work file and the recent part of
`HISTORY.md`, and every behaviour
reviewer and verifier looks things up in `docs/decisions/`. What grows there is paid for in every
session and every review run, and a status page that has become a log is worse at saying where things
stand. So:

- **`STATUS.md` and the work files are snapshots.** Rewrite them in place. When a roadmap item is
  merged, move it to `HISTORY.md` that day; answered questions become decisions; a follow-up not taken
  up within a phase goes onto the roadmap or is dropped with a reason. A work file is deleted when its
  branch merges.
- **`HISTORY.md` is read from the end.** A few lines per entry, with pointers, added at the end. Older
  entries move to `docs/history.md` when it passes its budget.
- **Decisions are read by search.** One file per decision in `docs/decisions/`, each with front matter
  (kind, who decided, area, spec), so readers list the ones that concern them (`discipline decisions
  list --area <area>`, `--kind technical`, `--spec <section>`); a replaced decision gets `superseded-by`
  instead of being edited. `docs/DECISIONS.md` is the generated
  index.
- **Records carry front matter.** A file that is one record of a kind (a decision, a proposal, a work
  file) keeps its fields in YAML front matter, its title included (not repeated as a `# heading`), so
  tools can list, filter and check them instead of every reader parsing prose. Files read as a whole (`STATUS.md`, `HISTORY.md`, the spec) don't need it.
- **`CLAUDE.md` holds rules, not explanations.** Reasoning goes to the engineering principles (the
  project's own in `.agents/ENGINEERING.md`), history to
  `HISTORY.md`, decisions to `docs/decisions/`.
- **When:** at the end of each phase, before stopping a session (`RESUME.md`), and whenever
  `discipline review status` or the gate warns that a file is over budget (`discipline handover`
  shows the sizes; budgets can be changed per project in `units.yaml`, `handoverBudgets`).
- **Moving, never deleting:** trimming moves text to its archive or its proper file. Only follow-ups
  are dropped, and each with its reason.

## Reporting

- Short: what changed, test results with numbers, decisions the user still has to make, next steps.
- At the end of a proposal: its tasks (`discipline tasks list --proposal <name>`) and its checklist,
  `docs/assumptions/<proposal>.md`, with how many questions are open, so the user can answer them there
  when it suits them; and the retro's proposal, if it wrote one. `discipline report` draws the same
  signals as an HTML file (`.claude/report.html`) for the user to read.
- Asked for status and an estimate: one status line plus a step-by-step table with realistic
  estimates, updated as you go (unless the team's preferences in `.agents/USER.md` say otherwise).
- State failures and skipped steps plainly. When something is done and verified, say so without hedging.
- When you correct yourself (a wrong number, a wrong claim), say so explicitly.
- Name files as clickable `path:line` references.

## Writing

- Docs, specs and reports in plain, concrete language: the reason ("why") with each decision.
- Translations follow the market-voice rule in `CLAUDE.md`.

## Lessons learned (avoid)

Generic lessons from earlier projects. A project's own lessons go in its `.agents/WORKING.md` (not in
`.agents/overlays/working.md`, which only adds to this guide's procedure); a lesson that would hold in
any project belongs here, in the plugin.

- Browser tests written against assumptions (an old default view, old columns) rather than the current
  UI. Read the component first.
- Timing-sensitive UI tests under coverage instrumentation: use a generous global wait timeout; a test
  that waits on purpose passes its own short timeout.
- Hand-patched generated code. Always regenerate.
- Two consumers deriving the same concept separately and drifting apart. Define it once (one SQL
  function, one helper) and reuse it.
- Tests that count rows globally while fixtures add rows of their own (e.g. a default project every
  member gets). Count within the scope the test controls.
- Property tests that fail once in thousands of runs are real bugs (range cutting, rounding, third-party
  decoders); keep the failing seed as a golden case.
- Hard-coded values in tests that duplicate configuration (old prices, limits): derive them from the
  configuration so the test cannot go stale.
- Agent sandboxes that cannot reach ports published by test containers: run the suite inside a runner
  container on the same Docker network instead of mocking.

Project overlay: if `.agents/overlays/working.md` exists, read it and apply it on top of this guide; it only adds, and where it contradicts the fixed rules (the gate, tests for everything, the bar for blocking questions), the fixed rules win.
