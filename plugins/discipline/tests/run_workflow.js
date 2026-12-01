// Runs a workflow script end to end with scripted agents, for tests of its bookkeeping (what it records
// for each finding). Reads {script, args, responses} as JSON on stdin; `responses` maps an agent's label
// (plan, review:<unit>, verify:<scope>, touched, fix, delta:1, ...) to its structured result, or to null
// for an agent that failed. An unscripted record step succeeds; any other unscripted label fails.
// Prints {result, prompts} as JSON: the script's return value and each agent's prompt by label.
const fs = require('fs')
const input = JSON.parse(fs.readFileSync(0, 'utf8'))
const body = fs.readFileSync(input.script, 'utf8').replace(/^export const meta/m, 'const meta')
const prompts = {}
const agent = async (prompt, opts) => {
  prompts[opts.label] = prompt
  if (opts.label === 'record' && !(opts.label in input.responses)) return { ok: true, recorded: -1, status: '' }
  return opts.label in input.responses ? input.responses[opts.label] : null
}
const pipeline = (items, first, then) => Promise.all(items.map(async (x) => then(await first(x), x)))
const parallel = (fns) => Promise.all(fns.map((f) => f()))
const run = new Function('agent', 'args', 'log', 'phase', 'parallel', 'pipeline', 'workflow', 'budget', `return (async () => {${body}\n})`)
run(agent, input.args || {}, () => {}, () => {}, parallel, pipeline, null, null)()
  .then((result) => process.stdout.write(JSON.stringify({ result, prompts })))
  .catch((e) => { console.error(e.stack || String(e)); process.exit(1) })
