# How discipline relates to published practice

discipline was built from practice, not from a paper: what made coding agents dependable on real
projects, written down as a method and enforced by tools. Since then several teams have published how
they run agents at scale, and a body of research on coding agents and AI judges has appeared. This page
sets discipline's choices beside that work, with sources, so you can judge the method on more than our
word. What it shows over time, in the records every project keeps (`discipline retro`, `discipline
report`), is the better proof.

The short version: the published work converges on a handful of ideas, and discipline is built on the
same ones, applied inside one repository rather than across an organisation.

## 1. Cheap, deterministic checks first; one gate before anything is committed

**Published practice.** Anthropic's Claude Code team runs "tests, build, and linter" before a change is
opened for review, and keeps model-based review for what tests can't answer
([Osmani, 2026](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/)). Their
long-running-agent harness ends every session "in a clean state": code "appropriate for merging to a
main branch" ([Young, 2025](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)).

**In discipline.** One gate per project (`make check` or its equivalent: compile, lint, tests, and
`discipline check` on the records). Nothing is committed unless it passes on exactly what is committed,
whoever commits; the rule is not one of the project's choices. Builders and fixers run the affected
checks while they work (`affectedGate`, from the stack's own tools, through `discipline gate
--affected`); the full gate runs before every commit, and is not run twice on the same code.

**Published practice.** "If a change can modify the check that judges it, the check is broken"
([Osmani, 2026](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/)). Where
there is an app, running it end to end matters more than tests (same source).

**In discipline.** The rules that judge a change are read from before it: while a task is verified and
reviewed, the gate commands (`gate`, `affectedGate`, `smoke`), the units' lenses and lens context, the
project's checklists and overlays and `.agents/review-context.md` come from the commit the task started
from. A change to them applies from the next change, and reviewers are told when a change edits the
checks themselves. A product with something to run can add a `smoke` command that starts it and checks
it from outside; `discipline tasks built --strict` and every commit the build loop makes run it after
the gate. It is optional and project-specific: lint and tests stay the gate.

## 2. The author doesn't grade its own work

**Published practice.** Anthropic found that agents "reliably skew positive when grading their own
work", and that even a separate evaluator would "identify legitimate issues, then talk itself into
deciding they weren't a big deal" until it was tuned to be sceptical
([Rajasekaran, 2026](https://www.anthropic.com/engineering/harness-design-long-running-apps)). Research
on language models as judges reports a preference for their own outputs
([Panickssery et al., 2024](https://arxiv.org/abs/2404.13076)), though later work finds much of it is
explained by the quality of the answers judged
([Chen et al., 2025](https://arxiv.org/abs/2504.03846)). Independent checking is the safe default
either way.

**In discipline.** The review loop separates the roles. Reviewers are read-only agents (they have no
tools that edit files, and a check confirms nothing changed while they ran); a separate sceptic tries to
refute every finding before anything is fixed, and a refuted critical or high security or supply-chain
finding gets a second, independent verifier; a fixer fixes; a reviewer then checks only the fixer's diff. Builders never review
their own tasks, and nothing a builder reports as done counts until `discipline tasks built --strict`
has checked it.

## 3. Specify first, and agree what "done" means before the work starts

**Published practice.** Anthropic's application harness starts with a planner that turns a short request
into a product spec, and has the builder and evaluator negotiate a "sprint contract" defining done and
how it will be tested before each piece of work
([Rajasekaran, 2026](https://www.anthropic.com/engineering/harness-design-long-running-apps)). Without
the planner, the builder under-scoped. Dan Shapiro's levels of AI coding put the human's work at the top
levels in writing specs, not reading diffs
([Shapiro, 2026](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/)).

**In discipline.** Work starts as a proposal: the request in brief, the design, the options, the open
questions and the build steps. Accepting it approves the build, and the proposal records who accepted
and when (`discipline proposals accept`), committed on its own. Each step becomes a task with the paths
it may change and its acceptance tests, written before it is built, by the build loop itself once the
acceptance is committed; a proposal that doesn't say why, what, where and what done looks like is
returned with questions instead of guessed at. The spec is updated in the same change as the behaviour.

## 4. State lives in files and git, not in the agent's memory

**Published practice.** "Each new session begins with no memory of what came before." Anthropic's answer
is a progress file, a structured feature list the agent may only tick, and git history read at the start
of each session ([Young, 2025](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)).

**In discipline.** Every branch has a work file with its continuation point and the step in progress,
kept current after each step; the shared status, decisions, tasks, assumption checklists and the review
ledger are files in the repository, merged like code. A crashed session, a new machine or another person
picks up from the files. The session hooks show a new session where to start and ask for the work file
to be updated when code changed after it.

## 5. Do one thing at a time, in small, verified steps

**Published practice.** Working on one feature at a time was "critical to addressing the agent's tendency
to do too much at once" ([Young, 2025](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)).

**In discipline.** The build loop builds tasks in the order `discipline tasks plan` gives, each confined
to the paths it owns (a hook blocks edits outside them), verified, reviewed and committed before the
tasks that depend on it start.

## 6. Ask people where it matters, and don't stop the work to do it

**Published practice.** Anthropic sends changes in areas such as billing, user data, security, login and
credentials to a person every time, and lets low-risk changes through with less human review
([Hegazy, 2026](https://claude.dev/blog/our-prs-doubled-every-45-days/)). When a check still fails after
three rounds, "Claude stops and brings in a human"
([Osmani, 2026](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/)).

**In discipline.** Agents decide only technical, reversible choices and record them. Where the spec is
silent on behaviour, the agent builds the recommended option and lists it in an assumption checklist
that people answer by ticking; answers become decisions, and changes become tasks. Only a question whose
wrong answer would change the direction of the work blocks it. A task that fails verification after one
repair stops the loop for a person. A project can mark the units that always need a person (`"human":
true` in `units.json`, for billing, user data, security, logging in or credentials where it has them):
a task that changes one is built, verified and reviewed, then waits until a person approves it
(`discipline build approve`), and is committed with an `Approved-by:` trailer. The loop builds on with
other tasks meanwhile. The plugin's guard denies the approve command to every subagent; agents in the
main session, where a person runs it, are told never to approve on a person's behalf (a rule, not a
guard).

## 7. Evidence for every change

**Published practice.** Anthropic stamps each commit with how it was verified, so unverified commits can
be found, and notes that "a passing review on an out-of-date commit means nothing"
([Osmani, 2026](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/)).

**In discipline.** Every commit made by the build loop carries `Task:` and `Proposal:` trailers, so
`discipline trace` links code to the request, the decisions and the review, and a `Verified:` line
saying what ran on the committed tree (`gate`, `review`, `smoke`, `affected`), or `none` with a reason.
`discipline build stamp` prints the line for a person's own commit from the records, running nothing;
`discipline check` warns about commits without one, and the retro counts them. Reviewers are also told
why the code they review changed: the tasks that built it, or the commits' messages. The review ledger records
the content hash each unit was reviewed at, per lens: a reviewed unit that changes is stale again and is
reviewed as a diff against what was reviewed. Every finding's outcome, and every loop run, is kept in
the history.

## 8. Learn from failures, and keep the rules small

**Published practice.** Anthropic turns missed cases into new review rules when a pattern shows up in at
least two changes, with a person approving each rule, and tidies tests and instructions "on a routine",
because they "only grow if you let them"
([Osmani, 2026](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/)). "Every
component in a harness encodes an assumption about what the model can't do on its own", so the harness
should be revisited as models improve
([Rajasekaran, 2026](https://www.anthropic.com/engineering/harness-design-long-running-apps)).

**In discipline.** `discipline retro` reads the method's own records: findings refuted per lens, kinds of
finding that keep coming back, assumptions confirmed or changed, tasks that failed verification, lenses
that never find anything, rework of agents' lines, cost per change. `/discipline:retro` turns them into
a proposal of changes to the project's own review context, lenses, gate and overlays, which a person
accepts or not. Handover files have line budgets, and the gate warns when they are exceeded.

## 9. Factories, light and dark

A "software factory" turns accepted requirements into delivered software with agents doing the routine
work; a "dark" one runs without people on the floor. StrongDM's team writes no code and reviews none,
checking behaviour against scenarios kept away from the agents, like a holdout set
([StrongDM, 2026](https://factory.strongdm.ai/); [Willison, 2026](https://simonwillison.net/2026/Feb/7/software-factory/)).
Early research reports large gains in throughput together with real error rates: in two industrial
agent factories, at least 5.6% of issues marked fixed had incorrect fixes
([Jiang and Lysenko, 2026](https://arxiv.org/abs/2610.36254)). Agents already open pull requests at
scale: one dataset holds 932,791 of them, across 116,211 repositories
([Li, Zhang and Hassan, 2026](https://arxiv.org/abs/2602.09185)).

discipline is a light factory in that sense: people decide what to build and answer the questions that
are theirs, agents build, check and review, and every step leaves evidence. It sits at Shapiro's level
4, by design.

## Sources

- Young, J. (2025). [Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents). Anthropic Engineering.
- Rajasekaran, P. (2026). [Harness design for long-running application development](https://www.anthropic.com/engineering/harness-design-long-running-apps). Anthropic Engineering.
- Osmani, A. (2026). [How the Claude Code team thinks about verification](https://claude.dev/blog/how-the-claude-code-team-thinks-about-verification/). Anthropic.
- Hegazy, M. (2026). [Our PRs doubled every 45 days. Here's how code review kept up](https://claude.dev/blog/our-prs-doubled-every-45-days/). Anthropic.
- Shapiro, D. (2026). [The five levels: from spicy autocomplete to the software factory](https://www.danshapiro.com/blog/2026/01/the-five-levels-from-spicy-autocomplete-to-the-software-factory/).
- McCarthy, J. et al. (2026). [Software factories and the agentic moment](https://factory.strongdm.ai/). StrongDM AI.
- Willison, S. (2026). [How StrongDM's AI team build serious software without even looking at the code](https://simonwillison.net/2026/Feb/7/software-factory/).
- Jiang, W. and Lysenko, M. (2026). [Instant software factories](https://arxiv.org/abs/2610.36254). arXiv:2610.36254.
- Li, H., Zhang, H. and Hassan, A. E. (2026). [AIDev: studying AI coding agents on GitHub](https://arxiv.org/abs/2602.09185). arXiv:2602.09185.
- Panickssery, A., Bowman, S. R. and Feng, S. (2024). [LLM evaluators recognize and favor their own generations](https://arxiv.org/abs/2404.13076). arXiv:2404.13076.
- Chen, W.-L., Wei, Z., Zhu, X., Feng, S. and Meng, Y. (2025). [Do LLM evaluators prefer themselves for a reason?](https://arxiv.org/abs/2504.03846). arXiv:2504.03846.
