// Route coverage: every frontend API helper must map to an implemented backend route.
// Reads source text from api.js and the backend routers, then verifies each helper
// behaviorally (stubbed fetch) for method, path, query parameters, and request body,
// and statically for backend decorator alignment.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (relative) => readFileSync(new URL(relative, import.meta.url), 'utf8')
const apiUrl = new URL('../code/frontend/src/api.js', import.meta.url)
const apiSource = read('../code/frontend/src/api.js')

const backendDir = '../code/backend/app/api/v1/'
const backendFiles = {
  auth: read(`${backendDir}auth.py`),
  sources: read(`${backendDir}sources.py`),
  matches: read(`${backendDir}matches.py`),
  settings: read(`${backendDir}settings.py`),
  import: read(`${backendDir}import.py`),
}
const routerInit = read(`${backendDir}__init__.py`)

// --- Static: every helper must exist in api.js source text ---
const HELPERS = [
  'createApiKey', 'getKeyStatus', 'revokeApiKey', 'rotateApiKey', 'validateKey',
  'listSources', 'getSource', 'createSource', 'updateSource', 'deleteSource',
  'getSourceFolders',
  'searchMatches', 'listMatches', 'getSourceItems', 'createMatch', 'deleteMatch',
  'unmatchByFolder', 'getSettings', 'updateSettings', 'cleanupCache',
  'startBulkImport', 'getBulkImportStatus',
]
for (const name of HELPERS) {
  assert.ok(
    new RegExp(`(?:export const|async) ${name}\\b`).test(apiSource),
    `api.js must define helper ${name}`
  )
}
assert.match(apiSource, /export const validateKey/, 'validateKey must be exported from api.js')

// --- Static: backend router prefixes and decorators ---
const prefixes = {}
for (const m of routerInit.matchAll(/include_router\((\w+)\.router,\s*prefix="([^"]+)"/g)) {
  prefixes[m[1].replace(/_router$/, '')] = m[2]
}
assert.equal(prefixes.auth, '/auth')
assert.equal(prefixes.sources, '/sources')
assert.equal(prefixes.matches, '/matches')
assert.equal(prefixes.settings, '/settings')
assert.equal(prefixes.import, '/import')

const parseDecorators = (source) => {
  const out = []
  for (const m of source.matchAll(/@router\.(get|post|patch|delete)\("([^"]*)"[^)]*\)/g)) {
    out.push({ method: m[1].toUpperCase(), path: m[2], index: m.index })
  }
  return out
}
const decorators = Object.fromEntries(
  Object.entries(backendFiles).map(([name, src]) => [name, parseDecorators(src)])
)

const handlerBlock = (source, decorator) => {
  const all = parseDecorators(source)
  const pos = all.findIndex((d) => d.index === decorator.index)
  const start = decorator.index
  const end = pos + 1 < all.length ? all[pos + 1].index : source.length
  return source.slice(start, end)
}

const modelBlock = (source, modelName) => {
  const start = source.indexOf(`class ${modelName}`)
  assert.ok(start !== -1, `backend must define model ${modelName}`)
  const rest = source.slice(start)
  const next = rest.slice(1).search(/\nclass |@router\./)
  return next === -1 ? rest : rest.slice(0, next + 1)
}

const modelFields = (source, modelName, seen = new Set()) => {
  assert.ok(!seen.has(modelName), `circular model inheritance involving ${modelName}`)
  seen.add(modelName)
  const block = modelBlock(source, modelName)
  const fields = [...block.matchAll(/^\s{4}(\w+)\s*:/gm)].map((m) => m[1])
  const baseMatch = block.match(/^class \w+\(([^)]*)\)/)
  if (baseMatch) {
    for (const base of baseMatch[1].split(',').map((s) => s.trim())) {
      if (base && base !== 'BaseModel' && /^\w+$/.test(base)) {
        fields.push(...modelFields(source, base, seen))
      }
    }
  }
  return fields
}

const matchPath = (backendPath, actualPath) => {
  const bp = backendPath.split('/').filter(Boolean)
  const ap = actualPath.split('/').filter(Boolean)
  if (bp.length !== ap.length) return false
  return bp.every((seg, i) =>
    seg.startsWith('{') ? ap[i].length > 0 : seg === ap[i]
  )
}

const findDecorator = (file, method, path) => {
  const hit = decorators[file].find((d) => d.method === method && d.path === path)
  assert.ok(hit, `${file}.py must implement ${method} "${path}"`)
  return hit
}

const assertQueryParams = (file, decorator, params) => {
  const block = handlerBlock(backendFiles[file], decorator)
  for (const param of params) {
    assert.match(
      block,
      new RegExp(`\\b${param}\\b[^=\\n]*=\\s*Query\\(`),
      `${file}.py ${decorator.method} ${decorator.path} must accept query param "${param}" via Query()`
    )
  }
}

