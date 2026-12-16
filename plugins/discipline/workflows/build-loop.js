export const meta = {
  name: 'build-loop',
  description: 'Build accepted proposals: plan ready tasks → builder per task → verify (tests, gate) → list assumptions → review loop → commit, a task or a batch at a time, until nothing is ready',
  whenToUse: 'To build the tasks of accepted proposals unattended. Each round plans what can start (`discipline build plan`), builds it, verifies it with `discipline tasks built`, and lists the builders’ assumptions; when the batch closes (`build.batch`, one task by default), it runs the review loop over what the batch built, and commits it when the commit policy lets agents commit. Args: { maxTasks?: number (default build.maxTasks, 8), concurrency?: number (default build.concurrency, 1; more builds tasks whose paths don’t overlap in parallel worktrees), review?: boolean (default true), stopAt?: number, stopAt5h?: number (usage limits, as in the review loop) }. Progress: `discipline tasks list`.',
  phases: [
    { title: 'Plan', detail: 'process answered assumptions; write the tasks of accepted proposals without them (or return a thin proposal), committed on their own; review and commit tasks built earlier and awaiting review; pick the tasks that can start, or close the open batch' },
    { title: 'Build', detail: 'one builder per task, inside its paths; in parallel worktrees when concurrency > 1 and no batch is open' },
    { title: 'Verify', detail: 'bring the work back, then `discipline tasks built --strict` (with `--affected` in batches): acceptance tests, tests with code, the gate, then the smoke command when the project has one; one repair attempt' },
    { title: 'Review', detail: 'the review loop over the units the batch built, once' },
    { title: 'Commit', detail: 'when agents commit: the full gate (and the smoke command, if any), then one commit with every task’s Task and Proposal trailers and a Verified line saying what ran; one repair over the batch when that gate fails; the branch pushed after it when agents push. A task in a unit that always needs a person waits for their approval (`discipline build approve`), and the loop goes on with the other tasks' },
    { title: 'Record', detail: 'log the run in .claude/review/runs.jsonl (`discipline build record`)' },
  ],
}

// Design notes:
// - The control flow is here; agents only run one step each. Bookkeeping steps run `discipline` commands
//   and return their JSON, so every decision the loop takes rests on the repository's state.
// - Builders run as `discipline:builder`; the plugin's hook confines their file edits to the task's paths
//   and docs/ (.claude/build/task.json, written by `discipline build prepare`, again with --resume for a
//   repair). The hook doesn't confine their shell commands beyond history and loop-state commands, so
//   `tasks built --strict` checks the tree afterwards: it refuses changes outside the task's paths,
//   docs/ and the branch work files, and review state for the task's own units. `build integrate`
//   refuses a worktree task when the repository changed meanwhile outside the records and the other
//   tasks' paths. What a shell command writes into docs/ or a work file is left to the review.
// - The builder's brief is the plan's `brief`: the task file, then the project's builder overlay
//   (.agents/overlays/builder.md) under "## This project", added by `discipline build plan`; the loop passes
//   it on unchanged, to the repair builder too.
// - Builders report their assumptions instead of listing them; the loop lists them in the repository,
//   so parallel builders never number items in the same checklist at once.
// - Nothing failing the gate is committed: `discipline build commit` runs the gate first. Nothing
//   unverified or unreviewed either: no commit while a task that failed verification has its changes in
//   the tree, and `--reviewed` refuses tasks whose recorded units (`tasks built --json`) await review.
// - Batches (`build.batch`, docs/proposals/gate-speed.md §3.4; decision 2026-12-14-one-commit-per-batch-
//   every-commit-passes-the-full-gate): verified tasks join the open batch, each verified with the affected
//   gate when the batch may hold more than one task. `discipline build plan --batch <open>` picks at most one
//   task to join it (built in place: the batch's work isn't committed, so no worktree) and says when it
//   must close (nothing more ready, the next task stands alone). The loop closes it itself, without another
//   plan, when it is full after a verification (`full`: the same first three rules as build.py
//   `batch_closes`), when a task fails, at the task or usage limit. Closing: one review of the batch's
//   units, then `build commit` with every task (the full gate, then one commit). A review that doesn't
//   complete stops the loop: the batch's work stays in the tree, and the next task's commit would take it
//   in. At the usage limit the batch is neither reviewed nor committed (the review runs under the same
//   usage guard): the loop stops and reports it uncommitted (confirmed, docs/assumptions/gate-speed.md).
//   With the default batch of one task, a round is exactly what it was before batches.
// - A batch whose full gate fails gets one repair builder with the gate's output and every task's brief,
//   confined to their joint paths (`build repair`), then the review of the batch's units and those the
//   repair changed (`build repair --end` prints them and adds them to the tasks; incremental: only what
//   the repair changed is stale) and the commit again. Still failing: nothing is committed, the tasks go back to building
//   (`build reopen`, so the tasks that depend on them don't start on code failing the gate), and the loop
//   stops. The project's smoke command (`smoke`, docs/proposals/gate-speed.md §3.8), when it has one, runs
//   after the gate in `tasks built --strict` and `build commit`; a failing one is handled as a failing gate.
// - When agents push (`commits.push` is `agent`, docs/proposals/gate-speed.md §3.6), every successful
//   commit is followed by `discipline build push` (the branch to its upstream, never forced, never the
//   default branch unless `commits.pushDefault`); a failed push is reported and stops the loop, the commit stays.
// - Review-pending tasks first (docs/proposals/gate-speed.md §3.7): when the plan lists tasks built but not
//   yet reviewed (`reviewPending`, built by another run or a person; `build plan` gives their recorded units,
//   paths and briefs), the round closes them as a batch of their own before building anything new: the
//   review loop over their units, then `build commit <ids> --reviewed` and the push when agents commit and
//   push (the batch repair too, when its gate fails). A review that doesn't complete stops the loop, nothing
//   built. Each is reviewed once per run: still pending after that, the loop stops and says so, naming the
//   requeue of its pending pairs for when they were reviewed before it was marked built. One whose units a
//   live review run holds (`reviewing`) is left to that run; a stop in that round names it (`reviewHeld` in
//   the result). With the review off (`review: false`) they are
//   left as they are.
// - Units that always need a person (`"human": true` in units.json, docs/proposals/gate-speed.md §3.8): a
//   task whose recorded units include one (`approval` in `tasks built --json` and in the plan) is built,
//   verified and reviewed as usual, but not committed: the loop logs that it waits for a person's approval
//   (`discipline build approve <task>`) and goes on with the other tasks, never stopping for it; the tasks
//   depending on it wait (the plan holds them back), and `build commit` sets its work aside while it commits
//   the others. Once approved, the plan lists it in `approval` with `approved`, and the loop commits it
//   (already reviewed) before building anything new, with the `Approved-by:` trailer `build commit` writes.
// - A builder that reports it didn't finish gets the repair attempt with its own problems as the brief.
// - A failure stops the loop rather than being worked around: a task that can't be verified after one
//   repair stays `building`, for a person or the next session, and the result says why.
// - Accepted proposals without tasks (docs/proposals/accept-to-build.md §3.2, §3.3, §3.5; decision
//   2026-12-16-accept-to-build-a-recorded-committed-acceptance-the-build-lo): after the answers step, when no
//   batch is open, each proposal in the plan's `toSlice`, in order, gets one slicing agent (`slice:<name>`,
//   the builder's type, confined by `discipline build prepare --slice` to docs/tasks/<name>/ and the
//   proposal's file) that follows `discipline doc tasks`: it writes the tasks, or returns the proposal.
//   `discipline build integrate --slice` then says from the repository what it left and, when agents commit, commits it
//   on its own ("Tasks for <name>" or "Return <name>: <n> questions", `Verified: none (records only)`),
//   before anything is built. A return is logged with its reasons and the loop goes on; a slicing agent that
//   fails, or leaves neither (or anything else it refuses), stops the loop, the tasks it wrote held
//   back as drafts. Then the plan runs again. Each proposal is sliced once per run; `skipped` ones are logged
//   once per run.
// - Every run ends by logging itself in .claude/review/runs.jsonl (`discipline build record`): when it
//   started, the agents it spawned (the review loop it calls logs its own run), the tasks it started,
//   the repair attempts, and the steps whose agent returned nothing (flakes).

