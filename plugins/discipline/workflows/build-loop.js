export const meta = {
  name: 'build-loop',
  description: 'Build accepted proposals: plan ready tasks → builder per task → verify (tests, gate) → list assumptions → review loop → commit, until nothing is ready',
  whenToUse: 'To build the tasks of accepted proposals unattended. Each round plans what can start (`discipline build plan`), builds it, verifies it with `discipline tasks built`, lists the builders’ assumptions, runs the review loop over what was built, and commits when the commit policy lets agents commit. Args: { maxTasks?: number (default build.maxTasks, 8), concurrency?: number (default build.concurrency, 1; more builds tasks whose paths don’t overlap in parallel worktrees), review?: boolean (default true), stopAt?: number, stopAt5h?: number (usage limits, as in the review loop) }. Progress: `discipline tasks list`.',
  phases: [
    { title: 'Plan', detail: 'process answered assumptions; pick the tasks that can start' },
    { title: 'Build', detail: 'one builder per task, inside its paths; in parallel worktrees when concurrency > 1' },
    { title: 'Verify', detail: 'bring the work back, then `discipline tasks built --strict`: acceptance tests, tests with code, the gate; one repair attempt' },
    { title: 'Review', detail: 'the review loop over the units the round built' },
    { title: 'Commit', detail: 'when agents commit: the gate, then one commit with Task and Proposal trailers' },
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
// - A builder that reports it didn't finish gets the repair attempt with its own problems as the brief.
// - A failure stops the loop rather than being worked around: a task that can't be verified after one
//   repair stays `building`, for a person or the next session, and the result says why.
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
    brief: { type: 'string' },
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
    done: { type: 'number' },
    assumptions: { type: 'object', description: 'counts: open, blocking, answered, discuss, unclear' },
    settings: { type: 'object', description: 'build {concurrency, maxTasks}, commits {by, granularity}, gate, affectedGate, fixGate, targetedChecks' },
    quota: { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] },
    now: { type: 'number', description: 'the time of the plan (ms); the first round\'s is when the run started' },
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
Follow the builder's rules (CLAUDE.md and /discipline:working: spec first, tests in the same change, assumptions built on and reported, never commit). While iterating run targeted checks (${settings.targetedChecks || 'the tests of what you touched'}); before you finish, run the fast gate: ${fastGate(settings)}. The loop runs the full gate (${settings.gate || 'the project gate'}) itself.
Return finished=true only when the task is built and your fast gate passes. Report every assumption (question, options with the built one first, where it shows, a line of context). If the brief leaves a blocking question (a very high bar: its wrong answer would take the product or a large piece of work in a different direction, or destroy what can't be recovered), change nothing and return it under \`blocking\`.`

// The JSON line `tasks built --json` printed, from a step's verbatim output (null when there is none).
const builtJson = (output) => {
  const line = String(output || '').split('\n').reverse().find((l) => l.trim().startsWith('{'))
  try { return line ? JSON.parse(line) : null } catch (e) { return null }
}

const results = { built: [], committed: [], assumptions: 0, failures: [], problems: [], rounds: 0 }
let stopped = null
const maxTasks = A.maxTasks || null
let started = 0
let answersTried = -1 // the answered count last processed: never retried while it stays the same
let runStarted = null // the first plan's `now`: when this run started
const tasksStarted = []
let repairs = 0

for (let round = 1; ; round++) {
  // ---------------------------------------------------------------- Plan
  phase('Plan')
  const want = A.concurrency ? `--max ${A.concurrency}` : ''
  const plan = await spawn(
    `Run exactly \`${RP} build plan ${want} ${quotaArgs}\` from the repository root and return its JSON output as the structured result, unchanged. Do nothing else.`,
    { label: `plan:${round}`, phase: 'Plan', schema: PLAN, effort: 'low' },
  )
  if (!plan) { stopped = 'the plan step failed'; break }
  if (runStarted === null && typeof plan.now === 'number') runStarted = plan.now
  results.rounds = round
  const settings = plan.settings || {}
  const limit = maxTasks || (settings.build && settings.build.maxTasks) || 8
  if (!plan.quota.ok) { stopped = 'usage limit reached'; break }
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
  let batch = plan.selected.slice(0, Math.max(0, limit - started))
  if (!batch.length) {
    stopped = started >= limit ? `task limit reached (${limit})` : (plan.waiting.length ? 'nothing ready: every remaining task waits (see waiting)' : 'nothing left to build')
    results.waiting = plan.waiting
    results.blocked = plan.blocked || []
    break
  }
  started += batch.length
  tasksStarted.push(...batch.map((t) => t.id))
  const parallel = batch.length > 1
  log(`round ${round}: building ${batch.map((t) => t.id).join(', ')}${parallel ? ' in parallel worktrees' : ''}`)

  // ---------------------------------------------------------------- Build
  phase('Build')
  const built = await pipeline(
    batch,
    (task) => spawn(
      `From the repository root run exactly \`${RP} build prepare ${task.id}${parallel ? ' --worktree' : ''}\`. Return ok=true if it exited 0, its JSON's \`path\` as \`path\`, and otherwise its error as \`error\`. Do nothing else.`,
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
    if (items.length) {
      const listed = await spawn(
        `From the repository root: write this JSON verbatim to .claude/build/assumptions.json (a quoted heredoc, so nothing is interpolated), run \`${RP} assumptions add --json .claude/build/assumptions.json && rm .claude/build/assumptions.json\`, and return ok=true if it exited 0 with its output.\n${JSON.stringify(items)}`,
        { label: `assumptions:${task.id}`, phase: 'Verify', schema: STEP, effort: 'low' },
      )
      if (listed && listed.ok) results.assumptions += items.length
      else results.failures.push({ id: task.id, why: 'could not list its assumptions: ' + JSON.stringify(items).slice(0, 300) })
    }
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
      : await run(`built:${task.id}`, 'Verify', `${RP} tasks built ${task.id} --strict --json`)
    if (check && !check.ok) {
      // One repair, in the repository itself (the work is integrated by now), confined to the task again.
      const resumed = await run(`resume:${task.id}`, 'Verify', `${RP} build prepare ${task.id} --resume`)
      if (resumed && resumed.ok) repairs += 1
      const repair = resumed && resumed.ok
        ? await spawn(builderPrompt(task, settings, null, check.output), { label: `repair:${task.id}`, phase: 'Verify', schema: BUILT, agentType: BUILDER })
        : null
      if (repair && repair.finished !== false) check = await run(`built-again:${task.id}`, 'Verify', `${RP} build integrate ${task.id} && ${RP} tasks built ${task.id} --strict --json`)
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
    verified.push(rec && Array.isArray(rec.units) ? { ...task, units: rec.units } : task)
    results.built.push(task.id)
  }

  // ---------------------------------------------------------------- Review
  let reviewed = false
  if (doReview && verified.length) {
    phase('Review')
    const units = [...new Set(verified.flatMap((t) => t.units || []))]
    try {
      const rev = await workflow('discipline:review-loop', { ...(units.length ? { units } : {}), ...(stopAt ? { stopAt } : {}), ...(stopAt5h ? { stopAt5h } : {}) })
      reviewed = !!rev && !rev.aborted && !rev.stoppedForQuota && !(rev.failedUnits && rev.failedUnits.length)
      if (rev && rev.stoppedForQuota) stopped = 'usage limit reached during the review'
      if (!reviewed) log('the review did not complete; the built tasks stay review-pending and are not committed')
    } catch (e) {
      log(`the review loop could not run here (${String(e).slice(0, 200)}); run /discipline:review-loop, then commit`)
    }
  }

  // ---------------------------------------------------------------- Commit
  const agentsCommit = settings.commits && settings.commits.by === 'agent'
  if (agentsCommit && verified.length && unverified.length) {
    log(`not committed: ${unverified.join(', ')} failed verification with its changes in the tree, and a commit would take them in too`)
    results.uncommitted = verified.map((t) => t.id)
  } else if (agentsCommit && verified.length && (reviewed || !doReview)) {
    phase('Commit')
    const c = await run('commit:' + round, 'Commit', `${RP} build commit ${verified.map((t) => t.id).join(' ')}${doReview ? ' --reviewed' : ''}`)
    if (c && c.ok) {
      results.committed.push(...verified.map((t) => t.id))
      // New files the commit left out (someone else's) are named on this line: keep it in the run's log.
      const left = (c.output || '').split('\n').find((l) => l.startsWith('left out, '))
      if (left) { log(left.trim()); results.leftOut = (results.leftOut || []).concat(left.trim()) }
    }
    else { results.failures.push({ id: verified.map((t) => t.id).join(','), why: `not committed: ${c ? c.output.slice(-400) : 'the step failed'}` }); stopped = 'commit failed' }
  }
  if (halt && !stopped) stopped = halt
  if (stopped) break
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