// --- Behavioral: stub fetch/localStorage and call every helper ---
const store = new Map([['metadatarr_api_key', 'test-key']])
global.localStorage = {
  getItem: (key) => store.get(key) ?? null,
  setItem: (key, value) => store.set(key, value),
  removeItem: (key) => store.delete(key),
}

const calls = []
global.fetch = async (url, options = {}) => {
  calls.push({ url, options })
  return { ok: true, status: 200, json: async () => ({}) }
}

const api = await import(apiUrl.href)

const callExpectations = [
  { helper: 'createApiKey', args: [], method: 'POST', path: '/auth/keys', file: 'auth', decorator: '/keys', query: [], body: null },
  { helper: 'getKeyStatus', args: [], method: 'GET', path: '/auth/keys/status', file: 'auth', decorator: '/keys/status', query: [], body: null },
  { helper: 'revokeApiKey', args: [], method: 'DELETE', path: '/auth/keys', file: 'auth', decorator: '/keys', query: [], body: null },
  { helper: 'rotateApiKey', args: [], method: 'POST', path: '/auth/keys/rotate', file: 'auth', decorator: '/keys/rotate', query: [], body: null },
  { helper: 'listSources', args: [], method: 'GET', path: '/sources', file: 'sources', decorator: '', query: [], body: null },
  { helper: 'getSource', args: [12], method: 'GET', path: '/sources/12', file: 'sources', decorator: '/{source_id}', query: [], body: null },
  {
    helper: 'createSource', args: [{ name: 'Movies', source_type: 'manual', base_path: '/mnt/movies' }],
    method: 'POST', path: '/sources', file: 'sources', decorator: '', query: [],
    body: { model: 'SourceCreate', fields: ['name', 'source_type', 'base_path', 'host_path'] },
  },
  {
    helper: 'updateSource', args: [12, { name: 'Movies 4K', is_active: false }],
    method: 'PATCH', path: '/sources/12', file: 'sources', decorator: '/{source_id}', query: [],
    body: { model: 'SourceUpdate', fields: ['name', 'base_path', 'host_path', 'is_active'] },
  },
  { helper: 'deleteSource', args: [12], method: 'DELETE', path: '/sources/12', file: 'sources', decorator: '/{source_id}', query: [], body: null },
  {
    helper: 'getSourceFolders', args: [12, 'TV/Season 1'],
    method: 'GET', path: '/sources/12/folders', file: 'sources', decorator: '/{source_id}/folders',
    query: ['path'], body: null,
  },
  {
    helper: 'searchMatches', args: ['matrix', 'movie', 1999],
    method: 'GET', path: '/matches/search', file: 'matches', decorator: '/search',
    query: ['q', 'media_type', 'year'], body: null,
  },
  {
    helper: 'listMatches', args: [12, 'movie'],
    method: 'GET', path: '/matches', file: 'matches', decorator: '',
    query: ['source_id', 'media_type'], body: null,
  },
  {
    helper: 'getSourceItems', args: [12, 'movie', 'unmatched'],
    method: 'GET', path: '/sources/12/items', file: 'sources', decorator: '/{source_id}/items',
    query: ['media_type', 'filter'], body: null,
  },
  {
    helper: 'createMatch',
    args: [{ source_id: 12, media_type: 'movie', local_title: 'The Matrix', local_year: 1999, local_folder_path: 'The Matrix (1999)', tmdb_id: 603 }],
    method: 'POST', path: '/matches', file: 'matches', decorator: '', query: [],
    body: { model: 'MatchCreate', fields: ['source_id', 'media_type', 'local_title', 'local_year', 'local_folder_path', 'tmdb_id'] },
  },
  { helper: 'deleteMatch', args: [9], method: 'DELETE', path: '/matches/9', file: 'matches', decorator: '/{match_id}', query: [], body: null },
  {
    helper: 'unmatchByFolder', args: [12, 'movie', '/mnt/movies/The Matrix (1999)'],
    method: 'POST', path: '/matches/unmatch', file: 'matches', decorator: '/unmatch',
    query: ['source_id', 'media_type', 'local_folder_path'], body: null,
  },
  { helper: 'getSettings', args: [], method: 'GET', path: '/settings', file: 'settings', decorator: '', query: [], body: null },
  {
    helper: 'updateSettings', args: [{ cache_ttl_days: 30 }],
    method: 'PATCH', path: '/settings', file: 'settings', decorator: '', query: [],
    body: { model: 'SettingsUpdate', fields: ['tmdb_api_key', 'cache_ttl_days', 'image_cache_enabled'] },
  },
  { helper: 'cleanupCache', args: [], method: 'POST', path: '/settings/cache/cleanup', file: 'settings', decorator: '/cache/cleanup', query: [], body: null },
  { helper: 'startBulkImport', args: [], method: 'POST', path: '/import/start', file: 'import', decorator: '/start', query: [], body: null },
  { helper: 'getBulkImportStatus', args: [], method: 'GET', path: '/import/status', file: 'import', decorator: '/status', query: [], body: null },
]

