import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const apiUrl = new URL('../code/frontend/src/api.js', import.meta.url)
const sourcesRoutes = readFileSync(new URL('../code/backend/app/api/v1/sources.py', import.meta.url), 'utf8')
const matchesRoutes = readFileSync(new URL('../code/backend/app/api/v1/matches.py', import.meta.url), 'utf8')
const settingsRoutes = readFileSync(new URL('../code/backend/app/api/v1/settings.py', import.meta.url), 'utf8')

global.localStorage = {
  getItem: () => 'test-key',
  setItem: () => {},
  removeItem: () => {},
}

let calls = []
global.fetch = async (url, options) => {
  calls.push({ url, options })
  return { ok: true, status: 200, json: async () => ({ ok: true }) }
}

const api = await import(apiUrl.href)

await api.createSource({ name: 'Movies', app: 'radarr', type: 'movie', path: '/movies', items: [] })
assert.equal(calls.at(-1).options.method, 'POST')
assert.equal(calls.at(-1).url, '/api/v1/sources')
assert.equal(JSON.parse(calls.at(-1).options.body).name, 'Movies')

await api.listSources()
assert.equal(calls.at(-1).url, '/api/v1/sources')

await api.getSource(7)
assert.equal(calls.at(-1).url, '/api/v1/sources/7')

await api.updateSource(7, { name: 'Movies 4K' })
assert.equal(calls.at(-1).options.method, 'PATCH')
assert.equal(calls.at(-1).url, '/api/v1/sources/7')

await api.deleteSource(7)
assert.equal(calls.at(-1).options.method, 'DELETE')
assert.equal(calls.at(-1).url, '/api/v1/sources/7')

await api.createMatch({ source_id: 7, local_folder_path: '/movies/A' })
assert.equal(calls.at(-1).options.method, 'POST')
assert.equal(calls.at(-1).url, '/api/v1/matches')

await api.listMatches(7, 'movie')
assert.equal(calls.at(-1).url, '/api/v1/matches?source_id=7&media_type=movie')

await api.searchMatches('batman', 'movie', 2022)
assert.equal(calls.at(-1).url, '/api/v1/matches/search?q=batman&media_type=movie&year=2022')

await api.deleteMatch(3)
assert.equal(calls.at(-1).options.method, 'DELETE')
assert.equal(calls.at(-1).url, '/api/v1/matches/3')

await api.cleanupCache()
assert.equal(calls.at(-1).options.method, 'POST')
assert.equal(calls.at(-1).url, '/api/v1/settings/cache/cleanup')

assert.match(sourcesRoutes, /@router\.post\(""/)
assert.match(sourcesRoutes, /@router\.get\(""/)
assert.match(sourcesRoutes, /@router\.get\("\/\{source_id\}"/)
assert.match(sourcesRoutes, /@router\.patch\("\/\{source_id\}"/)
assert.match(sourcesRoutes, /@router\.delete\("\/\{source_id\}"/)
assert.match(matchesRoutes, /@router\.get\("\/search"/)
assert.match(matchesRoutes, /@router\.get\(""/)
assert.match(matchesRoutes, /@router\.post\(""/)
assert.match(matchesRoutes, /@router\.delete\("\/\{match_id\}"/)
assert.match(settingsRoutes, /@router\.post\("\/cache\/cleanup"/)

console.log('workflow tests passed')