const A = args || {}
const RP = 'discipline'
const BUILDER = 'discipline:builder'
const stopAt = A.stopAt || null
const stopAt5h = A.stopAt5h || null
const quotaArgs = [stopAt ? `--stop-at ${stopAt}` : '', stopAt5h ? `--stop-at-5h ${stopAt5h}` : ''].filter(Boolean).join(' ')
const doReview = A.review !== false
// What the runs log records: every agent spawned, and the steps whose agent returned nothing.
let spawned = 0
const flakes = []
const spawn = (prompt, opts) => {
  spawned += 1
  return Promise.resolve(agent(prompt, opts)).then((r) => {
    if (r === null || r === undefined) flakes.push({ step: opts.label })
    return r
  })
}

const TASK = {
  type: 'object',
  properties: {
    id: { type: 'string' }, title: { type: 'string' }, file: { type: 'string' }, proposal: { type: 'string' },
    owns: { type: 'array', items: { type: 'string' } }, units: { type: 'array', items: { type: 'string' } },
    brief: { type: 'string' }, alone: { type: 'boolean', description: 'committed in a batch of its own' },
  },
  required: ['id', 'title', 'file', 'owns', 'brief'],
}
const PLAN = {
  type: 'object',
  properties: {
    selected: { type: 'array', items: TASK },
    waiting: { type: 'array', items: { type: 'object' } },
    blocked: { type: 'array', items: { type: 'object' } },
    reviewPending: { type: 'array', items: { type: 'object' } },
    approval: { type: 'array', items: { type: 'object' }, description: 'reviewed tasks in units that need a person: id, approval (the units), approved, and what a commit needs (file, proposal, owns, units, brief)' },
    done: { type: 'number' },
    assumptions: { type: 'object', description: 'counts: open, blocking, answered, discuss, unclear' },
    settings: { type: 'object', description: 'build {concurrency, maxTasks, batch}, commits {by, push, pushDefault, granularity}, gate, affectedGate, smoke, fixGate, targetedChecks' },
    batch: { type: 'object', description: 'limits {tasks, lines}, open (task ids), lines, close (why the open batch closes now, "" while a task may join it)' },
    quota: { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] },
    toSlice: { type: 'array', items: { type: 'object' }, description: 'accepted proposals without tasks the loop writes tasks for: proposal, file, acceptedBy' },
    skipped: { type: 'array', items: { type: 'object' }, description: 'the other accepted proposals without tasks: proposal, why' },
    now:{ type: 'number', description: 'the time of the plan (ms); the first round\'s is when the run started' },
  },
  required: ['selected', 'waiting', 'settings', 'quota'],
}
const PREPARED = {
  type: 'object',
  properties: { ok: { type: 'boolean' }, path: { type: 'string' }, error: { type: 'string' } },
  required: ['ok'],
}
const ASSUMPTION = {
  type: 'object',
  properties: {
    question: { type: 'string' },
    options: { type: 'array', items: { type: 'string' }, description: 'at least two; the one you built first' },
    where: { type: 'string', description: 'the file (and line) it shows in' },
    context: { type: 'string', description: 'what the spec leaves open, in a line or two' },
  },
  required: ['question', 'options'],
}
const BUILT = {
  type: 'object',
  properties: {
    finished: { type: 'boolean', description: 'true when the task is built and your fast gate passes' },
    blocking: { ...ASSUMPTION, description: 'only when the brief leaves a blocking question: then you changed nothing' },
    assumptions: { type: 'array', items: ASSUMPTION },
    summary: { type: 'string', description: 'what you changed and the tests you added, in a few lines' },
    problems: { type: 'array', items: { type: 'string' }, description: 'anything you could not finish or verify' },
  },
  required: ['finished', 'assumptions', 'summary', 'problems'],
}
// The batch repair works for several tasks at once: each assumption names the task it belongs to, so it is
// listed under that task's proposal.
const BATCH_BUILT = {
  ...BUILT,
  properties: {
    ...BUILT.properties,
    assumptions: { type: 'array', items: { ...ASSUMPTION, properties: { ...ASSUMPTION.properties, task: { type: 'string', description: 'the id of the batch\'s task it belongs to' } } } },
  },
}
// What a slicing agent reports; the loop trusts the repository (`discipline build integrate --slice`), not this.
const SLICED = {
  type: 'object',
  properties: {
    finished: { type: 'boolean', description: 'true when you wrote the tasks, or returned the proposal' },
    outcome: { type: 'string', enum: ['tasks', 'returned'] },
    tasks: { type: 'array', items: { type: 'string' }, description: 'the ids of the tasks you wrote' },
    drafts: { type: 'array', items: { type: 'string' }, description: 'the draft tasks, each with its reason' },
    reasons: { type: 'array', items: { type: 'string' }, description: 'for a return: why it is back' },
    summary: { type: 'string' },
    problems: { type: 'array', items: { type: 'string' }, description: 'anything you could not do' },
  },
  required: ['finished', 'summary'],
}
const STEP = {
  type: 'object',
  properties: { ok: { type: 'boolean' }, output: { type: 'string', description: 'the command output, verbatim (last 40 lines)' } },
  required: ['ok', 'output'],
}

