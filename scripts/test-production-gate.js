import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')
const plan = read('../plan.md')
const sandbox = read('../.project_documents/PROMPT-sandbox-first.md')
const tests = read('../.project_documents/PROMPT-develop-tests.md')

assert.match(plan, /## Production verification gate \(read first\)/)
assert.match(plan, /Build from current source: `cd code\/frontend && npm run build`/)
assert.match(plan, /Confirm served HTML, CSS, JS, and `favicon\.svg` match local `code\/frontend\/dist`/)
assert.match(plan, /Confirm `\/api\/v1\/auth\/keys\/status` responds through nginx/)
assert.match(plan, /Only then mark the task `\[x\]` and write handoff/)
assert.match(plan, /never raw `docker compose`/i)
assert.match(sandbox, /never raw `docker compose`/i)
assert.match(sandbox, /sandbox first/i)
assert.match(tests, /root `npm test` chain/)
assert.match(tests, /source-changing task adds or updates one focused test/)

for (const [name, text] of [['plan', plan], ['sandbox', sandbox], ['tests', tests]]) {
  assert.doesNotMatch(text, /docker compose up/, `${name} must not run raw docker compose up`)
}

console.log('production gate tests passed')
