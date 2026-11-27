import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const apiUrl = new URL('../code/frontend/src/api.js', import.meta.url)
const settingsSource = readFileSync(new URL('../code/backend/app/api/v1/settings.py', import.meta.url), 'utf8')
const sourcesSource = readFileSync(new URL('../code/backend/app/api/v1/sources.py', import.meta.url), 'utf8')

global.localStorage = {
  getItem: () => 'test-key',
  setItem: () => {},
  removeItem: () => {},
}

const calls = []
global.fetch = async (url, options) => {
  calls.push({ url, options })
  return { ok: true, status: 200, json: async () => ({}) }
}

const api = await import(apiUrl.href)
await api.updateSettings({ cache_ttl_days: 30 })
await api.updateSource(7, { name: 'Movies' })

assert.equal(calls.length, 2)
assert.equal(calls[0].url, '/api/v1/settings')
assert.equal(calls[0].options.method, 'PATCH')
assert.equal(JSON.parse(calls[0].options.body).cache_ttl_days, 30)
assert.equal(calls[1].url, '/api/v1/sources/7')
assert.equal(calls[1].options.method, 'PATCH')
assert.match(settingsSource, /@router\.patch\(""/)
assert.match(sourcesSource, /@router\.patch\("\/\{source_id\}"/)

console.log('settings contract tests passed')
