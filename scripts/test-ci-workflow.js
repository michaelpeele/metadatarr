import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'

const ciPath = new URL('../.github/workflows/ci.yml', import.meta.url)
const dockerPath = new URL('../.github/workflows/docker-publish.yml', import.meta.url)

assert.ok(existsSync(ciPath), 'ci.yml must exist')

const ci = readFileSync(ciPath, 'utf8')
const docker = readFileSync(dockerPath, 'utf8')

const ciChecks = [
  ['push trigger', /^on:\s*\n\s+push:/m],
  ['pull_request trigger', /^\s+pull_request:/m],
  ['least privilege', /\bcontents: read\b/],
  ['concurrency group', /^\s+group: ci-\$\{\{ github\.workflow \}\}-\$\{\{ github\.ref \}\}/m],
  ['cancel in progress', /^\s+cancel-in-progress: true/m],
  ['lint job', /^\s+lint:\s*$/m],
  ['test job', /^\s+test:\s*$/m],
  ['pinned actionlint', /actionlint@v1\.7\.7\b/],
  ['actionlint run', /\bactionlint\b[^\n]*\.github\/workflows\/\*\.yml\b/],
  ['Node setup', /actions\/setup-node@v4\b/],
  ['Node 20', /node-version: '20'/],
  ['npm cache path', /cache-dependency-path: code\/frontend\/package-lock\.json/],
  ['Python setup', /actions\/setup-python@v5\b/],
  ['Python 3.11', /python-version: '3\.11'/],
  ['frontend install', /npm ci --prefix code\/frontend\b/],
  ['runtime requirements install', /python -m pip install -r code\/backend\/requirements\.txt/],
  ['dev requirements install', /python -m pip install -r code\/backend\/requirements\.txt -r code\/backend\/requirements-dev\.txt/],
  ['root test command', /^\s+run: npm test\s*$/m],
]

for (const [label, pattern] of ciChecks) {
  assert.match(ci, pattern, `ci.yml must contain ${label}`)
}

assert.doesNotMatch(ci, /docker (build|buildx build|compose build)\b/, 'ci.yml must not build images')

const dockerChecks = [
  ['tag-only push trigger', /^on:\s*\n\s+push:\s*\n\s+tags:\s*\n\s+- 'v\*'/m],
  ['workflow dispatch', /^\s+workflow_dispatch:/m],
  ['contents read', /\bcontents: read\b/],
  ['packages write', /\bpackages: write\b/],
  ['concurrency group', /\bgroup: docker-publish-\$\{\{ github\.ref \}\}/],
  ['cancel in progress', /\bcancel-in-progress: true\b/],
  ['amd64 build job', /^\s+build-amd64:\s*$/m],
  ['arm64 build job', /^\s+build-arm64:\s*$/m],
  ['merge job', /^\s+merge:\s*$/m],
  ['ubuntu-latest runner', /runs-on: ubuntu-latest/],
  ['arm runner', /runs-on: ubuntu-24\.04-arm/],
  ['build context', /context: code/],
  ['amd64 platform', /platforms: linux\/amd64/],
  ['arm64 platform', /platforms: linux\/arm64/],
  ['amd64 cache scope', /scope=linux-amd64/],
  ['arm64 cache scope', /scope=linux-arm64/],
  ['amd64 digest artifact', /name: digests-linux-amd64/],
  ['arm64 digest artifact', /name: digests-linux-arm64/],
  ['manifest creation', /docker buildx imagetools create/],
  ['amd64 manifest grep', /grep -q 'linux\/amd64'/],
  ['arm64 manifest grep', /grep -q 'linux\/arm64'/],
]

for (const [label, pattern] of dockerChecks) {
  assert.match(docker, pattern, `docker-publish.yml must contain ${label}`)
}

console.log('CI workflow tests passed')