for (const exp of callExpectations) {
  const before = calls.length
  await api[exp.helper](...exp.args)
  const call = calls.at(-1)
  assert.equal(calls.length, before + 1, `${exp.helper} must issue exactly one fetch`)

  const method = call.options.method || 'GET'
  assert.equal(method, exp.method, `${exp.helper} must send ${exp.method}`)

  const url = new URL(call.url, 'http://browser.local')
  assert.match(
    url.pathname,
    new RegExp(`^/api/v1${exp.path.replace(/([()])/g, '\\$1')}$`),
    `${exp.helper} must call ${exp.path}, got ${url.pathname}`
  )

  // Backend decorator alignment: an implemented route must match method and shape.
  const dec = findDecorator(exp.file, exp.method, exp.decorator)
  const backendPath = prefixes[exp.file] + dec.path
  assert.ok(
    matchPath(backendPath, url.pathname.replace(/^\/api\/v1/, '')),
    `${exp.helper} URL ${url.pathname} must align with backend ${exp.method} ${backendPath}`
  )

  const sentQuery = [...url.searchParams.keys()]
  assert.deepEqual(
    [...sentQuery].sort(),
    [...exp.query].sort(),
    `${exp.helper} must send exactly query params ${exp.query.join(', ')}, got ${sentQuery.join(', ')}`
  )
  if (exp.query.length > 0) {
    assertQueryParams(exp.file, dec, exp.query)
  }

  if (exp.body) {
    assert.ok(call.options.body, `${exp.helper} must send a request body`)
    const sent = JSON.parse(call.options.body)
    const fields = modelFields(backendFiles[exp.file], exp.body.model)
    for (const key of Object.keys(sent)) {
      assert.ok(
        exp.body.fields.includes(key),
        `${exp.helper} body key "${key}" must be an accepted ${exp.body.model} field`
      )
    }
    for (const field of exp.body.fields) {
      assert.ok(
        fields.includes(field),
        `${exp.body.model} in ${exp.file}.py must accept field "${field}"`
      )
    }
  } else {
    assert.equal(
      call.options.body, undefined,
      `${exp.helper} must not send a request body`
    )
  }
}

// --- validateKey: Bearer header and active === true requirement ---
let vcall = null
global.fetch = async (url, options) => {
  vcall = { url, options }
  return { ok: true, status: 200, json: async () => ({ active: true }) }
}
assert.equal(await api.validateKey('key-abc'), true)
assert.equal(vcall.options.method || 'GET', 'GET')
assert.equal(new URL(vcall.url, 'http://browser.local').pathname, '/api/v1/auth/keys/status')
assert.equal(vcall.options.headers.Authorization, 'Bearer key-abc')

global.fetch = async (url, options) => {
  vcall = { url, options }
  return { ok: true, status: 200, json: async () => ({ active: false }) }
}
assert.equal(await api.validateKey('key-abc'), false, 'validateKey must require data.active === true')
assert.match(apiSource, /data\.active === true/)

// --- apiFetch: 401 clears stored key and fires the unauthorized callback ---
store.set('metadatarr_api_key', 'doomed-key')
let unauthorizedCount = 0
api.setOnUnauthorized(() => { unauthorizedCount += 1 })
global.fetch = async () => ({ ok: false, status: 401 })
await assert.rejects(() => api.getKeyStatus(), /Unauthorized/)
assert.equal(store.has('metadatarr_api_key'), false, 'apiFetch must clear metadatarr_api_key on 401')
assert.equal(unauthorizedCount, 1, 'apiFetch must call the unauthorized callback on 401')

// --- 204 handling for delete routes ---
findDecorator('auth', 'DELETE', '/keys')
findDecorator('sources', 'DELETE', '/{source_id}')
findDecorator('matches', 'DELETE', '/{match_id}')
findDecorator('matches', 'POST', '/unmatch')
for (const [file, dec] of [
  ['auth', findDecorator('auth', 'DELETE', '/keys')],
  ['sources', findDecorator('sources', 'DELETE', '/{source_id}')],
  ['matches', findDecorator('matches', 'DELETE', '/{match_id}')],
  ['matches', findDecorator('matches', 'POST', '/unmatch')],
]) {
  assert.match(
    backendFiles[file].slice(dec.index, dec.index + 200),
    /HTTP_204_NO_CONTENT/,
    `${file}.py ${dec.method} ${dec.path} must return 204`
  )
}

// --- Settings GET masks tmdb_api_key ---
assert.match(backendFiles.settings, /def mask_api_key/)
assert.match(backendFiles.settings, /tmdb_api_key=mask_api_key/)

console.log(`route coverage tests passed (${HELPERS.length} helpers, ${calls.length} live calls)`)
