export const meta = {
  name: 'review-loop',
  description: 'Incremental review: stale units → multi-lens review → batched verify → fix → diff-only re-review → ledger',
  whenToUse: 'After a phase or sizeable feature, or as a periodic sweep. Each run reviews up to maxUnits stale units (never-reviewed first). Args: { maxUnits?: number (default 8), stopAt?: number (opt-in: weekly usage % at which to stop gracefully; no guard when omitted), stopAt5h?: number (opt-in: the same for the 5-hour limit), units?: string[], lenses?: string[], maxDelta?: number (default 2), reviewModel?: string }. The lenses and their checklists come from .claude/review/units.yaml (chosen by discipline lenses from .agents/profile.yaml). Progress: `discipline review status`.',
  phases: [
    { title: 'Plan', detail: 'pick stale (unit, lens) pairs from the ledger; snapshot the tree' },
    { title: 'Review', detail: 'one read-only agent per unit, applying every pending lens checklist' },
    { title: 'Verify', detail: 'one skeptic per unit refutes that unit’s findings in a batch; refuted critical/high security and supply-chain findings get a second, independent verifier; then a check that nothing was written' },
    { title: 'Fix', detail: 'one fixer for all confirmed findings, and the recommended option of each question that is not blocking; lint + the affected tests at the end (the full gate runs after the loop)' },
    { title: 'Delta', detail: 'review only the fixer’s diff; fix again if needed' },
    { title: 'Record', detail: 'append outcomes to history and the run to the runs log, list assumptions and questions in docs/assumptions/ for people, mark reviewed pairs in the ledger' },
  ],
}

// Design notes (token economy):
// - The ledger (.claude/review/ledger.jsonl) records, per unit and lens, the content hashes it was
//   last reviewed at. Unchanged code is never re-reviewed; the whole repo is covered over runs.
// - One reviewer per unit applies several lenses, so the unit's files are read once, not 5×.
// - Every previously reported finding in a unit (fixed or rejected) is shown to its reviewer via
//   `discipline review show`, so nothing is re-reported and rejections stay rejected.
// - Verification is batched per unit; after fixing, only the diff is re-reviewed.
// Safety notes:
// - Reviewers and verifiers run as the `review-reader` agent type, which has no file-editing tools;
//   `discipline review touched` then proves that the read-only phases changed nothing in the reviewed units.
// - A refuted critical/high finding in a SECOND_OPINION lens is rejected only if a second,
//   independent verifier also refutes it; if the two disagree, the fixer gets it.
// - Every finding has a `kind`, a short kebab-case slug the reviewer chooses (missing-test,
//   unvalidated-input), so `discipline retro` can count repeats; whether it is a defect or a question
//   is its `type` (docs/decisions/2026-12-08-a-finding-s-kind-is-a-slug-defect-or-question-moves-to-type.md).
// - Each run that reaches Record is logged in .claude/review/runs.jsonl (`review record`): the agents it
//   spawned, the units, the extra fix passes (repairs) and the verifier flakes; and a line per agent step
//   before the record step (role, label, model, prompt hash, inputs, result, start and seconds; docs/SPEC.md §6.1).
// - Reviewers always know why the code changed (docs/decisions/2026-12-14-gate-speed-answers-reviewers-always-know-why-code-changed.md):
//   the plan carries, per unit, `discipline review context` (the tasks built into it since its last
//   review with their brief, acceptance and assumptions; the commits no task covers; uncommitted changes),
//   and the reviewer, the skeptics and the delta reviewer get it under "Why this changed".
// - Every agent's prompt is built by the CLI (`discipline prompt <role>`, docs/SPEC.md §6.6; decision
//   2026-12-28-the-loops-agents-get-their-prompts-from-discipline-prompt), from the plan `review plan` saved
//   in run.json (the units, their review context, the project's settings) and the inputs this workflow
//   writes for it: one prompt per role, whatever runs the agent.
// - The checks come from before the change (docs/proposals/gate-speed.md §3.8, docs/SPEC.md §6.3): a
//   unit's lenses and lens context are those of its base (the plan picks them), and reviewers read the
//   checklists, overlays and review context through `discipline review checklist <lens> --unit <unit>` and
//   `discipline review specifics --unit <unit>`, which read them from there. A unit whose change edits
//   them (`checksEdited`) is told so: "This change edits the checks themselves".
// - A finding of type `question` (the spec, decisions and proposals don't settle the behaviour) is
//   verified like any other. Unless it is blocking, the fixer builds the recommended option and it is
//   recorded as `assumed`; either way it is listed in docs/assumptions/<proposal>.md, a checklist people
//   answer by ticking (`discipline assumptions`). A blocking question (a very high bar) gets nothing built and holds
//   back the tasks in its unit until it is answered.

