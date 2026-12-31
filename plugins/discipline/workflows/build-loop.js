export const meta = {
  name: 'build-loop',
  description: 'Build accepted proposals: plan ready tasks → builder per task → verify (tests, gate) → list assumptions → review loop → commit, a task or a batch at a time, until nothing is ready',
  whenToUse: 'To build the tasks of accepted proposals unattended. Each round plans what can start (`discipline build plan`), builds it, verifies it with `discipline tasks built`, and lists the builders’ assumptions; when the batch closes (`build.batch`, one task by default), it runs the review loop over what the batch built, and commits it when the commit policy lets agents commit. Args: { maxTasks?: number (default build.maxTasks, 8), concurrency?: number (default build.concurrency, 1; more builds tasks whose paths don’t overlap in parallel worktrees), review?: boolean (default true), stopAt?: number, stopAt5h?: number (usage limits, as in the review loop) }. Progress: `discipline tasks list`.',
  phases: [
    { title: 'Plan', detail: 'process answered assumptions; write the tasks of accepted proposals without them (or return a thin proposal), committed on their own; review and commit tasks built earlier and awaiting review; pick the tasks that can start, or close the open batch' },
    { title: 'Build', detail: 'one builder per task, inside its paths; in parallel worktrees when concurrency > 1 and no batch is open' },
    { title: 'Verify', detail: 'bring the work back, then `discipline tasks built --strict` (with `--affected` in batches): acceptance tests, tests with code, the gate, then the smoke command when the project has one; one repair attempt; when a builder or repairer can\'t finish inside the task\'s paths (`needsPaths`), one widening of them (`discipline build widen`, listed as an assumption) and one more build' },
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
// - Every agent's prompt is built by the CLI (`discipline prompt <role>`, docs/SPEC.md §6.6; decision
//   2026-12-28-the-loops-agents-get-their-prompts-from-discipline-prompt): the agent runs it first and follows
//   what it prints, so any runner gives the same text. The builder's brief in it is the one `discipline build
//   plan` gives: the task file, then the project's builder overlay (.agents/overlays/builder.md) under "## This
//   project"; the repair builder gets it too. What only this workflow has (a failed check's output) is written by
//   the bookkeeping step just before the agent (`resume:`, `confine:`) to a file under .claude/build/prompts/
//   (git-ignored) that `discipline prompt ... --input` reads, never pasted into a shell argument.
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
// - Units that always need a person (`human: true` in units.yaml, docs/proposals/gate-speed.md §3.8): a
//   task whose recorded units include one (`approval` in `tasks built --json` and in the plan) is built,
//   verified and reviewed as usual, but not committed: the loop logs that it waits for a person's approval
//   (`discipline build approve <task>`) and goes on with the other tasks, never stopping for it; the tasks
//   depending on it wait (the plan holds them back), and `build commit` sets its work aside while it commits
//   the others. Once approved, the plan lists it in `approval` with `approved`, and the loop commits it
//   (already reviewed) before building anything new, with the `Approved-by:` trailer `build commit` writes.
// - A builder that reports it didn't finish gets the repair attempt with its own problems as the brief.
// - Widening (docs/proposals/tasks-cover-their-files.md §3.6): a builder or repairer that can't finish inside the
//   task's paths names the files it must change (`needsPaths`, {path, why} each). The loop runs `discipline build
//   widen` (it checks the paths, adds them to `owns`, orders the proposal's not-started tasks owning them after
//   this one, and lists the widening as an assumption), then builds the task once more (`rebuild:<id>`, the
//   repairer's prompt with `widened` in its input), and verifies it as after a repair. Once per task: a refused
//   widening, or a second request, stops the loop with the reason, the task staying building.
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
//   the repair attempts, and the steps whose agent returned nothing (flakes); and a line per agent step before
//   it (role, label, model, prompt hash, inputs, result, start and seconds; docs/SPEC.md §6.1).

const A = args || {}
const RP = 'discipline'
const BUILDER = 'discipline:builder'
const stopAt = A.stopAt || null
const stopAt5h = A.stopAt5h || null
const quotaArgs = [stopAt ? `--stop-at ${stopAt}` : '', stopAt5h ? `--stop-at-5h ${stopAt5h}` : ''].filter(Boolean).join(' ')
const doReview = A.review !== false
// What the runs log records: every agent spawned, the steps whose agent returned nothing, and one entry per
// agent step (docs/SPEC.md §6.1): its role (`discipline prompt`'s, `command` for a bookkeeping step), label,
// the model asked for, its prompt's hash, its inputs (references, not contents), its result and its time.
// Claude Code's `agent()` resolves to the agent's result only, with no usage: tokens and cost stay null and
// billing `unknown`, never an estimate (docs/proposals/harness-independence.md §3.9).
let spawned = 0
const flakes = []
const steps = []
const HASH = /\b[0-9a-f]{64}\b/
// What a step returned, as one word: `failed` for nothing, else its own outcome where its schema has one.
const outcome = (r) => {
  if (r === null || r === undefined) return 'failed'
  if (typeof r !== 'object') return 'ok'
  if (r.blocking && typeof r.blocking === 'object' && r.blocking.question) return 'blocking'
  if (typeof r.finished === 'boolean') return !r.finished ? 'unfinished' : (r.outcome === 'tasks' || r.outcome === 'returned' ? r.outcome : 'finished')
  if (typeof r.ok === 'boolean') return r.ok ? 'ok' : 'not-ok'
  return 'ok'
}
// `started` and `seconds` are left to the CLI: the workflow runtime gives a script no clock (Date breaks
// resume), so a step takes its run's start and its seconds stay unknown (`review.step_row`).
const stepOf = (opts, step, r) => ({
  role: step.role || 'command', label: opts.label, model: opts.model || 'default',
  promptHash: r && typeof r.promptHash === 'string' && HASH.test(r.promptHash) ? r.promptHash.match(HASH)[0] : null,
  inputs: step.inputs || {}, result: outcome(r), started: null, seconds: null,
  tokens: null, cost: null, billing: 'unknown',
})
// `step`: {role, inputs} of an agent with a `discipline prompt` role; bookkeeping steps leave it out.
const spawn = (prompt, opts, step = {}) => {
  spawned += 1
  return Promise.resolve(agent(prompt, opts)).then((r) => {
    if (r === null || r === undefined) flakes.push({ step: opts.label })
    steps.push(stepOf(opts, step, r))
    return r
  }, (e) => {
    steps.push(stepOf(opts, step, null))
    throw e
  })
}

// What an agent with a `discipline prompt` role returns beside its result: its prompt's hash, for the runs log.
const PROMPT_HASH = { type: 'string', description: 'the hash of the prompt you were given (`discipline prompt ... --json`)' }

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
    needsPaths: {
      type: 'array',
      description: 'only after trying inside the task\'s paths: the files it must change and does not own, each with why (then finished=false)',
      items: { type: 'object', properties: { path: { type: 'string' }, why: { type: 'string' } }, required: ['path', 'why'] },
    },
    promptHash: PROMPT_HASH,
  },
  required: ['finished', 'assumptions', 'summary', 'problems'],
}
// The batch repair works for several tasks at once: each assumption names the task it belongs to, so it is
// listed under that task's proposal. It widens no task's paths (`needsPaths` is the builder's and repairer's).
const BATCH_PROPERTIES = Object.fromEntries(Object.entries(BUILT.properties).filter(([k]) => k !== 'needsPaths'))
const BATCH_BUILT = {
  ...BUILT,
  properties: {
    ...BATCH_PROPERTIES,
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
    promptHash: PROMPT_HASH,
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

// Every agent's prompt comes from `discipline prompt <role>` (see the design notes): the agent runs the
// command first and follows what it prints. An agent that can't get it changes nothing and says so.
const PROMPTS = '.claude/build/prompts'
const inputFile = (label) => `${PROMPTS}/${label.replace(/[^\w.-]+/g, '-')}.json`
// One shell word: as it is when it needs no quoting, else single-quoted.
const sh = (s) => (/^[\w@%+=:,./-]+$/.test(String(s)) ? String(s) : `'${String(s).replace(/'/g, `'\\''`)}'`)
const NO_BRIEF = 'change nothing and return finished=false with its error under `problems`.'
// The prompt's hash, for the runs log: `--json` prints it last, and grep keeps only it (the prompt is not read twice).
// Taken as soon as the brief is read: the brief can hold files the agent changes (a builder's task file, whose
// Built section it fills), and a hash taken after the work is of a prompt nobody was given.
const hashOf = (command) => `Right after you read the brief, before you change any file, run \`${command} --json | grep -o '"hash": "[0-9a-f]*"'\` and return as \`promptHash\` the 64 hexadecimal characters it prints ("" if it prints nothing).`
const fromCli = (command) => `From the repository root, run \`${command}\` first and follow what it prints: it is your brief for this step. If it exits non-zero, ${NO_BRIEF} Otherwise: ${hashOf(command)}`
// A bookkeeping step that first writes the input the next agent's prompt reads (`discipline prompt ... --input`).
const runWith = (label, phase, command, file, data) => spawn(
  `From the repository root: write this JSON verbatim to ${file} (create its folder first; a quoted heredoc, so nothing is interpolated), then run exactly \`${command}\` and nothing else. ${LONG_RUN}Return ok=true only if the file is written and the command exited 0, and the command's output verbatim (the last 40 lines) as \`output\`.\n${JSON.stringify(data)}`,
  { label, phase, schema: STEP, effort: 'low' },
)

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
  const input = inputFile(`batch-repair:${round}`)
  const confined = await runWith(`confine:${round}`, 'Commit', `${RP} build repair ${ids(batch)}`, input, { output: failed.output })
  if (!confined || !confined.ok) return { ok: false, output: `could not confine the repair to the batch: ${confined ? confined.output : 'the step failed'}` }
  repairs += 1
  const fix = await spawn(fromCli(`${RP} prompt batch-repairer ${ids(batch)} --input ${input}`), { label: `batch-repair:${round}`, phase: 'Commit', schema: BATCH_BUILT, agentType: BUILDER },
    { role: 'batch-repairer', inputs: { tasks: batch.map((t) => t.id), input } })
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
  const r = await spawn(fromCli(`${RP} prompt slicer ${sh(name)}`), { label: `slice:${name}`, phase: 'Plan', schema: SLICED, agentType: BUILDER },
    { role: 'slicer', inputs: { proposal: name } })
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

// ---------------------------------------------------------------- Verifying one task, its repair and widening
// What a builder or repairer said it must change outside the task's paths (`needsPaths`): the items with a path.
const needsOf = (r) => (r && Array.isArray(r.needsPaths)
  ? r.needsPaths.filter((x) => x && typeof x.path === 'string' && x.path.trim()).map((x) => ({ path: x.path.trim(), why: String(x.why || '').trim() || 'no reason given' }))
  : [])
const pathsOf = (needs) => needs.map((x) => x.path).join(', ')
// `discipline build widen` for them: one reason naming each path's own, as one `--why=` token (it starts with the
// first path, and a value starting with `-h` would be read as an option), then the paths after `--`, so a path an
// agent reported that looks like an option (`--help`) is read as a path, and refused as one, not run as a flag.
const widenCommand = (task, needs) => `${RP} build widen ${task.id} --why=${sh(needs.map((x) => `${x.path}: ${x.why}`).join('; '))} -- ${needs.map((x) => sh(x.path)).join(' ')}`
// The builds of an integrated task after its first: the repair (once), and the build after a widening of its
// paths (once), each with its own steps.
const AGAIN = {
  repair: { resume: 'resume', agent: 'repair', check: 'built-again', release: 'release' },
  rebuild: { resume: 'resume-widened', agent: 'rebuild', check: 'built-widened', release: 'release-widened' },
}
// One more build of an integrated task, in the repository, confined to it again (`build prepare --resume`
// writes its task file, with its paths as they are now): `data` is the repairer's input ({fixing}, and
// {widened} after a widening). {confined: false, output} when the confinement failed, else {confined, result}.
const buildAgain = async (task, kind, data) => {
  const s = AGAIN[kind]
  const input = inputFile(`${s.agent}:${task.id}`)
  const resumed = await runWith(`${s.resume}:${task.id}`, 'Verify', `${RP} build prepare ${task.id} --resume`, input, data)
  if (!resumed || !resumed.ok) return { confined: false, output: resumed ? resumed.output : 'the step failed' }
  repairs += 1
  const result = await spawn(fromCli(`${RP} prompt repairer ${task.id} --input ${input}`), { label: `${s.agent}:${task.id}`, phase: 'Verify', schema: BUILT, agentType: BUILDER },
    { role: 'repairer', inputs: { task: task.id, input } })
  return { confined: true, result }
}
// Clear the task file a resume wrote when no integrate follows (integrate does, for a task built in place), so a
// builder used by hand later isn't confined to this task.
const release = (task, kind) => run(`${AGAIN[kind].release}:${task.id}`, 'Verify', `${RP} build integrate ${task.id}`)
const notDone = (who, r) => {
  const p = ((r && r.problems) || []).filter(Boolean)
  return `${who} stopped before finishing. What it reported as not done:\n${p.map((x) => `- ${x}`).join('\n') || '- (nothing said; check the brief against what was built)'}`
}

// Verify an integrated task (`first`: its builder's result): `tasks built --strict`, with one repair when that
// fails or the builder didn't finish. When a builder or repairer reports files it must change outside the
// task's paths (`needsPaths`, docs/proposals/tasks-cover-their-files.md §3.6), the loop widens the task's paths
// by them (`discipline build widen`: checked, recorded as an assumption) and builds it once more, the brief
// saying what was widened and why. That happens once per task: a refused widening, or a second request, stops
// the loop with the reason, as a failed verification does. Returns {ok: true, check} or {ok: false, why, halt}.
const verifyTask = async (task, first, scope) => {
  const stays = `${task.id} failed verification and stays building`
  let cur = first
  let kind = 'build' // who gave `cur`: the builder, the repair or the build after the widening
  let repaired = false
  let widened = false
  let lastCheck = null
  for (;;) {
    const needs = needsOf(cur)
    if (needs.length) {
      if (widened) {
        await release(task, kind)
        const why = `asked to widen its paths a second time (${pathsOf(needs)}): one widening per task`
        return { ok: false, why, halt: `${task.id} ${why}; a person decides (a task of its own, or its paths by hand), and it stays building` }
      }
      const w = await run(`widen:${task.id}`, 'Verify', widenCommand(task, needs))
      if (!w || !w.ok) {
        if (kind !== 'build') await release(task, kind)
        const out = w ? String(w.output || '').slice(-600) : 'the step failed'
        return { ok: false, why: `its paths could not be widened by ${pathsOf(needs)}: ${out}`, halt: `${task.id} could not widen its paths (${out.slice(-300)}) and stays building` }
      }
      widened = true
      results.widened = (results.widened || []).concat({ id: task.id, paths: needs.map((x) => x.path) })
      log(`${task.id} could not be finished inside its paths: widened by ${pathsOf(needs)} (listed as an assumption for a person to confirm); building it once more`)
      const said = ((cur && cur.problems) || []).filter(Boolean)
      const again = await buildAgain(task, 'rebuild', { fixing: said.length ? said.map((x) => `- ${x}`).join('\n') : '- (nothing else reported)', widened: needs })
      if (!again.confined) return { ok: false, why: `verification failed: could not confine the build after widening to the task: ${again.output}`, halt: stays }
      if (!again.result) {
        await release(task, 'rebuild')
        return { ok: false, why: 'verification failed: the build after widening its paths failed', halt: stays }
      }
      cur = again.result
      kind = 'rebuild'
      continue
    }
    let check
    if (cur.finished === false) {
      check = { ok: false, output: kind === 'build' ? notDone('The builder', cur) : kind === 'repair'
        ? `the repair did not finish either: ${(cur.problems || []).join('; ')}` : notDone('The build after widening its paths', cur) }
    } else {
      check = kind === 'build'
        ? await run(`built:${task.id}`, 'Verify', `${RP} tasks built ${task.id} --strict${scope} --json`)
        : await run(`${AGAIN[kind].check}:${task.id}`, 'Verify', `${RP} build integrate ${task.id} && ${RP} tasks built ${task.id} --strict${scope} --json`)
    }
    if (check && check.ok) return { ok: true, check }
    const integrated = cur.finished !== false // a build after the first was integrated (its task file cleared) by its check
    if (!check || repaired) {
      if (kind !== 'build' && !integrated) await release(task, kind)
      return { ok: false, why: `verification failed: ${check ? String(check.output || '').slice(-600) : 'the step failed'}`, halt: stays }
    }
    repaired = true
    lastCheck = check
    const again = await buildAgain(task, 'repair', { fixing: check.output })
    if (!again.confined) return { ok: false, why: `verification failed: could not confine the repair to the task: ${again.output}`, halt: stays }
    if (!again.result) {
      await release(task, 'repair')
      return { ok: false, why: `verification failed: ${String(lastCheck.output || '').slice(-600)}`, halt: stays }
    }
    cur = again.result
    kind = 'repair'
  }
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
      return spawn(fromCli(`${RP} prompt builder ${task.id}${parallel ? ` --where ${sh(prep.path)}` : ''}`),
        { label: `build:${task.id}`, phase: 'Build', schema: BUILT, agentType: BUILDER }, { role: 'builder', inputs: { task: task.id } })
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
    // Verified, with one repair (in the repository itself: the work is integrated by now, confined to the task
    // again) and, when the task can't be finished inside its paths, one widening of them (`verifyTask`).
    const v = await verifyTask(task, r.b, scope)
    if (!v.ok) {
      results.failures.push({ id: task.id, why: v.why })
      halt = halt || v.halt
      unverified.push(task.id)
      continue
    }
    const check = v.check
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
// The run for the runs log; `agents` counts this record step too. Its steps are every agent step before this
// one (the record step writes them, so it is not among them), each a line of its own in the log.
phase('Record')
const runInfo = { started: runStarted, agents: spawned + 1, tasks: tasksStarted, repairs, flakes: flakes.slice() }
const stepsLogged = steps.slice()
const logged = await spawn(
  `From the repository root: write this JSON verbatim to .claude/build/run.json (a quoted heredoc, so nothing is interpolated), run \`${RP} build record .claude/build/run.json && rm .claude/build/run.json\`, and return ok=true if it exited 0 with its output.\n${JSON.stringify({ ...runInfo, steps: stepsLogged })}`,
  { label: 'record', phase: 'Record', schema: STEP, effort: 'low' },
)
if (!logged || !logged.ok) log('could not log this run in .claude/review/runs.jsonl')

return { stopped, ...results, run: runInfo, steps: stepsLogged }
