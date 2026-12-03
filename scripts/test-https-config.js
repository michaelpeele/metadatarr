// Static contract for Tailscale HTTPS termination and reverse proxy config.
// Keeps the serve template, CORS defaults, docs, and compose wiring aligned.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (relative) => readFileSync(new URL(relative, import.meta.url), 'utf8')

const serveTemplate = JSON.parse(read('../code/tailscale-serve.example.json'))
const config = read('../code/backend/app/core/config.py')
const envExample = read('../code/.env.example')
const nginx = read('../code/nginx.conf')
const compose = read('../code/docker-compose.yml')
const readme = read('../code/README.md')
const dockerDoc = read('../code/DOCKER.md')
const gitignore = read('../.gitignore')
const packageJson = JSON.parse(read('../package.json'))

const HTTPS_ORIGIN = 'https://metadatarr.tail0307d.ts.net'
const CORS_DEFAULT = `${HTTPS_ORIGIN},http://localhost:5253,http://127.0.0.1:5253`

// Tailscale terminates TLS on 443 and proxies to nginx on 127.0.0.1:5253.
assert.deepEqual(serveTemplate, {
  TCP: {
    443: {
      HTTPS: true,
    },
  },
  Web: {
    'metadatarr.tail0307d.ts.net:443': {
      Handlers: {
        '/': {
          Proxy: 'http://127.0.0.1:5253',
        },
      },
    },
  },
})

// Funnel is opt-in only: the tracked template must never publish the UI.
assert.ok(!('AllowFunnel' in serveTemplate), 'serve template still enables Funnel')

// Backend and environment defaults allow the same three explicit origins.
assert.ok(config.includes(`CORS_ALLOWED_ORIGINS: str = "${CORS_DEFAULT}"`))
assert.ok(envExample.includes('TS_CERT_DOMAIN=metadatarr.tail0307d.ts.net'))
assert.ok(envExample.includes(CORS_DEFAULT))
assert.ok(envExample.includes('${TS_DATA_DIR}/certs'))
assert.ok(envExample.includes('Never commit certs or code/tailscale-data/.'))

// nginx stays HTTP-only on 5252 and 5253.
assert.match(nginx, /listen 5252;/)
assert.match(nginx, /listen 5253;/)
assert.doesNotMatch(nginx, /listen 443 ssl/)

// Compose keeps the Tailscale sidecar as proxy and exposes no direct app ports.
assert.ok(compose.includes('TS_SERVE_CONFIG=/var/lib/tailscale/serve.json'))
assert.ok(compose.includes('network_mode: "service:tailscale"'))
assert.match(compose, /test: \["CMD", "curl", "-f", "http:\/\/127\.0\.0\.1:5252\/health"\]/)
const metadatarrBlock = compose.slice(
  compose.indexOf('\n  metadatarr:'),
  compose.indexOf('\n  doctor:'),
)
assert.ok(metadatarrBlock.length > 0)
assert.doesNotMatch(metadatarrBlock, /^\s+ports:/m)

// Runtime state stays untracked.
assert.match(gitignore, /^code\/tailscale-data\/$/m)

// Both docs describe the template, HTTPS URL, CORS, certs, and verification.
for (const [name, doc] of [['README.md', readme], ['DOCKER.md', dockerDoc]]) {
  assert.ok(doc.includes('code/tailscale-serve.example.json'), `${name} must mention the serve template`)
  assert.ok(doc.includes(HTTPS_ORIGIN), `${name} must mention the Tailscale HTTPS URL`)
  assert.ok(doc.includes('127.0.0.1:5253'), `${name} must mention the nginx proxy target`)
  assert.ok(doc.includes('CORS_ALLOWED_ORIGINS'), `${name} must mention CORS origins`)
  assert.ok(doc.includes('${TS_DATA_DIR}/serve.json'), `${name} must mention the serve config path`)
  assert.ok(doc.includes('${TS_DATA_DIR}/certs'), `${name} must mention the cert directory`)
  assert.ok(/no new host ports/i.test(doc), `${name} must state no new host ports`)
  assert.ok(
    doc.includes(`curl -k -i ${HTTPS_ORIGIN}/api/v1/auth/keys/status`),
    `${name} must include an HTTPS verification command`,
  )
}

// Focused script is registered in the root chain.
assert.equal(packageJson.scripts['test:https'], 'node scripts/test-https-config.js')
assert.ok(packageJson.scripts.test.endsWith('npm run test:https'))

console.log('https config contract tests passed')