// Steps that run the project's gate can take minutes: a shell timeout that sends the command to the
// background leaves the agent without its exit status, and a passed verification was read as failed.
const LONG_RUN = 'It can take many minutes (it may run the project\'s gate): run it in the foreground with the longest timeout your shell tool allows (600000 ms), never in the background, and wait for it to exit. If it still does not finish, return ok=false with "timed out" in the output. '
const run = (label, phase, command, extra = '') => spawn(
  `From the repository root, run exactly \`${command}\` and nothing else. ${extra}${LONG_RUN}Return ok=true only if it exited 0, and its output verbatim (the last 40 lines) as \`output\`.`,
  { label, phase, schema: STEP, effort: 'low' },
)

// The builder's fast gate: the project's affected gate as a command when it has one (`affectedGate`,
// run over the files changed since the task's base), else the project's prose.
// `discipline gate --affected` runs the full gate when it has to (only deletions, no usable affectedGate),
// so the builder gets the same timeout lesson as LONG_RUN.
const fastGate = (settings) => settings.affectedGate
  ? '`discipline gate --affected` (the checks affected by the files you changed since the task started; it can run the full gate and take minutes: run it in the foreground with the longest timeout your shell tool allows (600000 ms), never in the background, and wait for it to exit)'
  : (settings.fixGate || 'the project’s lint and the affected tests')

const builderPrompt = (task, settings, where, fixing) =>`You are building task ${task.id} ("${task.title}") of an accepted proposal.
${where ? `Work in ${where} (a git worktree of the repository): cd there first; every path below is relative to it.` : 'Work in the repository root.'}

The task file (${task.file}), your brief:
-----
${task.brief}
-----

It owns: ${task.owns.join(', ')} (and you may update docs/). Stay inside those paths.
${fixing ? `\nThe task is not verified yet (\`discipline tasks built --strict\`, or the first builder stopped before finishing). Finish or fix what is reported below, then stop:\n${fixing}\n` : ''}
Follow the builder's rules (CLAUDE.md and /discipline:working: spec first, tests in the same change, assumptions built on and reported, never commit). While iterating run targeted checks (${settings.targetedChecks || 'the tests of what you touched'}); before you finish, run the fast gate: ${fastGate(settings)}. The loop runs the full gate (${settings.gate || 'the project gate'})${settings.smoke ? ` and then the project's smoke command (${settings.smoke}), which starts the product and checks it from outside,` : ''} itself.
Return finished=true only when the task is built and your fast gate passes. Report every assumption (question, options with the built one first, where it shows, a line of context). If the brief leaves a blocking question (a very high bar: its wrong answer would take the product or a large piece of work in a different direction, or destroy what can't be recovered), change nothing and return it under \`blocking\`.`

// The one repair of a batch whose full gate fails before its commit: every task's brief, their joint paths.
const batchRepairPrompt = (batch, settings, output) => {
  const owns = [...new Set(batch.flatMap((t) => t.owns))]
  // The commit was refused by the smoke command, not the gate: the repair is told so, and to run it.
  const smoke = Boolean(settings.smoke) && smokeFailed(output)
  return `You are repairing a batch of tasks of accepted proposals, built, verified and reviewed together: the project's full gate (${settings.gate || 'the project gate'})${settings.smoke ? `, or the smoke command run after it (${settings.smoke}),` : ''} fails on them, so nothing is committed.
Work in the repository root.

The tasks, each with its brief:
${batch.map((t) => `----- ${t.id} ("${t.title}"), ${t.file}\n${t.brief}`).join('\n')}
-----

Together they own: ${owns.join(', ')} (and you may update docs/). Stay inside those paths.

${smoke ? `The full gate passed; the smoke command (${settings.smoke}) fails. Its output:` : "The gate's output:"}
${output}

${smoke ? 'Find why the smoke command fails' : 'Find why the gate fails'} and fix it within what the briefs ask for: fix the code, not the tests or the checks. Follow the builder's rules (CLAUDE.md and /discipline:working: spec first, tests in the same change, assumptions built on and reported, never commit). While iterating run the checks that failed (${settings.targetedChecks || 'the tests of what you touched'}); before you finish, run the fast gate: ${fastGate(settings)}${smoke ? `, and then the smoke command itself (${settings.smoke})` : ''}. The loop runs the full gate${settings.smoke ? ' and the smoke command' : ''} again itself.
Return finished=true only when the failure is fixed and your fast gate passes${smoke ? ', and the smoke command passes too' : ''}. Report every assumption (question, options with the built one first, where it shows, a line of context, and in \`task\` the id of the task above it belongs to).`
}

// Whether the open batch is full after a verification: the first three rules of build.py `batch_closes`,
// with its words (a task in it stands alone, N tasks, M changed lines); "" while another task may join.
const full = (batch, lines, limits) => batch.some((t) => t.alone) ? 'a task in it stands alone'
  : batch.length >= (limits.tasks || 1) ? `it holds ${batch.length} task${batch.length === 1 ? '' : 's'}, the limit`
    : limits.lines && lines >= limits.lines ? `it changed ${lines} lines, the limit is ${limits.lines}` : ''

// `discipline build commit` says this when the gate fails (build.py GATE_FAILS), or the smoke command after it
// (SMOKE_FAILS): the batch repair starts on either.
const GATE_FAILS = 'nothing committed: the gate'
const SMOKE_FAILS = 'nothing committed: the smoke command'
// Whether `build commit` was refused by the smoke command rather than the gate: the refusal that comes first
// decides, since a failing gate's output (its tail) may itself quote the smoke refusal, in a test of it.
const smokeFailed = (output) => {
  const s = String(output || '')
  const i = s.indexOf(SMOKE_FAILS)
  const g = s.indexOf(GATE_FAILS)
  return i >= 0 && (g < 0 || i < g)
}

// The JSON line `tasks built --json` printed, from a step's verbatim output (null when there is none).
const builtJson = (output) => {
  const line = String(output || '').split('\n').reverse().find((l) => l.trim().startsWith('{'))
  try { return line ? JSON.parse(line) : null } catch (e) { return null }
}

