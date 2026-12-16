// Docker runtime contract: build the image, start it without host ports on
// arr_network, and prove the frontend and health API are reachable internally.
import assert from 'node:assert/strict'
import { randomBytes } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const rootPath = fileURLToPath(new URL('../', import.meta.url))
const codePath = fileURLToPath(new URL('../code/', import.meta.url))
const image = 'metadatarr:runtime-test'
const container = 'metadatarr-runtime-test'
const volume = 'metadatarr_runtime_test_data'
const network = 'arr_network'

const compose = readFileSync(new URL('../code/docker-compose.yml', import.meta.url), 'utf8')
assert.match(compose, /^networks:\n  arr_network:\n    external: true$/m, 'compose must declare external arr_network')
assert.match(compose, /^      arr_network:\n        aliases:\n          - metadatarr$/m, 'compose must alias metadatarr on arr_network')

const docker = (args, { allowFail = false, input } = {}) => {
  const result = spawnSync('docker', args, {
    cwd: rootPath,
    encoding: 'utf8',
    input,
    maxBuffer: 64 * 1024 * 1024,
  })
  if (result.error) {
    if (allowFail) return result
    throw result.error
  }
  if (result.status !== 0 && !allowFail) {
    const tail = `${result.stdout ?? ''}\n${result.stderr ?? ''}`.trim().split('\n').slice(-30).join('\n')
    throw new Error(`docker ${args[0]} failed (${result.status}):\n${tail}`)
  }
  return result
}

const probe = docker(['version', '--format', '{{.Server.Version}}'], { allowFail: true })
if (probe.error || probe.status !== 0) {
  console.log('docker runtime tests skipped: docker daemon unavailable')
  process.exit(0)
}

let createdNetwork = false
let started = false
try {
  docker(['rm', '-f', container], { allowFail: true })
  docker(['volume', 'rm', '-f', volume], { allowFail: true })
  docker(['rmi', '-f', image], { allowFail: true })

  const existingNetwork = docker(['network', 'inspect', network], { allowFail: true })
  if (existingNetwork.status !== 0) {
    docker(['network', 'create', network])
    createdNetwork = true
  }

  docker(['build', '-t', image, codePath])
  docker(['volume', 'create', volume])

  const fernetKey = randomBytes(32)
    .toString('base64')
    .replace(/\+/g, '-')
    .replace(/\//g, '_')

  docker([
    'run', '-d',
    '--name', container,
    '--network', network,
    '--network-alias', 'metadatarr',
    '--read-only',
    '--tmpfs', '/tmp:size=64m,mode=1777,uid=10001,gid=10001',
    '--tmpfs', '/var/cache/nginx:size=64m,mode=700,uid=10001,gid=10001',
    '-v', `${volume}:/data`,
    '-e', 'AUTH_DISABLED=true',
    '-e', 'DATABASE_URL=sqlite+aiosqlite:////data/db/metadatarr.db',
    '-e', 'IMAGE_CACHE_DIR=/data/image_cache',
    '-e', `PROVIDER_KEY_ENCRYPTION_KEY=${fernetKey}`,
    '-e', `PLEX_TOKEN_ENCRYPTION_KEY=${fernetKey}`,
    image,
  ])
  started = true

  let healthy = false
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const health = docker(
      ['exec', container, 'curl', '-fsS', 'http://127.0.0.1:5252/health'],
      { allowFail: true },
    )
    if (health.status === 0 && health.stdout.includes('"healthy"')) {
      healthy = true
      break
    }
    const running = docker(['inspect', '-f', '{{.State.Running}}', container], { allowFail: true })
    if (running.status !== 0 || running.stdout.trim() !== 'true') {
      const logs = docker(['logs', container], { allowFail: true })
      throw new Error(`metadatarr runtime container exited before healthy:\n${logs.stdout}${logs.stderr}`)
    }
    Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 1000)
  }
  assert.ok(healthy, 'container did not become healthy on internal port 5252')

  // No host ports are published by the app container.
  const bindings = docker(['inspect', '-f', '{{json .HostConfig.PortBindings}}', container])
    .stdout.trim()
  const parsedBindings = bindings === 'null' ? {} : JSON.parse(bindings)
  assert.deepEqual(parsedBindings, {}, 'app container publishes host port bindings')
  const portMappings = docker(['port', container], { allowFail: true }).stdout.trim()
  assert.equal(portMappings, '', 'docker port must not map app ports to the host')

  // Reach the UI and proxied health endpoint from another container on arr_network.
  const probeResult = docker([
    'run', '--rm', '--network', network, 'alpine:3.20', 'sh', '-c',
    'wget -qO- http://metadatarr:5253/ | grep -q MetaDatarr && wget -qO- http://metadatarr:5253/api/health | grep -q healthy',
  ])
  assert.equal(probeResult.status, 0, 'frontend not reachable on arr_network')

  console.log('docker runtime tests passed')
} catch (error) {
  console.error(`docker runtime tests failed: ${error.message}`)
  if (started) {
    const logs = docker(['logs', container], { allowFail: true })
    const tail = `${logs.stdout ?? ''}${logs.stderr ?? ''}`.trim().split('\n').slice(-20).join('\n')
    if (tail) console.error(tail)
  }
  process.exitCode = 1
} finally {
  docker(['rm', '-f', container], { allowFail: true })
  docker(['volume', 'rm', '-f', volume], { allowFail: true })
  docker(['rmi', '-f', image], { allowFail: true })
  if (createdNetwork) docker(['network', 'rm', network], { allowFail: true })
}
