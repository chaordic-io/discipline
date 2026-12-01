// Parses each workflow script given as an argument, as the workflow runtime does: its body runs inside
// an async function (it ends with a top-level `return`), and `export const meta` is a plain declaration.
// Exits non-zero, naming the file, on a syntax error. Used by the gate (`make lint`).
const fs = require('fs')
for (const file of process.argv.slice(2)) {
  const body = fs.readFileSync(file, 'utf8').replace(/^export const meta/m, 'const meta')
  try {
    new Function('agent', 'args', 'log', 'phase', 'parallel', 'pipeline', 'workflow', 'budget', `return (async () => {${body}\n})`)
  } catch (e) {
    console.error(`${file}: ${e.message}`)
    process.exit(1)
  }
}