const results = { built: [], committed: [], assumptions: 0, failures: [], problems: [], rounds: 0, sliced: [], returned: [] }
let stopped = null
const maxTasks = A.maxTasks || null
let started = 0
let answersTried = -1 // the answered count last processed: never retried while it stays the same
let runStarted = null // the first plan's `now`: when this run started
const tasksStarted = []
let repairs = 0
const pendingTried = new Set() // review-pending tasks this run reviewed: never reviewed twice
const sliceTried = new Set() // proposals this run wrote tasks for (or returned): never sliced twice
const skipLogged = new Set() // `skipped` proposals, with their reason, logged once per run
// The open batch: tasks verified and not yet reviewed and committed, with the lines of code they changed.
let open = []
let openLines = 0
let limits = { tasks: 1, lines: null } // build.batch as the plan gives it: one task without an affectedGate
let settings = {}
const ids = (batch) => batch.map((t) => t.id).join(' ')
// Tasks waiting for a person's approval (units that need one): logged once each, named in the result, and
// never a reason to stop. `approvalTried`: approved tasks this run tried to commit, never tried twice.
const awaiting = new Set()
const approvalTried = new Set()
// Approved tasks held out of a commit for a recheck after their review (`closeBatch`): a later round's plan
// commits them (`approvedNow`) or notes them as waiting again (`noteApproval`); whatever is left when the
// run ends is built, reviewed, approved and uncommitted, and the result names it (`approvedUncommitted`).
const recheckPending = new Set()
const needsApproval = (t) => Array.isArray(t.approval) && t.approval.length > 0 && !t.approved
const noteApproval = (waiting) => {
  for (const t of waiting) {
    recheckPending.delete(t.id)
    if (awaiting.has(t.id)) continue
    awaiting.add(t.id)
    log(`${t.id} changes ${t.approval.join(', ')}, which needs a person's approval before it is committed: it waits (\`discipline build approve ${t.id}\`, then \`discipline build commit ${t.id}\` or the next build-loop run); building on with the other tasks`)
  }
}

// The review loop over the units a batch built; true when it reviewed them all.
const reviewUnits = async (units) => {
  phase('Review')
  // Nothing the review looks at changed (docs, or files globalExclude leaves out): there is nothing to
  // review, and a review loop without units would review every stale unit of the repository instead.
  if (!units.length) {
    log('the batch changed no reviewed unit: nothing to review')
    return true
  }
  try {
    const rev = await workflow('discipline:review-loop', { units, ...(stopAt ? { stopAt } : {}), ...(stopAt5h ? { stopAt5h } : {}) })
    const ok = !!rev && !rev.aborted && !rev.stoppedForQuota && !(rev.failedUnits && rev.failedUnits.length)
    if (rev && rev.stoppedForQuota) stopped = stopped || 'usage limit reached during the review'
    if (!ok) log('the review did not complete; the built tasks stay review-pending and are not committed')
    return ok
  } catch (e) {
    log(`the review loop could not run here (${String(e).slice(0, 200)}); run /discipline:review-loop, then commit`)
    return false
  }
}

// List assumptions in docs/assumptions/ (the loop does it, so parallel builders never number items at once).
const listAssumptions = async (label, items, id) => {
  const listed = await spawn(
    `From the repository root: write this JSON verbatim to .claude/build/assumptions.json (a quoted heredoc, so nothing is interpolated), run \`${RP} assumptions add --json .claude/build/assumptions.json && rm .claude/build/assumptions.json\`, and return ok=true if it exited 0 with its output.\n${JSON.stringify(items)}`,
    { label, phase: 'Verify', schema: STEP, effort: 'low' },
  )
  if (listed && listed.ok) results.assumptions += items.length
  else results.failures.push({ id, why: 'could not list its assumptions: ' + JSON.stringify(items).slice(0, 300) })
}

// The task a batch repair's assumption belongs to: the one it names, else the batch's first.
const ownerOf = (batch, x) => batch.find((t) => t.id === x.task) || batch[0]

// One repair of a batch whose full gate failed (`failed`, the commit step's result): confined to the tasks'
// joint paths, then the review of what it changed and the commit again. Returns the last commit's result,
// or null when the review didn't complete. The review covers the batch's units and those the repair
// changed (`build repair --end` prints them, and adds them to the tasks, so `--reviewed` waits for them).
const repairBatch = async (round, batch, units, command, failed) => {
  const confined = await run(`confine:${round}`, 'Commit', `${RP} build repair ${ids(batch)}`)
  if (!confined || !confined.ok) return { ok: false, output: `could not confine the repair to the batch: ${confined ? confined.output : 'the step failed'}` }
  repairs += 1
  const fix = await spawn(batchRepairPrompt(batch, settings, failed.output), { label: `batch-repair:${round}`, phase: 'Commit', schema: BATCH_BUILT, agentType: BUILDER })
  const ended = await run(`unconfine:${round}`, 'Commit', `${RP} build repair --end`)
  if (!fix || fix.finished === false) return { ok: false, output: `the repair did not finish: ${fix ? (fix.problems || []).join('; ') : 'the step failed'}` }
  const items = (fix.assumptions || []).map((x) => { const t = ownerOf(batch, x); return { ...x, proposal: t.proposal, task: t.id } })
  if (items.length) await listAssumptions(`assumptions:batch-repair:${round}`, items, batch[0].id)
  const touched = builtJson(ended && ended.output)
  const reviewed = [...new Set([...units, ...(touched && Array.isArray(touched.units) ? touched.units : [])])]
  if (doReview && !(await reviewUnits(reviewed))) return null // not reviewed: not committed, and not reopened
  return run(`commit-again:${round}`, 'Commit', command)
}

