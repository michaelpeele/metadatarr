import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const apiUrl = new URL('../code/frontend/src/api.js', import.meta.url)
const app = readFileSync(new URL('../code/frontend/src/App.jsx', import.meta.url), 'utf8')
const setup = readFileSync(new URL('../code/frontend/src/components/ApiKeySetup.jsx', import.meta.url), 'utf8')

const store = new Map([['metadatarr_api_key', 'test-key']])
global.localStorage = {
  getItem: (key) => store.get(key) ?? null,
  setItem: (key, value) => store.set(key, value),
  removeItem: (key) => store.delete(key),
}

let calls = []
let nextResponse
global.fetch = async (url, options) => {
  calls.push({ url, options })
  return nextResponse
}

const api = await import(apiUrl.href)

nextResponse = { ok: true, status: 200, json: async () => ({ active: true }) }
assert.equal(await api.validateKey('test-key'), true)
assert.equal(calls.at(-1).url, '/api/v1/auth/keys/status')
assert.equal(calls.at(-1).options.headers.Authorization, 'Bearer test-key')

nextResponse = { ok: true, status: 200, json: async () => ({ active: false }) }
assert.equal(await api.validateKey('bad-key'), false)

let unauthorized = 0
api.setOnUnauthorized(() => { unauthorized += 1 })
nextResponse = { ok: false, status: 401 }
await assert.rejects(() => api.getKeyStatus(), /Unauthorized/)
assert.equal(store.has('metadatarr_api_key'), false)
assert.equal(unauthorized, 1)

assert.match(app, /setOnUnauthorized/)
assert.match(app, /<ApiKeySetup/)
assert.match(setup, /validateKey\(apiKey\.trim\(\)\)/)
assert.match(setup, /MetaDatarr API Key/)

console.log('key flow tests passed')
