// Runs a workflow script end to end with scripted agents, for tests of its bookkeeping (what it records
// for each finding). Reads {script, args, responses} as JSON on stdin; `responses` maps an agent's label
// (plan, review:<unit>, verify:<scope>, touched, fix, delta:1, ...) to its structured result, or to null
// for an agent that failed. An unscripted record step succeeds; any other unscripted label fails.
// `workflows` maps a nested workflow's name to its result. Prints {result, prompts, calls, logs} as JSON: the
// script's return value, each agent's prompt by label, the nested workflow calls and the log lines; `types` and
// `schemas` give each agent's type and result schema by label.
const fs = require('fs')
const input = JSON.parse(fs.readFileSync(0, 'utf8'))
const body = fs.readFileSync(input.script, 'utf8').replace(/^export const meta/m, 'const meta')
const prompts = {}
const types = {}
const schemas = {}
const agent = async (prompt, opts) => {
  prompts[opts.label] = prompt
  if (opts.agentType) types[opts.label] = opts.agentType
  if (opts.schema) schemas[opts.label] = opts.schema
  if (opts.label === 'record' && !(opts.label in input.responses)) return { ok: true, recorded: -1, status: '' }
  return opts.label in input.responses ? input.responses[opts.label] : null
}
const pipeline = (items, first, then) => Promise.all(items.map(async (x) => then(await first(x), x)))
const parallel = (fns) => Promise.all(fns.map((f) => f()))
// As in Claude Code's workflow runtime, a script has no clock: Date.now() and new Date() throw there (they
// would break resume), so they throw here too.
const NO_CLOCK = 'Date.now() / new Date() are unavailable in workflow scripts (breaks resume)'
const NoDate = function () { throw new Error(NO_CLOCK) }
NoDate.now = () => { throw new Error(NO_CLOCK) }
const run = new Function('agent', 'args', 'log', 'phase', 'parallel', 'pipeline', 'workflow', 'budget', 'Date', `return (async () => {${body}\n})`)
// A nested workflow returns what `workflows` scripts for its name, or fails as an unknown one would; a list
// scripts its calls in order, the last result repeating.
const calls = []
const workflow = async (name, a) => {
  calls.push({ name, args: a })
  if (input.workflows && name in input.workflows) {
    const scripted = input.workflows[name]
    if (!Array.isArray(scripted)) return scripted
    return scripted[Math.min(calls.filter((c) => c.name === name).length, scripted.length) - 1]
  }
  throw new Error(`unknown workflow ${name}`)
}
const logs = []
run(agent, input.args || {}, (m) => logs.push(m), () => {}, parallel, pipeline, workflow, null, NoDate)()
  .then((result) => process.stdout.write(JSON.stringify({ result, prompts, types, schemas, calls, logs })))
  .catch((e) => { console.error(e.stack || String(e)); process.exit(1) })