// Close the open batch: one review of its units, then one commit through the full gate when agents commit.
// `unverified`: tasks whose integrated changes failed verification, which a commit would take in too.
// `quota`: the usage limit is reached, so the review (under the same usage guard) would stop at once:
// nothing is reviewed or committed, and the batch is reported as uncommitted.
// `approvedOnly`: a batch of tasks a person approved, reviewed already: committed without another review.
// A task that needs a person's approval is reviewed with the batch, then left out of the commit (it waits,
// `noteApproval`); the others are committed. An approved one is committed by a later round (`approvedNow`).
// A batch of approved tasks whose commit gate fails is not repaired: a person fixes it.
const closeBatch = async (round, why, unverified = [], quota = false, approvedOnly = false) => {
  const all = open
  open = []
  openLines = 0
  if (!all.length) return
  if (all.length > 1 || limits.tasks > 1) log(`the batch of ${all.map((t) => t.id).join(', ')} closes: ${why}`)
  const agentsCommit = settings.commits && settings.commits.by === 'agent'
  if (quota) {
    // Assumed (review-loop#3, docs/assumptions/gate-speed.md): the batch is left verified, unreviewed and
    // uncommitted at a usage stop, rather than reviewed past the limit.
    log(`not reviewed or committed: the usage limit is reached; review and commit ${ids(all)} before building on`)
    if (agentsCommit) results.uncommitted = all.map((t) => t.id)
    stopped = stopped || `usage limit reached: ${all.map((t) => t.id).join(', ')} verified, not reviewed or committed`
    return
  }
  const units = [...new Set(all.flatMap((t) => t.units || []))]
  const reviewed = !doReview ? false : approvedOnly ? true : await reviewUnits(units)
  if (agentsCommit && unverified.length) {
    log(`not committed: ${unverified.join(', ')} failed verification with its changes in the tree, and a commit would take them in too`)
    results.uncommitted = all.map((t) => t.id)
    return
  }
  if (doReview && !reviewed) {
    // Its work stays in the tree: the next task's commit would take it in unreviewed, so the loop stops.
    if (agentsCommit) results.uncommitted = all.map((t) => t.id)
    stopped = stopped || `the review of ${all.map((t) => t.id).join(', ')} did not complete; nothing committed`
    return
  }
  // Reviewed: a task that needs a person's approval waits for it, uncommitted; the others go on. Just
  // reviewed (not `approvedOnly`), a task the plan listed as approved waits too: its `approved` predates the
  // review, whose fixes may have voided it (gate-speed#a79, a80); the next plan says whether it still holds,
  // and commits it then.
  const reviewedNow = doReview && !approvedOnly
  const hasApproval = (t) => Array.isArray(t.approval) && t.approval.length > 0
  const waits = (t) => needsApproval(t) || (reviewedNow && hasApproval(t))
  noteApproval(all.filter(needsApproval))
  const recheck = all.filter((t) => reviewedNow && hasApproval(t) && !needsApproval(t))
  if (agentsCommit) recheck.forEach((t) => recheckPending.add(t.id))
  if (recheck.length) log(`${ids(recheck)} approved before ${recheck.length === 1 ? 'its' : 'their'} review: committed in a later round if the approval still holds after it`)
  const batch = all.filter((t) => !waits(t))
  if (!agentsCommit || !batch.length) return
  phase('Commit')
  const command = `${RP} build commit ${ids(batch)}${doReview ? ' --reviewed' : ''}`
  let c = await run('commit:' + round, 'Commit', command)
  const gateFailed = c && !c.ok && (String(c.output || '').includes(GATE_FAILS) || String(c.output || '').includes(SMOKE_FAILS))
  if (gateFailed && approvedOnly) {
    // Assumed (review-loop#2, docs/assumptions/gate-speed.md#a83): approved by a person, so no agent repairs it
    // (a repair would change code a person must look at, and void the approval). It stays built, reviewed
    // and approved; a person fixes it, or approves the fix.
    const what = smokeFailed(c.output) ? 'the smoke command' : 'the full gate'
    results.failures.push({ id: ids(batch).replace(/ /g, ','), why: `${what} fails at the commit of approved work, not repaired by an agent: ${String(c.output || '').slice(-400)}` })
    stopped = stopped || `${what} fails for ${batch.map((t) => t.id).join(', ')}, which a person approved: nothing committed and nothing repaired; a person fixes it (and approves the fix), then commits`
    return
  }
  if (gateFailed) {
    log(`${smokeFailed(c.output) ? 'the smoke command' : 'the full gate'} fails for ${batch.map((t) => t.id).join(', ')}: one repair over the batch`)
    c = await repairBatch(round, batch, units, command, c)
    if (c === null) { stopped = stopped || 'the review of the batch repair did not complete; nothing committed'; return }
    if (!c || !c.ok) {
      await run(`reopen:${round}`, 'Commit', `${RP} build reopen ${ids(batch)}`)
      const what = c && smokeFailed(c.output) ? 'the smoke command' : 'the full gate'
      results.failures.push({ id: batch.map((t) => t.id).join(','), why: `${what} still fails after one repair: ${c ? String(c.output || '').slice(-400) : 'the step failed'}` })
      stopped = stopped || `${what} fails for ${batch.map((t) => t.id).join(', ')} after one repair: nothing committed, the tasks are building again`
      return
    }
  }
  if (c && c.ok) {
    results.committed.push(...batch.map((t) => t.id))
    batch.forEach((t) => awaiting.delete(t.id)) // approved and committed: nothing waits any more
    // New files the commit left out (someone else's) are named on this line: keep it in the run's log.
    const left = (c.output || '').split('\n').find((l) => l.startsWith('left out, '))
    if (left) { log(left.trim()); results.leftOut = (results.leftOut || []).concat(left.trim()) }
    if (settings.commits && settings.commits.push === 'agent') {
      // Agents push (`commits.push`): the branch to its upstream after each commit. A failed push stops
      // the loop; the commit stays.
      const p = await run('push:' + round, 'Commit', `${RP} build push`)
      if (p && p.ok) results.pushed = (results.pushed || []).concat(batch.map((t) => t.id))
      else {
        results.failures.push({ id: batch.map((t) => t.id).join(','), why: `committed, not pushed: ${p ? String(p.output || '').slice(-400) : 'the step failed'}` })
        stopped = stopped || `the push failed after committing ${batch.map((t) => t.id).join(', ')}: the commit stays; see failures for why. A person decides whether to push it: never with --force, and not to the default branch unless commits.pushDefault allows it`
      }
    }
  } else {
    results.failures.push({ id: batch.map((t) => t.id).join(','), why: `not committed: ${c ? c.output.slice(-400) : 'the step failed'}` })
    stopped = stopped || 'commit failed'
  }
}

// ---------------------------------------------------------------- Writing an accepted proposal's tasks
const slicePrompt = (s) => `You are writing the tasks of the accepted proposal ${s.proposal} (${s.file}${(s.acceptedBy || []).length ? `, accepted by ${s.acceptedBy.join(', ')}` : ''}) inside the build-loop workflow. This step writes tasks; it builds nothing.
Work in the repository root.

Run \`discipline doc tasks\` and follow that guide for this proposal: read it and what it rests on, run its substance check, then either write its tasks (\`discipline tasks new "<title>" --proposal ${s.proposal} ...\`, filling in each brief; a step you can't slice with confidence becomes a \`--draft\` task with the reason), or, when the proposal fails the check as a whole, return it (\`discipline proposals return ${s.proposal} --reason ... --question ...\`) and write no task.

Change only docs/tasks/${s.proposal}/ and, for a return, ${s.file}: the plugin's hook refuses edits anywhere else, and the loop refuses the slicing if anything else changed. In this step \`discipline tasks new\` and \`discipline proposals return\` for this proposal are the commands you run that change the records; your agent instructions forbid \`discipline tasks\` commands otherwise, and that still holds for every other one. Never commit: the loop commits the tasks, or the return, on their own.
Return finished=true with outcome "tasks" and the ids written (drafts named in \`drafts\` with their reasons), or outcome "returned" with the reasons; finished=false with the problems when you could do neither.`