const A = args || {}
const maxUnits = A.maxUnits || 8
const maxDelta = A.maxDelta === undefined ? 2 : A.maxDelta
const stopAt = A.stopAt || null // opt-in per run; unset = no usage guard
const stopAt5h = A.stopAt5h || null // opt-in per run: the same for the 5-hour limit
const guarded = !!(stopAt || stopAt5h)
const quotaArgs = [stopAt ? `--stop-at ${stopAt}` : '', stopAt5h ? `--stop-at-5h ${stopAt5h}` : ''].filter(Boolean).join(' ')
const reviewOpts = A.reviewModel ? { model: A.reviewModel } : {}
// Every agent this run spawns, for the runs log (.claude/review/runs.jsonl), and one entry per agent step
// (docs/SPEC.md §6.1): its role (`discipline prompt`'s, `command` for a bookkeeping step), label, the model
// asked for, its prompt's hash, its inputs (references, not contents), its result and its time. Claude Code's
// `agent()` resolves to the agent's result only, with no usage: tokens and cost stay null and billing
// `unknown`, never an estimate (docs/proposals/harness-independence.md §3.9).
let spawned = 0
const steps = []
const HASH = /\b[0-9a-f]{64}\b/
// A reviewer that got no prompt reviewed nothing: its unit counts as failed, never as reviewed.
const NO_PROMPT = 'no prompt:'
const noPrompt = (r) => !!r && Array.isArray(r.skipped) && r.skipped.some((s) => String(s).startsWith(NO_PROMPT))
// What a step returned, as one word: `failed` for nothing, else its own outcome where its schema has one.
const outcome = (r) => {
  if (r === null || r === undefined) return 'failed'
  if (typeof r !== 'object') return 'ok'
  if (noPrompt(r)) return 'no-prompt'
  if (Array.isArray(r.verdicts) && !r.verdicts.length) return 'no-verdicts'
  if (typeof r.gatePassing === 'boolean') return r.gatePassing ? 'ok' : 'gate-failing'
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
  return Promise.resolve(agent(prompt, opts)).then((r) => { steps.push(stepOf(opts, step, r)); return r },
    (e) => { steps.push(stepOf(opts, step, null)); throw e })
}
// What an agent with a `discipline prompt` role returns beside its result: its prompt's hash, for the runs log.
const PROMPT_HASH = { type: 'string', description: 'the hash of the prompt you were given (`discipline prompt ... --json`)' }
const RP = 'discipline review'
// The read-only agent type for reviewers and verifiers: the plugin's agents/review-reader.md, whose
// writes the plugin's PreToolUse hook (hooks/readonly_guard.py) blocks.
const READER = 'discipline:review-reader'
// Lenses whose refuted critical/high findings get a second, independent verifier: the plan's
// `secondOpinion` (the built-in ones plus custom lenses that ask for it), or these.
let SECOND_OPINION = ['security', 'supply-chain']

// The full gate, for the result: whoever started the loop runs it once afterwards. The project's settings
// (.claude/review/project.yaml, `plan.project`) shape the agents' prompts, which `discipline prompt` builds.
let GATE = 'make check'

const QUOTA = {
  type: 'object',
  properties: {
    ok: { type: 'boolean' },
    known: { type: 'boolean' },
    week: { type: ['number', 'null'] },
    five_hour: { type: ['number', 'null'] },
    ageSeconds: { type: 'number' },
  },
  required: ['ok', 'known'],
}

const PLAN = {
  type: 'object',
  properties: {
    run: { type: 'number', description: 'when the run was planned (ms): it names the run in the agents\' input files' },
    lenses: { type: 'array', items: { type: 'string' }, description: 'the lenses configured in units.yaml' },
    secondOpinion: { type: 'array', items: { type: 'string' }, description: 'lenses whose refuted critical/high findings get a second verifier' },
    project: { type: 'object', description: 'this project\'s settings from .claude/review/project.yaml' },
    quota: QUOTA,
    open: { type: 'array', items: { type: 'object' } },
    selected: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          unit: { type: 'string' },
          lenses: { type: 'array', items: { type: 'string' } },
          reason: { type: 'string' },
          files: { type: 'number' },
          since: { type: 'string', description: 'git tree the unit was last fully reviewed at; present => diff-only review' },
          changed: { type: 'array', items: { type: 'string' }, description: 'with since: the unit files changed since then (copy verbatim)' },
          ownChanged: { type: 'array', items: { type: 'string' }, description: 'with since: the same without context files (copy verbatim)' },
          newlyCovered: { type: 'array', items: { type: 'string' }, description: 'with since: files the unit took in since its last review, existing code read in full (copy verbatim)' },
          newlyCoveredChanged: { type: 'array', items: { type: 'string' }, description: 'with since: those of newlyCovered also edited since the last review, a change to explain (copy verbatim)' },
          why: { type: 'string', description: 'why the unit changed since its last review: the tasks, commits and proposals behind it (copy verbatim; empty when nothing is known)' },
          checksBase: { type: 'string', description: 'the git tree the checks that judge this unit come from (copy verbatim; empty for the working tree)' },
          checksEdited: { type: 'array', items: { type: 'string' }, description: 'the checks this unit\'s change edits (copy verbatim)' },
        },
        required: ['unit', 'lenses', 'reason'],
      },
    },
    remainingUnits: { type: 'number' },
    uncovered: { type: 'array', items: { type: 'string' } },
  },
  required: ['lenses', 'quota', 'open', 'selected', 'remainingUnits', 'uncovered'],
}

// FINDING and REVIEW depend on the lenses, which the plan reads from units.yaml.
const findingSchema = (lenses) => ({
  type: 'object',
  properties: {
    lens: { type: 'string', enum: lenses },
    severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] },
    file: { type: 'string' },
    line: { type: 'number' },
    title: { type: 'string' },
    type: { type: 'string', enum: ['defect', 'question'], description: 'question: the written intent does not settle the behaviour; the user decides' },
    kind: { type: 'string', pattern: '^[a-z0-9]+(-[a-z0-9]+)*$', description: 'what sort of problem it is, as a short kebab-case slug (e.g. missing-test, unvalidated-input): one the checklist suggests or an earlier finding used where one fits, so repeats can be counted' },
    scenario: { type: 'string', description: 'defect: the failure scenario; question: what is unclear and why it matters' },
    fix: { type: 'string', description: 'defect: the fix; question: the recommended option' },
    options: { type: 'array', items: { type: 'string' }, description: 'question only: the options, the current behaviour among them' },
    blocking: { type: 'boolean', description: 'question only: true only when it meets the blocking bar in the prompt; almost always false' },
  },
  required: ['lens', 'severity', 'file', 'title', 'kind', 'scenario', 'fix'],
})

const reviewSchema = (lenses) => ({
  type: 'object',
  properties: {
    findings: { type: 'array', items: findingSchema(lenses) },
    coverage: {
      type: 'array',
      items: {
        type: 'object',
        properties: { lens: { type: 'string', enum: lenses }, summary: { type: 'string' } },
        required: ['lens', 'summary'],
      },
    },
    skipped: { type: 'array', items: { type: 'string' }, description: 'files you were to read and did not read in full: in a diff review, changed files whose changes you did not all read' },
    promptHash: PROMPT_HASH,
  },
  required: ['findings', 'coverage', 'skipped'],
})

