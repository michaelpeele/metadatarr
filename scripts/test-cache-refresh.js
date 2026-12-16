// Static contract for background cache refresh of frequently-accessed entries.
// Keeps the router, settings, model, scheduler, and test-chain wiring aligned.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (relative) => readFileSync(new URL(relative, import.meta.url), 'utf8')

const service = read('../code/backend/app/services/cache_refresh.py')
const router = read('../code/backend/app/api/v1/cache_refresh.py')
const apiInit = read('../code/backend/app/api/v1/__init__.py')
const metadataApi = read('../code/backend/app/api/v1/metadata.py')
const settingsApi = read('../code/backend/app/api/v1/settings.py')
const config = read('../code/backend/app/core/config.py')
const models = read('../code/backend/app/models/__init__.py')
const metadataService = read('../code/backend/app/services/metadata.py')
const main = read('../code/backend/app/main.py')
const packageJson = JSON.parse(read('../package.json'))

// Router and guard keys are separate from bulk import.
assert.match(apiInit, /include_router\(cache_refresh\.router, prefix="\/cache-refresh"/)
assert.match(router, /@router\.get\("\/status", response_model=CacheRefreshStatusResponse\)/)
assert.match(router, /@router\.post\(\s*"\/start"/)
assert.match(router, /status\.HTTP_202_ACCEPTED/)
assert.match(router, /status\.HTTP_409_CONFLICT/)
assert.match(service, /RUNNING_KEY = "cache_refresh_running"/)
assert.match(service, /STATUS_KEY = "cache_refresh_status"/)
assert.doesNotMatch(service, /bulk_import_status/)
assert.match(service, /import_service\.RUNNING_KEY/)
assert.doesNotMatch(router, /bulk_import_running/)

// Config fields are env-backed, bounded, and cross-validated.
for (const field of [
  'CACHE_REFRESH_ENABLED', 'CACHE_REFRESH_THRESHOLD', 'CACHE_REFRESH_WINDOW_MINUTES',
  'CACHE_REFRESH_LEAD_MINUTES', 'CACHE_REFRESH_INTERVAL_MINUTES',
  'CACHE_REFRESH_MAX_ENTRIES', 'CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES',
]) {
  assert.match(config, new RegExp(`${field}:`))
}
assert.match(config, /ge=2, le=1000/)
assert.match(config, /ge=1, le=500/)
assert.match(config, /LEAD_MINUTES > self\.CACHE_REFRESH_WINDOW_MINUTES/)
assert.match(config, /extra="ignore"/)

// Settings expose all seven fields with validation and persist via helpers.
for (const field of [
  'cache_refresh_enabled', 'cache_refresh_threshold', 'cache_refresh_window_minutes',
  'cache_refresh_lead_minutes', 'cache_refresh_interval_minutes',
  'cache_refresh_max_entries', 'cache_refresh_failure_cooldown_minutes',
]) {
  assert.ok(settingsApi.includes(field), `settings.py must expose ${field}`)
}
assert.match(settingsApi, /get_cache_refresh_config/)
assert.match(settingsApi, /set_cache_refresh_config/)
assert.match(settingsApi, /HTTP_422_UNPROCESSABLE_ENTITY/)
assert.match(settingsApi, /def mask_api_key/)

// New table only; existing metadata rows are untouched.
assert.match(models, /class CachedMetadataAccess\(Base\)/)
assert.match(models, /__tablename__ = "cached_metadata_access"/)
assert.match(models, /UniqueConstraint\(/)
assert.match(models, /access_count = Column\(Integer/)
assert.match(models, /window_started_at = Column\(DateTime/)
assert.match(models, /last_accessed_at = Column\(DateTime/)
assert.match(models, /last_refresh_attempt_at = Column\(DateTime, nullable=True\)/)
assert.match(models, /last_refreshed_at = Column\(DateTime, nullable=True\)/)

// Access tracking is limited to the two successful metadata paths.
assert.match(metadataApi, /await cache\.record_metadata_access\(media_type, tmdb_id, identity\)/)
assert.equal((metadataApi.match(/await cache\.record_metadata_access/g) || []).length, 3)
const searchBlock = metadataApi.slice(
  metadataApi.indexOf('async def search_media('),
  metadataApi.indexOf('@router.get("/{tmdb_id}"'),
)
assert.doesNotMatch(searchBlock, /record_metadata_access/)

assert.match(metadataService, /async def record_metadata_access\(/)
assert.match(metadataService, /access\.access_count \+= 1/)
assert.match(metadataService, /access\.access_count = 1/)
assert.match(metadataService, /delete\(CachedMetadataAccess\)/)
assert.match(metadataService, /search_result = await self\.db\.execute\(\s*delete\(CachedSearch\)/)
assert.match(metadataService, /metadata_result\.rowcount\s*\+ image_result\.rowcount\s*\+ search_result\.rowcount/)
assert.match(metadataService, /async def get_cached_search\(/)
assert.match(metadataService, /async def set_cached_search\(/)
assert.match(metadataService, /async def purge_all\(/)
assert.match(metadataService, /async def get_stats\(/)
assert.match(metadataService, /cached\.hit_count = \(cached\.hit_count or 0\) \+ 1/)

// Selection, refresh, and stampede protection.
assert.match(service, /async def select_refresh_candidates\(\s*db: AsyncSession, config: Dict\[str, Any\]/)
assert.match(service, /\.join\(\s*CachedMetadataAccess,\s*and_\(/)
assert.match(service, /async def run_refresh_cycle\(\s*job_id: str, providers: ProviderMap/)
assert.match(service, /CacheService\(db\)\.set_cached_metadata\(/)
assert.match(service, /details\["images"\] = images/)
assert.match(service, /details\["provider"\] = provider/)
assert.match(service, /asyncio\.Semaphore\(MAX_CONCURRENCY\)/)
assert.match(service, /asyncio\.Lock\(\)/)
assert.match(service, /await _clear_running_flag\(\)/)
assert.match(service, /except asyncio\.CancelledError/)
assert.doesNotMatch(service, /status\["last_error"\] = f"\{type\(exc\).__name__\}: \{exc\}"/)

// Scheduler starts after DB init, is deferred during bulk import, and stops
// before engine disposal.
assert.match(service, /async def build_provider_map\(\)/)
assert.match(service, /def start_scheduler\(/)
assert.match(service, /async def stop_scheduler\(/)
assert.match(service, /phase="deferred"/)
const mainStart = main.indexOf('start_scheduler(app)')
const mainStop = main.indexOf('await stop_scheduler(app)')
const mainDispose = main.indexOf('await engine.dispose()')
assert.ok(mainStart > 0 && mainStop > mainStart && mainDispose > mainStop)

// Focused script is registered in the root chain after the backend layer.
assert.equal(packageJson.scripts['test:cache-refresh'], 'node scripts/test-cache-refresh.js')
const chain = packageJson.scripts.test
const focused = chain.indexOf('npm run test:cache-refresh')
assert.ok(focused > chain.indexOf('python3 -m pytest code/backend/tests -v'))
assert.ok(focused < chain.indexOf('npm --prefix code/frontend test'))

console.log('cache refresh contract tests passed')