// What `discipline build integrate --slice` printed (its JSON line), null when there is none.
const slicedJson = (output) => {
  const j = builtJson(output)
  return j && typeof j.outcome === 'string' ? j : null
}

// Write one proposal's tasks (or return it): "" when done, else why the loop stops.
const sliceProposal = async (s) => {
  const name = s.proposal
  const confined = await run(`confine-slice:${name}`, 'Plan', `${RP} build prepare --slice ${name}`)
  if (!confined || !confined.ok) {
    const why = `could not confine the slicing: ${confined ? String(confined.output || '').slice(-400) : 'the step failed'}`
    results.failures.push({ id: name, why })
    return `the tasks of ${name} are not written: ${why}`
  }
  const agentsCommit = settings.commits && settings.commits.by === 'agent'
  const r = await spawn(slicePrompt(s), { label: `slice:${name}`, phase: 'Plan', schema: SLICED, agentType: BUILDER })
  if (!r || r.finished === false) {
    // Released, and whatever it wrote held back as drafts: nothing is built from a half-written set.
    const end = await run(`sliced:${name}`, 'Plan', `${RP} build integrate --slice ${name} --failed`)
    const why = r ? `the slicing agent did not finish: ${(r.problems || []).join('; ') || r.summary || 'nothing said'}` : 'the slicing agent failed'
    results.failures.push({ id: name, why: `${why}${end ? `; ${String(end.output || '').slice(-300)}` : ''}` })
    return `the tasks of ${name} are not written: ${why}; nothing of it is built`
  }
  const end = await run(`sliced:${name}`, 'Plan', `${RP} build integrate --slice ${name}${agentsCommit ? ' --commit' : ''}`)
  const got = end && end.ok ? slicedJson(end.output) : null
  if (!got) {
    const why = end ? String(end.output || '').slice(-400) : 'the step failed'
    results.failures.push({ id: name, why: `the slicing was refused: ${why}` })
    return `the tasks of ${name} are not written: ${why}; nothing of it is built`
  }
  const committed = got.committed ? ` (committed ${got.committed})` : ''
  if (got.outcome === 'returned') {
    const reasons = Array.isArray(got.reasons) ? got.reasons : []
    log(`${name} is returned to its author${committed}: ${reasons.join('; ') || 'see its "Returned" section'}`)
    results.returned.push({ proposal: name, reasons, questions: got.questions || 0 })
  } else {
    const written = Array.isArray(got.tasks) ? got.tasks : []
    const drafts = Array.isArray(got.drafts) ? got.drafts : []
    log(`wrote ${written.length} task${written.length === 1 ? '' : 's'} for ${name}${drafts.length ? ` (${drafts.length} draft${drafts.length === 1 ? '' : 's'}, waiting for a session: ${drafts.join(', ')})` : ''}${committed}`)
    results.sliced.push({ proposal: name, tasks: written, drafts })
  }
  return ''
}