const TOUCHED = {
  type: 'object',
  properties: { files: { type: 'array', items: { type: 'string' } } },
  required: ['files'],
}

const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: { index: { type: 'number' }, real: { type: 'boolean' }, reason: { type: 'string' } },
        required: ['index', 'real', 'reason'],
      },
    },
    promptHash: PROMPT_HASH,
  },
  required: ['verdicts'],
}

const FIXED = {
  type: 'object',
  properties: {
    fixed: { type: 'array', items: { type: 'string' } },
    rejected: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          justification: { type: 'string' },
          question: {
            type: 'object',
            description: 'only when the fix needs a blocking product decision (see the prompt): the question for people',
            properties: {
              unclear: { type: 'string', description: 'what is not settled and why it matters' },
              options: { type: 'array', items: { type: 'string' }, description: 'at least two, the current behaviour among them' },
              recommended: { type: 'string' },
            },
            required: ['unclear', 'options', 'recommended'],
          },
        },
        required: ['id', 'justification'],
      },
    },
    assumed: {
      type: 'array',
      description: 'ids built on an assumption: every question you were asked to build, and every finding whose fix needed a product decision you made on the recommended option',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          question: {
            type: 'object',
            description: 'for a finding (not one of the questions you were given): the question you settled',
            properties: {
              unclear: { type: 'string' },
              options: { type: 'array', items: { type: 'string' }, description: 'at least two, the one you built first' },
              recommended: { type: 'string', description: 'the option you built' },
            },
            required: ['unclear', 'options', 'recommended'],
          },
        },
        required: ['id'],
      },
    },
    gatePassing: { type: 'boolean' },
    gateFailures: { type: 'array', items: { type: 'string' } },
    promptHash: PROMPT_HASH,
  },
  required: ['fixed', 'rejected', 'gatePassing', 'gateFailures'],
}

const RECORDED = {
  type: 'object',
  properties: {
    ok: { type: 'boolean' },
    recorded: { type: 'number', description: 'N from the "recorded N" line of discipline review record' },
    status: { type: 'string', description: 'verbatim output of discipline review status' },
  },
  required: ['ok', 'recorded', 'status'],
}

