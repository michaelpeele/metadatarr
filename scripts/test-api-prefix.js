import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const apiUrl = new URL('../code/frontend/src/api.js', import.meta.url)
const nginx = readFileSync(new URL('../code/nginx.conf', import.meta.url), 'utf8')
const config = readFileSync(new URL('../code/backend/app/core/config.py', import.meta.url), 'utf8')

global.localStorage = {
  getItem: () => 'test-key',
  setItem: () => {},
  removeItem: () => {},
}

let call = null
global.fetch = async (url, options) => {
  call = { url, options }
  return { ok: true, status: 200, json: async () => ({ active: true }) }
}

const { validateKey } = await import(apiUrl.href)
const active = await validateKey('test-key')

assert.equal(active, true)
assert.equal(call.url, '/api/v1/auth/keys/status')
assert.equal(call.options.headers.Authorization, 'Bearer test-key')
assert.match(nginx, /location \/api\/ \{/)
assert.match(nginx, /proxy_pass http:\/\/127\.0\.0\.1:5252\/;/)
assert.match(config, /API_V1_STR: str = "\/v1"/)

console.log('api prefix tests passed')