// The review-pending tasks the current round left to a live review run: whatever stops the loop in that
// round, the result names them (`reviewHeld`), as they are built and uncommitted.
let heldThisRound = []
for (let round = 1; ; round++) {
  heldThisRound = []
  // ---------------------------------------------------------------- Plan
  phase('Plan')
  const want = A.concurrency ? `--max ${A.concurrency}` : ''
  const joining = open.length ? `--batch ${ids(open)}` : ''
  const plan = await spawn(
    `Run exactly \`${[`${RP} build plan`, want, joining, quotaArgs].filter(Boolean).join(' ')}\` from the repository root and return its JSON output as the structured result, unchanged. Do nothing else.`,
    { label: `plan:${round}`, phase: 'Plan', schema: PLAN, effort: 'low' },
  )
  if (!plan) { await closeBatch(round, 'the plan step failed'); stopped = stopped || 'the plan step failed'; break }
  if (runStarted === null && typeof plan.now === 'number') runStarted = plan.now
  results.rounds = round
  settings = plan.settings || {}
  limits = (plan.batch && plan.batch.limits) || { tasks: 1, lines: null }
  const limit = maxTasks || (settings.build && settings.build.maxTasks) || 8
  if (!plan.quota.ok) { await closeBatch(round, 'the usage limit is reached', [], true); stopped = stopped || 'usage limit reached'; break }
  const answered = (plan.assumptions && plan.assumptions.answered) || 0
  if (answered && answered !== answersTried) {
    answersTried = answered
    // Answers first: a change becomes a task, and an answered blocking question releases its task.
    const done = await spawn(
      `People answered ${answered} assumption(s) in docs/assumptions/. Process them as \`discipline doc answers\` describes (run it and follow it), from the repository root. Return ok=true when each answered item is settled, and a short summary as \`output\`.`,
      { label: `answers:${round}`, phase: 'Plan', schema: STEP },
    )
    if (done && done.ok) { log(`processed ${answered} answered assumption(s)`); continue }
    log('could not process the answered assumptions; building on')
  }
  // Accepted proposals without tasks (docs/proposals/accept-to-build.md §3.3): the ones the loop may not
  // slice are logged once per run with the reason; the others get their tasks written, each committed on its
  // own when agents commit, then the plan runs again before anything is built. Not while a batch is open:
  // its work is in the tree, and it closes first.
  for (const s of (plan.skipped || []).filter((x) => x && x.proposal)) {
    const key = `${s.proposal}: ${s.why}`
    if (skipLogged.has(key)) continue
    skipLogged.add(key)
    log(`${s.proposal} is accepted without tasks, and the loop doesn't write them: ${s.why || 'no reason given'}`)
    results.skipped = (results.skipped || []).concat({ proposal: s.proposal, why: s.why || '' })
  }
  const toSlice = !open.length ? (plan.toSlice || []).filter((s) => s && s.proposal && !sliceTried.has(s.proposal)) : []
  if (toSlice.length) {
    for (const s of toSlice) {
      sliceTried.add(s.proposal)
      const why = await sliceProposal(s)
      if (why) { stopped = why; break }
    }
    if (stopped) break
    continue
  }
  // Tasks built earlier (another run, a person) and awaiting review: reviewed and committed first, as a
  // batch of their own, before anything new is built (docs/proposals/gate-speed.md §3.7). Not with the
  // review off, and not the open batch's own tasks (built, so listed too).
  // A task whose units a live review run holds (`reviewing`) is left to that run this round: two review
  // loops never work on one unit.
  const listed = doReview && !open.length ? (plan.reviewPending || []).filter((t) => t && t.id) : []
  const held = listed.filter((t) => Array.isArray(t.reviewing) && t.reviewing.length)
  heldThisRound = held
  if (held.length) log(`round ${round}: ${held.map((t) => `${t.id} (${t.reviewing.join(', ')})`).join(', ')} awaiting review, left to the review run working on ${held.length === 1 ? 'its' : 'their'} units`)
  const pending = listed.filter((t) => !held.includes(t))
  if (pending.length) {
    const again = pending.filter((t) => pendingTried.has(t.id))
    if (again.length) {
      // Reviewed in this run already and still pending: the review left pairs for a later run, or found
      // them current because they were reviewed before the task was marked built (then running the review
      // loop again changes nothing, so the stop names the requeue of the pending pairs). No retrying.
      const lensesOf = {}
      again.flatMap((t) => t.pairs || []).forEach((p) => {
        const [u, l] = String(p).split(':')
        if (u && l) lensesOf[u] = [...new Set([...(lensesOf[u] || []), l])]
      })
      const requeue = Object.entries(lensesOf).map(([u, ls]) => `\`discipline review requeue --unit ${u} ${ls.map((l) => `--lens ${l}`).join(' ')} --reason "<why>"\``).join(', ')
      stopped = `${again.map((t) => t.id).join(', ')} still await${again.length === 1 ? 's' : ''} review after this run reviewed ${again.length === 1 ? 'it' : 'them'}: run /discipline:review-loop over ${again.length === 1 ? 'its' : 'their'} units, then build again${requeue ? `; if that review finds every pair current (reviewed before the task was marked built), requeue the pending pairs first: ${requeue}` : ''}`
      results.reviewPending = again.map((t) => t.id)
      break
    }
    pending.forEach((t) => pendingTried.add(t.id))
    log(`round ${round}: ${pending.map((t) => t.id).join(', ')} built earlier and awaiting review: reviewing ${settings.commits && settings.commits.by === 'agent' ? 'and committing ' : ''}${pending.length === 1 ? 'it' : 'them'} before building anything new`)
    // Their recorded units (`tasks built`), else the units of the pairs still pending.
    open = pending.map((t) => ({ owns: [], brief: '', title: t.id, file: '', ...t,
      units: Array.isArray(t.units) && t.units.length ? t.units : [...new Set((t.pairs || []).map((p) => String(p).split(':')[0]))] }))
    await closeBatch(round, 'built earlier, awaiting review')
    if (stopped) break
    continue
  }
  // Reviewed tasks that need a person (gate-speed.md §3.8): the ones still waiting are logged, and the loop
  // builds on; the ones a person approved are committed (when agents commit) before anything new is built.
  const approvals = !open.length ? (plan.approval || []).filter((t) => t && t.id) : []
  noteApproval(approvals.filter(needsApproval))
  const approvedNow = settings.commits && settings.commits.by === 'agent'
    ? approvals.filter((t) => t.approved && !approvalTried.has(t.id)) : []
  if (approvedNow.length) {
    approvedNow.forEach((t) => { approvalTried.add(t.id); recheckPending.delete(t.id) }) // committed, or named in failures
    log(`round ${round}: ${approvedNow.map((t) => `${t.id} (approved by ${t.approvedBy || 'a person'})`).join(', ')}: committing ${approvedNow.length === 1 ? 'it' : 'them'} before building anything new`)
    open = approvedNow.map((t) => ({ owns: [], brief: '', title: t.id, file: '', ...t }))
    await closeBatch(round, 'approved by a person', [], false, true)
    if (stopped) break
    continue
  }
  const picked = plan.selected.slice(0, Math.max(0, limit - started))
  if (!picked.length && open.length) {
    // The open batch can take no more: close it, then plan again (its review makes its tasks done, so the
    // tasks depending on them may be ready), unless the task limit is reached.
    await closeBatch(round, (plan.batch && plan.batch.close) || (started >= limit ? `task limit reached (${limit})` : 'nothing more is ready'))
    if (!stopped && started >= limit) stopped = `task limit reached (${limit})`
    if (stopped) break
    continue
  }
  if (!picked.length) {
    stopped = started >= limit ? `task limit reached (${limit})` : (plan.waiting.length ? 'nothing ready: every remaining task waits (see waiting)' : 'nothing left to build')
    results.waiting = plan.waiting
    results.blocked = plan.blocked || []
    break
  }
  started += picked.length
  tasksStarted.push(...picked.map((t) => t.id))
  const parallel = picked.length > 1
  log(`round ${round}: building ${picked.map((t) => t.id).join(', ')}${parallel ? ' in parallel worktrees' : ''}${open.length ? ` (joining the batch of ${open.map((t) => t.id).join(', ')})` : ''}`)
  const joins = open.length ? ` --batch ${ids(open)}` : ''
  // Verified with the affected gate when the batch may hold more than one task; the full gate runs at its commit.
  const scope = limits.tasks > 1 ? ' --affected' : ''

  // ---------------------------------------------------------------- Build
  phase('Build')
  const built = await pipeline(
    picked,
    (task) => spawn(
      `From the repository root run exactly \`${RP} build prepare ${task.id}${parallel ? ' --worktree' : ''}${joins}\`. Return ok=true if it exited 0, its JSON's \`path\` as \`path\`, and otherwise its error as \`error\`. Do nothing else.`,
      { label: `prepare:${task.id}`, phase: 'Build', schema: PREPARED, effort: 'low' },
    ),
    (prep, task) => {
      if (!prep || !prep.ok) return { task, failed: `could not prepare: ${prep ? prep.error : 'the step failed'}` }
      return spawn(builderPrompt(task, settings, parallel ? prep.path : null, null),
        { label: `build:${task.id}`, phase: 'Build', schema: BUILT, agentType: BUILDER })
        .then((b) => ({ task, prep, b }))
    },
  )

  // ---------------------------------------------------------------- Verify, one task at a time
  phase('Verify')
  const verified = []
  const unverified = [] // integrated, then failed verification: their changes are in the tree
  let halt = null // a failure: the tasks verified beside it are still reviewed and committed, then the loop stops
  for (const r of built) {
    const { task } = r
    if (r.failed || !r.b) {
      results.failures.push({ id: task.id, why: r.failed || 'the builder failed' })
      halt = halt || `${task.id} could not be built${parallel ? ` (its worktree is kept; \`${RP} build cleanup\` removes it)` : ' and stays building'}`
      continue
    }
    const items = (r.b.assumptions || []).map((x) => ({ ...x, proposal: task.proposal, task: task.id }))
    if (r.b.blocking) items.push({ ...r.b.blocking, proposal: task.proposal, task: task.id, blocking: true })
    if (items.length) await listAssumptions(`assumptions:${task.id}`, items, task.id)
    if (r.b.blocking) {
      await run(`integrate:${task.id}`, 'Verify', `${RP} build integrate ${task.id} && ${RP} tasks set ${task.id} ready`)
      log(`${task.id} waits on a blocking question; nothing built`)
      continue
    }
    const integrated = await run(`integrate:${task.id}`, 'Verify', `${RP} build integrate ${task.id}`)
    if (!integrated || !integrated.ok) {
      results.failures.push({ id: task.id, why: `could not integrate: ${integrated ? integrated.output.slice(-600) : 'the step failed'}` })
      halt = halt || `${task.id} could not be brought into the repository and stays building`
      continue
    }
    // From here its changes are in the tree: until it verifies, nothing is committed beside it.
    const problems = (r.b.problems || []).filter(Boolean)
    if (problems.length) results.problems.push({ id: task.id, finished: r.b.finished !== false, problems })
    let check = r.b.finished === false
      ? { ok: false, output: `The builder stopped before finishing. What it reported as not done:\n${problems.map((x) => `- ${x}`).join('\n') || '- (nothing said; check the brief against what was built)'}` }
      : await run(`built:${task.id}`, 'Verify', `${RP} tasks built ${task.id} --strict${scope} --json`)
    if (check && !check.ok) {
      // One repair, in the repository itself (the work is integrated by now), confined to the task again.
      const resumed = await run(`resume:${task.id}`, 'Verify', `${RP} build prepare ${task.id} --resume`)
      if (resumed && resumed.ok) repairs += 1
      const repair = resumed && resumed.ok
        ? await spawn(builderPrompt(task, settings, null, check.output), { label: `repair:${task.id}`, phase: 'Verify', schema: BUILT, agentType: BUILDER })
        : null
      if (repair && repair.finished !== false) check = await run(`built-again:${task.id}`, 'Verify', `${RP} build integrate ${task.id} && ${RP} tasks built ${task.id} --strict${scope} --json`)
      else if (repair) check = { ok: false, output: `the repair did not finish either: ${(repair.problems || []).join('; ')}` }
      else if (!resumed || !resumed.ok) check = { ok: false, output: `could not confine the repair to the task: ${resumed ? resumed.output : 'the step failed'}` }
      // Resumed but not integrated again: clear the task file the resume wrote (integrate does, for a task
      // built in place), so a builder used by hand later isn't confined to this task.
      if (resumed && resumed.ok && !(repair && repair.finished !== false)) await run(`release:${task.id}`, 'Verify', `${RP} build integrate ${task.id}`)
    }
    if (!check || !check.ok) {
      results.failures.push({ id: task.id, why: `verification failed: ${check ? check.output.slice(-600) : 'the step failed'}` })
      halt = halt || `${task.id} failed verification and stays building`
      unverified.push(task.id)
      continue
    }
    // The units `tasks built` recorded (what the task really changed, docs/ included), not the plan's guess.
    const rec = builtJson(check.output)
    // `approval`: the units of it that need a person before it is committed (`tasks built --json`).
    verified.push({ ...task, ...(rec && Array.isArray(rec.units) ? { units: rec.units } : {}),
      approval: rec && Array.isArray(rec.approval) ? rec.approval : [], lines: (rec && Number(rec.lines)) || 0 })
    results.built.push(task.id)
  }

  // ---------------------------------------------------------------- Review and commit, when the batch closes
  open.push(...verified)
  openLines += verified.reduce((n, t) => n + t.lines, 0)
  const why = halt ? 'a task failed' : full(open, openLines, limits)
  if (open.length && why) await closeBatch(round, why, unverified)
  else if (open.length) log(`the batch of ${open.map((t) => t.id).join(', ')} stays open (${openLines} lines changed)`)
  if (halt && !stopped) stopped = halt
  if (stopped) break
}
// Held review-pending tasks are built and uncommitted: the result names them, so a stop that says nothing
// is left (or names another cause) doesn't read as all work done.
if (heldThisRound.length) {
  results.reviewHeld = heldThisRound.map((t) => t.id)
  const awaits = heldThisRound.map((t) => `${t.id} awaits the review run on ${t.reviewing.join(', ')}`).join('; ')
  stopped = stopped ? `${stopped}; ${awaits}` : awaits
}

// Tasks waiting for a person's approval are built, reviewed and uncommitted: the result names them, and so
// does the stop reason, so a run that ends with nothing left to build doesn't read as all work committed.
if (awaiting.size) {
  results.awaitingApproval = [...awaiting]
  const waits = `${results.awaitingApproval.join(', ')} ${awaiting.size === 1 ? 'waits' : 'wait'} for a person's approval (\`discipline build approve <task>\`)`
  stopped = stopped ? `${stopped}; ${waits}` : waits
}

// Approved tasks held back for a recheck after their review that no later round committed (the loop stopped
// in the same round, or before the next plan said whether the approval still holds): named in the result.
if (recheckPending.size) {
  results.approvedUncommitted = [...recheckPending]
  const held = `${results.approvedUncommitted.join(', ')} ${recheckPending.size === 1 ? 'was' : 'were'} approved before ${recheckPending.size === 1 ? 'its' : 'their'} review and ${recheckPending.size === 1 ? 'is' : 'are'} not committed: if the approval still holds, \`discipline build commit <task> --reviewed\` or the next build-loop run commits ${recheckPending.size === 1 ? 'it' : 'them'}`
  stopped = stopped ? `${stopped}; ${held}` : held
}

// ---------------------------------------------------------------- Record
// The run for the runs log; `agents` counts this record step too.
phase('Record')
const runInfo = { started: runStarted, agents: spawned + 1, tasks: tasksStarted, repairs, flakes: flakes.slice() }
const logged = await spawn(
  `From the repository root: write this JSON verbatim to .claude/build/run.json (a quoted heredoc, so nothing is interpolated), run \`${RP} build record .claude/build/run.json && rm .claude/build/run.json\`, and return ok=true if it exited 0 with its output.\n${JSON.stringify(runInfo)}`,
  { label: 'record', phase: 'Record', schema: STEP, effort: 'low' },
)
if (!logged || !logged.ok) log('could not log this run in .claude/review/runs.jsonl')

return { stopped, ...results, run: runInfo }