const isQuestion = (f) => f.type === 'question'
// Every agent's prompt comes from `discipline prompt <role>` (docs/SPEC.md §6.6): the agent runs the command
// first and follows what it prints. The reviewer's is built from the plan (run.json); the inputs only this
// workflow has (the findings to verify or fix, the delta reviewer's lists) go in a file under
// .claude/build/prompts/ (git-ignored) that the command reads (`--input`), never into a shell argument. Readers
// can't write, so a bookkeeping step (`input:<label>`) writes theirs first; the fixer writes its own. The file
// names the run (`plan.run`): one left from another run is refused, and the agent says it got no prompt.
// No two steps of a run share a file, even where their labels do or differ only in characters a file name
// can't hold (a unit with the id `carried` and the carried findings' verification run at the same time):
// a name already handed out this run gets a counter.
const PROMPTS = '.claude/build/prompts'
const INPUTS = new Set()
const inputFile = (label) => {
  const base = `${PROMPTS}/${label.replace(/[^\w.-]+/g, '-')}`
  let file = `${base}.json`
  for (let n = 2; INPUTS.has(file); n++) file = `${base}-${n}.json`
  INPUTS.add(file)
  return file
}
const sh = (s) => (/^[\w@%+=:,./-]+$/.test(String(s)) ? String(s) : `'${String(s).replace(/'/g, `'\\''`)}'`)
let RUN = null
// The prompt's hash, for the runs log: `--json` prints it last, and grep keeps only it (the prompt is not read twice).
// Taken as soon as the brief is read: the brief can hold files the agent changes (a builder's task file, whose
// Built section it fills), and a hash taken after the work is of a prompt nobody was given.
const hashOf = (command) => `Right after you read the brief, before you change any file, run \`${command} --json | grep -o '"hash": "[0-9a-f]*"'\` and return as \`promptHash\` the 64 hexadecimal characters it prints ("" if it prints nothing).`
const fromCli = (command, failed) => `From the repository root, run \`${command}\` first and follow what it prints: it is your brief for this step. If it exits non-zero, ${failed} Otherwise: ${hashOf(command)}`
const REVIEW_NOTHING = `review nothing: return no findings and no coverage, and in \`skipped\` one entry, "${NO_PROMPT} " followed by its error.`
const WRITTEN = { type: 'object', properties: { ok: { type: 'boolean' } }, required: ['ok'] }
const withRun = (data) => JSON.stringify({ run: RUN, ...data })
const writeJson = (file, data) => `write this JSON verbatim to ${file} (create its folder first; a quoted heredoc, so nothing is interpolated)`
// The input of a read-only agent, written before it starts; the file it is in.
const stage = (label, phase, data) => {
  const file = inputFile(label)
  return spawn(`From the repository root: ${writeJson(file)}, and return ok=true once it is written. Do nothing else.\n${withRun(data)}`,
    { label: `input:${label}`, phase, schema: WRITTEN, effort: 'low' })
    .then((r) => { if (!r || !r.ok) log(`could not write the input of ${label}: its agent gets no prompt`); return file })
}
// What a finding's description needs (the prompt's `describe`), so the input stays small.
const FINDING_KEYS = ['id', 'unit', 'type', 'lens', 'severity', 'title', 'file', 'line', 'scenario', 'fix', 'options', 'verdict']
const forPrompt = (f) => Object.fromEntries(FINDING_KEYS.filter((k) => f[k] !== undefined).map((k) => [k, f[k]]))

// Skeptical batch verification. Confirmed findings are flagged `confirmed` so that, if their fix is
// deferred, a later run can fix them without verifying them again.
const verdictsByIndex = (v) => new Map(((v && v.verdicts) || []).map((x) => [x.index, x]))
const askVerifier = (findings, scope, label) =>
  stage(label, 'Verify', { scope, findings: findings.map(forPrompt) }).then((file) => spawn(
    fromCli(`discipline prompt skeptic --input ${file}`, 'return no verdicts (an empty list): the loop asks again.'),
    { label, phase: 'Verify', schema: VERDICTS, agentType: READER },
    { role: 'skeptic', inputs: { scope, findings: findings.map((f) => f.id), input: file } },
  )).then((v) => {
    const byIdx = verdictsByIndex(v)
    return findings.map((f, i) => {
      const x = byIdx.get(i)
      const real = x ? x.real : null
      return { ...f, real, confirmed: real === true, verdict: x ? x.reason : 'not verified' }
    })
  })
// A verifier that gives no verdict is a flake to investigate, not a reason to defer: the findings it
// left are verified once more, and any still without a verdict are marked `flaky` and reported in the
// run's result (docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md).
const verifyOnce = (findings, scope) =>
  askVerifier(findings, scope, `verify:${scope}`).then((first) => {
    const missing = first.filter((f) => f.real === null)
    if (!missing.length) return first
    return askVerifier(missing, scope, `verify-again:${scope}`).then((second) => {
      const again = new Map(second.map((f) => [f.id, f]))
      return first.map((f) => {
        if (f.real !== null) return f
        const g = again.get(f.id) || f
        return g.real === null ? { ...g, flaky: true, verdict: 'no verdict from two verifiers: investigate the verifier' } : g
      })
    })
  })

// A single skeptic's rejection is final, so the costliest misses get a second look: a refuted
// critical/high finding in a SECOND_OPINION lens goes to an independent verifier, who does not see
// the first verdict. Rejected only if both refute; if they disagree, the fixer gets it (and may still
// reject it with a written justification). A second verifier that gives no verdict (no input, no
// prompt, no result) is asked once more, like the first; a finding still without its second verdict is
// marked `flaky` and goes to the fixer: nobody finally refuted it
// (docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md).
const needsSecondOpinion = (f) =>
  !isQuestion(f) && f.real === false && SECOND_OPINION.includes(f.lens) && (f.severity === 'critical' || f.severity === 'high')
// The second verifier's verdict on each finding by id: true, false, or absent when it gave none.
const askSecond = (doubtful, scope, label) =>
  stage(label, 'Verify', { scope, findings: doubtful.map(forPrompt) }).then((file) => spawn(
    fromCli(`discipline prompt second-verifier --input ${file}`, 'return no verdicts (an empty list): the loop asks again.'),
    { label, phase: 'Verify', schema: VERDICTS, agentType: READER },
    { role: 'second-verifier', inputs: { scope, findings: doubtful.map((f) => f.id), input: file } },
  )).then((v) => {
    const byIdx = verdictsByIndex(v)
    const got = new Map()
    doubtful.forEach((f, i) => {
      const x = byIdx.get(i)
      if (x && typeof x.real === 'boolean') got.set(f.id, x)
    })
    return got
  })
const secondOpinion = (findings, scope) => {
  const doubtful = findings.filter(needsSecondOpinion)
  if (!doubtful.length) return Promise.resolve(findings)
  return askSecond(doubtful, scope, `verify2:${scope}`).then((first) => {
    const missing = doubtful.filter((f) => !first.has(f.id))
    if (!missing.length) return first
    return askSecond(missing, scope, `verify2-again:${scope}`).then((again) => new Map([...first, ...again]))
  }).then((got) => findings.map((f) => {
    if (!needsSecondOpinion(f)) return f
    const x = got.get(f.id)
    if (!x) {
      return { ...f, real: null, confirmed: false, flaky: true,
        verdict: `first: ${f.verdict}; no verdict from two second verifiers: investigate the verifier (sent to the fixer)` }
    }
    return x.real
      ? { ...f, real: true, confirmed: true, disputed: true, verdict: `verifiers disagree; first: ${f.verdict}; second (upheld): ${x.reason}` }
      : f
  }))
}
const verify = (findings, scope) => verifyOnce(findings, scope).then((v) => secondOpinion(v, scope))

// Weekly usage guard (opt-in via args.stopAt): reads the status-line snapshot (discipline review quota).
// Unknown usage never blocks.
const usage = (q) => `week ${q.week === null || q.week === undefined ? '?' : q.week + '%'}${stopAt5h ? `, 5h ${q.five_hour === null || q.five_hour === undefined ? '?' : q.five_hour + '%'}` : ''}`
const limits = `${stopAt ? `week ${stopAt}%` : ''}${stopAt && stopAt5h ? ', ' : ''}${stopAt5h ? `5h ${stopAt5h}%` : ''}`
const quotaOk = async (where) => {
  if (!guarded) return true
  const q = await spawn(
    `Run exactly \`${RP} quota ${quotaArgs}\` from the repository root and return its JSON output unchanged. Do nothing else.`,
    { label: `quota:${where}`, phase: 'Fix', schema: QUOTA, effort: 'low' },
  )
  if (!q) return true
  if (q.known && q.ageSeconds > 1800) log(`usage snapshot is ${Math.round(q.ageSeconds / 60)} min old (${usage(q)}) — proceeding`)
  if (!q.ok) log(`usage ${usage(q)} reached the limit (${limits}) — stopping gracefully before ${where}`)
  return q.ok
}
let stoppedForQuota = false

// ---------------------------------------------------------------- Plan
phase('Plan')
const planArgs = [`--max-units ${maxUnits}`]
  .concat((A.units || []).map((u) => `--unit ${u}`))
  .concat((A.lenses || []).map((l) => `--lens ${l}`))
  .join(' ')
const plan = await spawn(
  `Run exactly this command from the repository root and return its JSON output as the structured result, unchanged: \`${RP} plan ${planArgs} ${quotaArgs}\`. Do not run anything else and do not modify files.`,
  { label: 'plan', phase: 'Plan', schema: PLAN, effort: 'low' },
)
if (!plan) return { aborted: true, reason: 'plan agent failed' }
if (plan.project && typeof plan.project.gate === 'string' && plan.project.gate.trim()) GATE = plan.project.gate
RUN = typeof plan.run === 'number' ? plan.run : null
if (Array.isArray(plan.secondOpinion) && plan.secondOpinion.length) SECOND_OPINION = plan.secondOpinion
// units.yaml lists lens names (older files mapped them to paths; only the names matter now).
const LENSES = Array.isArray(plan.lenses) ? plan.lenses : Object.keys(plan.lenses || {})
if (!LENSES.length) return { aborted: true, reason: 'no lenses in .claude/review/units.yaml (run discipline lenses apply)' }
const REVIEW = reviewSchema(LENSES)
if (guarded) log(`usage: ${plan.quota.known ? usage(plan.quota) : 'unknown'} (stop at ${limits})`)
if (guarded && !plan.quota.ok) return { stoppedForQuota: true, week: plan.quota.week, fiveHour: plan.quota.five_hour, stopAt, stopAt5h, remainingUnits: plan.remainingUnits + plan.selected.length }
// Open findings from earlier runs: only those a verifier confirmed (fix deferred) go straight to
// the fixer; the rest (unverified, or found by a delta review) are verified again below. Open rows of
// type `question` are questions whose build was put off for a passing reason (usage guard, a failed
// fixer, a read-only breach, the delta limit, no verdict): confirmed ones are built this run.
const openRows = plan.open.map((f, i) => ({ ...f, id: `open#${i + 1}` }))
const carriedAll = openRows.filter((f) => f.confirmed === true).map((f) => ({ ...f, verdict: 'confirmed in an earlier run; fix was deferred' }))
const carried = carriedAll.filter((f) => !isQuestion(f))
const carriedQuestions = carriedAll.filter(isQuestion)
const reverify = openRows.filter((f) => f.confirmed !== true)
if (openRows.length) log(`${openRows.length} open findings carried over from earlier runs (${reverify.length} to verify first)`)
if (plan.uncovered.length) log(`files not covered by any unit (add them to .claude/review/units.yaml): ${plan.uncovered.join(', ')}`)
if (!plan.selected.length && !openRows.length) {
  log('every (unit, lens) pair is current — nothing to review')
  return { clean: true, remainingUnits: 0, uncovered: plan.uncovered }
}
log(`reviewing ${plan.selected.map((s) => `${s.unit}[${s.lenses.join(',')}]`).join(' ')}; ${plan.remainingUnits} more units pending after this run`)

// ---------------------------------------------------------------- Review + Verify (pipelined per unit)
const reverifying = reverify.length ? verify(reverify, 'carried') : Promise.resolve([])
const perUnit = await pipeline(
  plan.selected,
  (sel) =>
    spawn(
      fromCli(`discipline prompt reviewer ${sh(sel.unit)}${RUN === null ? '' : ` --run ${RUN}`}`, REVIEW_NOTHING),
      { label: `review:${sel.unit}`, phase: 'Review', schema: REVIEW, agentType: READER, ...reviewOpts },
      { role: 'reviewer', inputs: { unit: sel.unit, lenses: sel.lenses, ...(sel.since ? { since: sel.since } : {}) } },
    ),
  (rev, sel) => {
    // No prompt, nothing reviewed: the unit failed, and stays unmarked.
    if (!rev || noPrompt(rev)) return { sel, failed: true, findings: [] }
    const findings = rev.findings.map((f, i) => ({ ...f, unit: sel.unit, id: `${sel.unit}#${i + 1}` }))
    if (!findings.length) return { sel, rev, findings: [] }
    return verify(findings, sel.unit).then((verified) => ({ sel, rev, findings: verified }))
  },
)

const reverified = await reverifying
const results = perUnit.filter(Boolean)
const failedUnits = plan.selected.map((s) => s.unit).filter((u) => !results.some((r) => r.sel.unit === u && !r.failed))
// A diff review only has to read the changed files: a skip counts only if it names one of them
// (reviewers sometimes list unchanged files they rightly did not read, e.g. "x.tsx (unchanged)").
// Skips are free text ("x.go: read lines 1-2000 only", "partially read x.go"), so a changed path
// counts wherever it appears as a whole path; it fails safe: a skip naming a changed file is never dropped.
// `changed` lists only files that still exist (discipline review changed_files), so a deleted file is never a skip.
const realSkips = (r) => {
  const skipped = (r.rev && r.rev.skipped) || []
  if (!r.sel.since || !Array.isArray(r.sel.changed)) return skipped
  const names = (s, p) => new RegExp(`(^|[^\\w.-])${p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}($|[^\\w./-]|[.](?![\\w/-]))`).test(s)
  return skipped.filter((s) => r.sel.changed.some((p) => names(s, p)))
}
const partialUnits = results.filter((r) => r.rev && realSkips(r).length).map((r) => r.sel.unit)
if (failedUnits.length) log(`review failed for: ${failedUnits.join(', ')} — they stay unmarked`)
if (partialUnits.length) log(`partial review (files skipped) for: ${partialUnits.join(', ')} — they stay unmarked`)

const all = results.flatMap((r) => r.findings).concat(reverified)
// A defect nobody refuted is fixed, including one no verifier could judge (it is marked flaky above and
// reported) (docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md).
const confirmed = all.filter((f) => !isQuestion(f) && (f.real === true || f.real === null))
// Questions a verifier confirmed (this run, or in an earlier one whose build was put off): the fixer
// builds the recommendation of those that aren't blocking (recorded as assumed); the blocking ones wait
// for people. Refuted ones are rejected below. A question no verifier could judge is recorded open and
// verified again next run, and nothing is built for it meanwhile: building one decides product
// behaviour nobody checked against the spec (docs/decisions/2026-12-01-defects-nobody-refuted-are-fixed-a-verifier-without-a-verdic.md).
const questions = all.filter((f) => isQuestion(f) && f.real === true).concat(carriedQuestions)
const waiting = questions.filter((f) => f.blocking === true)
let toAssume = questions.filter((f) => f.blocking !== true)
const assumedOutcomes = []
const rejectedByVerifier = all.filter((f) => f.real === false)
const unverified = all.filter((f) => f.real === null && isQuestion(f))
const flaky = all.filter((f) => f.flaky)
const disputed = all.filter((f) => f.disputed)
log(`${all.length} findings: ${confirmed.length} confirmed, ${rejectedByVerifier.length} refuted, ${unverified.length} unverified, ${questions.length} questions (${toAssume.length} to build on the recommendation, ${waiting.length} waiting for people)`)
if (flaky.length) log(`verifiers gave no verdict twice for ${flaky.map((f) => f.id).join(', ')}: a flake to investigate (defects among them go to the fixer as reported)`)
if (disputed.length) log(`${disputed.length} serious findings refuted by one verifier but upheld by a second — sent to the fixer: ${disputed.map((f) => f.id).join(', ')}`)

// The read-only phases must have changed nothing in the reviewed units. If they did, nothing is fixed
// or marked in this run: the findings stay open (verified ones keep their flag) and the units are
// reviewed again later. The stray changes are left in place for the user to inspect.
const touchedUnits = plan.selected.map((s) => s.unit)
let strayWrites = []
if (touchedUnits.length) {
  const t = await spawn(
    `Run exactly \`${RP} touched ${touchedUnits.map((u) => `--unit ${u}`).join(' ')}\` from the repository root and return its JSON list as \`files\`, unchanged. Do nothing else.`,
    { label: 'touched', phase: 'Verify', schema: TOUCHED, effort: 'low' },
  )
  strayWrites = t ? t.files : null
}
const readOnlyHeld = Array.isArray(strayWrites) && strayWrites.length === 0
if (!readOnlyHeld) {
  log(strayWrites === null
    ? 'could not check that the reviewers wrote nothing — not fixing or marking anything this run'
    : `files changed during the read-only phases: ${strayWrites.join(', ')} — not fixing or marking anything this run; inspect them with git diff`)
  failedUnits.push(...touchedUnits)
}

// ---------------------------------------------------------------- Fix + delta review
const outcomes = []
// Every outcome keeps its evidence: the failure scenario, the proposed fix and the verifier's reasoning
// (the history is the review's audit trail, `discipline review evidence` reports it). `review.py record`
// adds the snapshot of the code this run reviewed.
const clip = (t, n) => (t ? String(t).slice(0, n) : null)
const record = (f, status, reason) =>
  outcomes.push({
    unit: f.unit || null, lens: f.lens, severity: f.severity, file: f.file, line: f.line || null, title: f.title, status,
    // What sort of finding it is (the reviewer's slug), so repeats can be counted; and defect or question.
    kind: f.kind || null, type: isQuestion(f) ? 'question' : 'defect',
    reason: (reason || '').slice(0, 300),
    scenario: clip(f.scenario, 600), fix: clip(f.fix, 400), verdict: clip(f.verdict, 400),
    // Open findings keep their details so a later run can fix them without re-reviewing.
    // `confirmed` lets the next run skip re-verification only for verifier-confirmed findings.
    ...(status === 'open' ? { scenario: f.scenario, fix: f.fix, confirmed: f.confirmed === true } : {}),
    // An open question (its build put off for a passing reason) keeps what the next run needs to build it.
    ...(status === 'open' && isQuestion(f) ? { options: f.options || [], blocking: f.blocking === true } : {}),
    // Questions and assumptions keep what people need to decide; `review record` lists them in docs/assumptions/.
    ...(status === 'question' || status === 'assumed'
      ? { scenario: f.scenario, fix: f.fix, options: f.options || [], blocking: status === 'question' ? f.blocking === true : false }
      : {}),
  })
rejectedByVerifier.forEach((f) => record(f, 'rejected', f.verdict))
waiting.forEach((f) => record(f, 'question', f.verdict))
unverified.forEach((f) => record(f, 'open', 'no verifier gave a verdict (twice): verified again next run'))

// A question whose build was put off for a passing reason (usage guard, a failed fixer, a read-only
// breach, the delta limit) is recorded open, like a deferred defect, so the next run builds it.
function putOff(fs, why) { fs.forEach((f) => record({ ...f, type: 'question', blocking: false }, 'open', why)) }
// A question the fixer rejected on purpose stays a question, with nothing built: listed for people, not blocking.
function notBuilt(fs, why) { fs.forEach((f) => record({ ...f, blocking: false }, 'question', why)) }

let gate = { gatePassing: null, gateFailures: [] }
let toFix = carried.concat(confirmed)
if (!readOnlyHeld) {
  toFix.forEach((f) => record(f, 'open', 'not fixed: files changed during the read-only phases'))
  putOff(toAssume, 'not built yet: files changed during the read-only phases')
  toFix = []
  toAssume = []
}
// The units of the findings the first fixer pass was given: the delta reviewer gets only their context
// (later passes fix delta findings, which have no unit, in the same code).
const fixedUnits = [...new Set(toFix.concat(toAssume).map((f) => f.unit).filter(Boolean))]
const deltaHistory = []
// True while the latest fixer pass has not been followed by a successful delta review.
let unreviewedFix = false
// Fix passes after the first (fixing what a delta review found): the runs log's `repairs`.
let repairs = 0
for (let d = 0; toFix.length || toAssume.length; d++) {
  phase('Fix')
  if (!(await quotaOk(d === 0 ? 'fix' : `fix:delta${d}`))) {
    stoppedForQuota = true
    toFix.forEach((f) => record(f, 'open', `deferred: weekly usage guard (${stopAt}%)`))
    putOff(toAssume, `not built yet: usage guard (${limits})`)
    break
  }
  if (d > 0) repairs += 1
  // The fixer writes its own input (it may write; the readers can't): the findings, the questions to build, the blocking ones.
  const fixLabel = d === 0 ? 'fix' : `fix:delta${d}`
  const fixInput = inputFile(fixLabel)
  const fix = await spawn(
    `From the repository root: ${writeJson(fixInput)}, then run \`discipline prompt fixer --input ${fixInput}\` and follow what it prints: it is your brief for this step. If either fails, change nothing and return nothing fixed or rejected, gatePassing=false and the error under \`gateFailures\`. ${hashOf(`discipline prompt fixer --input ${fixInput}`)}\n${withRun({
      findings: toFix.map(forPrompt), assume: toAssume.map(forPrompt), waiting: waiting.map((q) => ({ title: q.title, file: q.file, scenario: q.scenario })) })}`,
    { label: fixLabel, phase: 'Fix', schema: FIXED },
    { role: 'fixer', inputs: { findings: toFix.map((f) => f.id), assume: toAssume.map((f) => f.id), input: fixInput } })
  if (!fix) {
    toFix.forEach((f) => record(f, 'open', 'fixer failed'))
    putOff(toAssume, 'not built yet: fixer failed')
    log('fixer failed — findings recorded as open')
    break
  }
  gate = fix
  unreviewedFix = true
  // Fixers sometimes report "id: what I did" instead of the bare id; match on the leading id.
  const idOf = (x) => { const m = /^\s*\[?([\w.-]+#\d+)/.exec(String(x)); return m ? m[1] : String(x).trim() }
  const fixedIds = new Set(fix.fixed.map(idOf))
  const rej = new Map(fix.rejected.map((r) => [idOf(r.id), r.justification]))
  // A finding whose fix needs a blocking product decision becomes a question for people.
  const asked = new Map(fix.rejected.filter((r) => r.question).map((r) => [idOf(r.id), r]))
  // Built on an assumption: the questions given to build, and findings the fixer settled on its recommendation.
  const assumedById = new Map((fix.assumed || []).map((a) => [idOf(a.id), a]))
  const builtOn = (f, q, why) => {
    const a = q ? { ...f, type: 'question', scenario: q.unclear, options: q.options, fix: q.recommended } : f
    assumedOutcomes.push(a)
    record(a, 'assumed', why)
  }
  toFix.forEach((f) => {
    const q = asked.get(f.id)
    const a = assumedById.get(f.id)
    if (q) {
      const question = { ...f, type: 'question', scenario: q.question.unclear, options: q.question.options, fix: q.question.recommended, blocking: true }
      waiting.push(question)
      // An interim security fix may have been applied anyway; the question still goes to people.
      record(question, 'question', `fixer: ${q.justification}`)
    } else if (a && a.question) builtOn(f, a.question, 'fixer built its recommendation')
    // Reported as built on an assumption without saying what was assumed: list it with the finding's own words.
    else if (a) builtOn({ ...f, type: 'question' }, null, 'fixer built it on an assumption it did not describe')
    else if (rej.has(f.id)) record(f, 'rejected', `fixer: ${rej.get(f.id)}`)
    else record(f, fixedIds.has(f.id) ? 'fixed' : 'open', fixedIds.has(f.id) ? '' : 'fixer did not report it')
  })
  toAssume.forEach((f) => {
    const q = asked.get(f.id)
    if (q) {
      // The fixer judged it blocking: nothing built, and it holds back the tasks in its unit.
      const question = { ...f, type: 'question', scenario: q.question.unclear || f.scenario, options: q.question.options || f.options,
        fix: q.question.recommended || f.fix, blocking: true }
      waiting.push(question)
      record(question, 'question', `fixer: ${q.justification}`)
    } else if (assumedById.has(f.id) || fixedIds.has(f.id)) builtOn(f, null, 'built on the recommended option')
    else if (rej.has(f.id)) notBuilt([f], `not built: ${rej.get(f.id)}`)
    else putOff([f], 'not built yet: the fixer did not report it')
  })
  const unreported = toFix.filter((f) => !fixedIds.has(f.id) && !rej.has(f.id) && !assumedById.has(f.id)).length
  if (unreported) log(`fixer did not report ${unreported} of ${toFix.length} findings — recorded as open for the next run`)
  if (asked.size) log(`fixer handed ${asked.size} finding(s) back as questions for people (blocking)`)
  const builtThisPass = toAssume.filter((f) => !asked.has(f.id) && (assumedById.has(f.id) || fixedIds.has(f.id))).length
    + toFix.filter((f) => !asked.has(f.id) && assumedById.has(f.id)).length
  if (builtThisPass) log(`${builtThisPass} question(s) built on the recommended option — listed in docs/assumptions/ for people`)
  toAssume = []

  phase('Delta')
  if (!(await quotaOk(`delta${d + 1}`))) {
    stoppedForQuota = true
    log('fixer changes not delta-reviewed — reviewed units stay unmarked so they are re-checked later')
    failedUnits.push(...plan.selected.map((s) => s.unit))
    break
  }
  const deltaLenses = LENSES.filter((l) => toFix.some((f) => f.lens === l) || plan.selected.some((s) => s.lenses.includes(l)))
  // Each lens's checklist as the checks of a unit reviewed through it have it (from before the change).
  const deltaUnits = plan.selected.map((s) => s.unit).filter((u) => fixedUnits.includes(u))
  if (!deltaUnits.length) deltaUnits.push(...plan.selected.map((s) => s.unit))
  const deltaUnit = (l) => (plan.selected.find((s) => s.lenses.includes(l) && fixedUnits.includes(s.unit)) || plan.selected.find((s) => s.lenses.includes(l)) || {}).unit
  const builtAssumptions = assumedOutcomes.map((f) => `${f.file}: ${f.title} (built: ${f.fix})`)
  const deltaInput = await stage(`delta:${d + 1}`, 'Delta', { units: deltaUnits, lenses: deltaLenses.map((l) => ({ lens: l, unit: deltaUnit(l) })),
    fixedUnits, built: builtAssumptions, raised: deltaHistory })
  const delta = await spawn(
    fromCli(`discipline prompt delta-reviewer --input ${deltaInput}`, REVIEW_NOTHING),
    { label: `delta:${d + 1}`, phase: 'Delta', schema: REVIEW, agentType: READER, ...reviewOpts },
    { role: 'delta-reviewer', inputs: { units: deltaUnits, lenses: deltaLenses, input: deltaInput } },
  )
  if (!delta || noPrompt(delta)) {
    log('delta review failed — fixer changes are not re-reviewed; units stay unmarked for safety')
    failedUnits.push(...plan.selected.map((s) => s.unit))
    break
  }
  unreviewedFix = false
  const deltaFindings = delta.findings.map((f, i) => ({ ...f, id: `delta${d + 1}#${i + 1}` }))
  deltaFindings.filter((f) => isQuestion(f) && f.blocking === true).forEach((f) => { waiting.push(f); record(f, 'question', 'raised by the delta review') })
  toAssume = deltaFindings.filter((f) => isQuestion(f) && f.blocking !== true)
  toFix = deltaFindings.filter((f) => !isQuestion(f))
  deltaHistory.push(...deltaFindings.map((f) => `${f.file}: ${f.title}`))
  log(`delta ${d + 1}: ${toFix.length} findings in the fixer's changes`)
  if ((toFix.length || toAssume.length) && d + 1 >= maxDelta) {
    toFix.forEach((f) => record(f, 'open', 'found in delta review after the last fix pass'))
    putOff(toAssume, 'not built yet: raised by the delta review after the last fix pass')
    log(`delta limit reached — ${toFix.length} findings and ${toAssume.length} questions recorded as open for the next run`)
    break
  }
}

// ---------------------------------------------------------------- Record
phase('Record')
// Never advance ledger pairs over fixer edits that no delta review has seen, or over files changed
// during the read-only phases.
const noAdvance = unreviewedFix || !readOnlyHeld
const markPairs = results
  .filter((r) => !r.failed && r.rev && !realSkips(r).length && !failedUnits.includes(r.sel.unit))
  .flatMap((r) => r.sel.lenses.map((l) => `${r.sel.unit}:${l}`))
// The run for the runs log: the agents spawned (this record step included), extra fix passes and the
// verifiers that gave no verdict; `review record` adds the start and the units from the plan.
const runInfo = {
  agents: spawned + 1,
  repairs,
  flakes: flaky.map((f) => ({ lens: f.lens, unit: f.unit || null, file: f.file, title: f.title })),
}
// Every agent step before the record step (which writes them), each a line of its own in the runs log;
// `review record` adds the run's id and its tree to them.
const stepsLogged = steps.slice()
const rec = await spawn(
  `From the repository root, do exactly these steps and nothing else:
1. Write this JSON verbatim to .claude/review/outcomes.tmp.json (use a quoted heredoc so nothing is interpolated):
${JSON.stringify({ outcomes, run: { ...runInfo, steps: stepsLogged } })}
2. Run \`${RP} record .claude/review/outcomes.tmp.json && rm .claude/review/outcomes.tmp.json\` and return the N it prints ("recorded N") as \`recorded\`.
3. Run \`${RP} mark ${noAdvance ? '--no-advance ' : ''}${markPairs.join(' ')}\`
4. Run \`${RP} status\` and return its output verbatim as \`status\`. ok=true only if every command succeeded.`,
  { label: 'record', phase: 'Record', schema: RECORDED, effort: 'low' },
)

// The outcomes pass through an agent's heredoc; a count mismatch means rows were lost or invented.
const recordOk = !!(rec && rec.ok && rec.recorded === outcomes.length)
if (rec && rec.recorded !== outcomes.length) log(`record step wrote ${rec.recorded} rows, expected ${outcomes.length} — check .claude/review/history.jsonl`)

return {
  stoppedForQuota,
  readOnlyHeld,
  strayWrites: strayWrites || [],
  // Behaviour the written intent doesn't settle, all listed in docs/assumptions/ (`discipline assumptions`)
  // for people to answer by ticking: `assumed` was built on the recommended option and nothing waits;
  // `questions` got nothing built (the blocking ones hold back the tasks in their unit).
  assumed: assumedOutcomes.map((f) => ({ id: f.id, unit: f.unit || null, file: f.file, title: f.title, unclear: f.scenario, options: f.options || [], built: f.fix })),
  questions: outcomes.filter((o) => o.status === 'question').map((o) => ({ unit: o.unit, file: o.file, title: o.title, unclear: o.scenario, options: o.options || [], recommended: o.fix, blocking: o.blocking === true })),
  // Verifiers that gave no verdict twice: a flake in the loop to investigate, like a flaky test.
  verifierFlakes: flaky.map((f) => ({ id: f.id, unit: f.unit || null, lens: f.lens, file: f.file, title: f.title })),
  disputed: disputed.map((f) => ({ id: f.id, lens: f.lens, severity: f.severity, file: f.file, title: f.title, verdict: f.verdict })),
  reviewed: plan.selected.map((s) => s.unit),
  marked: markPairs.length,
  failedUnits,
  partialUnits,
  remainingUnits: plan.remainingUnits,
  // The fixer's gate (lint + affected tests); the full gate still has to run once afterwards.
  gate: { scope: 'lint + affected tests', passing: gate.gatePassing, failures: gate.gateFailures, next: `run ${GATE}` },
  counts: {
    found: all.length,
    fixed: outcomes.filter((o) => o.status === 'fixed').length,
    rejected: outcomes.filter((o) => o.status === 'rejected').length,
    open: outcomes.filter((o) => o.status === 'open').length,
    questions: outcomes.filter((o) => o.status === 'question').length,
    assumed: outcomes.filter((o) => o.status === 'assumed').length,
  },
  outcomes,
  // What the runs log got for this run (`review record` adds its start and units).
  run: runInfo,
  // The agent steps the runs log got for this run, one line each.
  steps: stepsLogged,
  recordOk,
  status: rec ? rec.status : 'record step failed — run discipline review status',
}
