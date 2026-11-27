import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const root = new URL('../', import.meta.url)
const planPath = fileURLToPath(new URL('plan.md', root))
const plan = readFileSync(planPath, 'utf8')

const acceptable = /^(PLAN|plan|PROMPT|prompt|ANALYSIS|analysis|RESEARCH|research|INVESTIGATION|investigation|HANDOFF|handoff|PROGRESS|progress)-.+\.md$/
const links = [...plan.matchAll(/\[[^\]]+\]\(([^)]+)\)/g)].map((match) => match[1])

assert.ok(links.length >= 15, `expected plan links, found ${links.length}`)

for (const link of links) {
  const target = new URL(link, root)
  assert.equal(existsSync(fileURLToPath(target)), true, `missing plan link target: ${link}`)
  const basename = link.split('/').at(-1)
  if (link.startsWith('.project_documents/') && !basename.startsWith('DESIGN')) {
    assert.match(basename, acceptable, `unaccepted plan-file prefix: ${link}`)
  }
}

const sections = plan.split(/\n## /)
assert.match(sections[0], /^# MetaDatarr self-management plan/)
assert.match(sections[1], /^Production verification gate \(read first\)/)
assert.match(sections.at(-1), /^Release backlog — steps 9-12 \(after all sprints\)/)

const backlog = sections.at(-1)
const backlogTasks = backlog.split('\n').filter((line) => line.startsWith('- [ ] (plan) [sprint:release]'))
assert.equal(backlogTasks.length, 3, `expected three remaining release backlog plan tasks, found ${backlogTasks.length}`)
assert.match(backlog, /GitHub repo `michaelpeele\/metadatarr`/)
assert.match(backlog, /multiarch Docker image/)
assert.match(backlog, /Looparr/)
assert.match(backlog, /card icon/)

console.log('plan link tests passed')
