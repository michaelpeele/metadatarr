import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const apiUrl = new URL('../code/frontend/src/api.js', import.meta.url)
const poster = readFileSync(new URL('../code/frontend/src/components/PosterGrid.jsx', import.meta.url), 'utf8')
const indexCss = readFileSync(new URL('../code/frontend/src/index.css', import.meta.url), 'utf8')
const matchesPage = readFileSync(new URL('../code/frontend/src/pages/MatchesPage.jsx', import.meta.url), 'utf8')
const sourcesRoutes = readFileSync(new URL('../code/backend/app/api/v1/sources.py', import.meta.url), 'utf8')
const matchesRoutes = readFileSync(new URL('../code/backend/app/api/v1/matches.py', import.meta.url), 'utf8')

global.localStorage = {
  getItem: () => 'test-key',
  setItem: () => {},
  removeItem: () => {},
}

let calls = []
global.fetch = async (url, options) => {
  calls.push({ url, options })
  return { ok: true, status: 200, json: async () => ({ items: [], total_items: 0 }) }
}

const api = await import(apiUrl.href)

await api.getSourceItems(5, 'tv', 'unmatched')
assert.equal(calls.at(-1).url, '/api/v1/sources/5/items?media_type=tv&filter=unmatched')
assert.equal(calls.at(-1).options.headers.Authorization, 'Bearer test-key')

await api.deleteMatch(9)
assert.equal(calls.at(-1).options.method, 'DELETE')
assert.equal(calls.at(-1).url, '/api/v1/matches/9')

await api.unmatchByFolder(5, 'movie', '/mnt/media')
assert.equal(calls.at(-1).options.method, 'POST')
assert.match(calls.at(-1).url, /\/api\/v1\/matches\/unmatch\?/)
assert.match(calls.at(-1).url, /source_id=5/)
assert.match(calls.at(-1).url, /media_type=movie/)
assert.match(calls.at(-1).url, /local_folder_path=%2Fmnt%2Fmedia/)

assert.match(poster, /import \{[^}]*getSourceItems[^}]*\}/)
assert.match(poster, /import \{[^}]*deleteMatch[^}]*\}/)
assert.match(poster, /import \{[^}]*unmatchByFolder[^}]*\}/)
assert.match(poster, /getSourceItems\(sourceId, mediaType, filter\)/)
assert.match(poster, /deleteMatch\(item\.match_id\)/)
assert.doesNotMatch(poster, /setItems\(\[\]\)/)
assert.match(poster, /No Matched Items/)
assert.match(poster, /No Unmatched Items/)
assert.match(matchesPage, /useState\('all'\)/)
assert.match(matchesPage, /Matched/)
assert.match(matchesPage, /Unmatched/)
assert.match(sourcesRoutes, /@router\.get\("\/\{source_id\}\/items"/)
assert.match(matchesRoutes, /@router\.delete\("\/\{match_id\}"/)
assert.match(matchesRoutes, /@router\.post\("\/unmatch"/)

assert.match(poster, /poster-actions/)
assert.match(indexCss, /@media \(hover: none\)/)
assert.match(indexCss, /\.poster-actions\s*\{[^}]*opacity:\s*1/)
assert.match(poster, /min-h-\[44px\]/)
assert.match(poster, /min-w-\[44px\]/)

assert.match(indexCss, /@media\s*\(max-width:\s*767px\)/)
assert.match(
  indexCss,
  /@media\s*\(max-width:\s*767px\)\s*\{[\s\S]*?button\s*,\s*select\s*,\s*input\s*\{[^}]*min-height:\s*44px/,
)
assert.match(indexCss, /\.filter-chip\s*,\s*\.refresh-icon-button\s*\{[^}]*min-width:\s*44px/)
assert.match(matchesPage, /filter-chip/)
assert.match(matchesPage, /refresh-icon-button/)
assert.match(matchesPage, /min-h-\[44px\]/)
assert.match(matchesPage, /min-w-\[44px\]/)
assert.match(matchesPage, /md:min-h-0/)
assert.match(matchesPage, /md:min-w-0/)

console.log('poster grid tests passed')
