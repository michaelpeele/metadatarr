# MetaDatarr — Pending Tests

> Test plan and known gaps. Updated as implementation progresses.

## Current Status

**Standing suite implemented.** Static/offline scripts, backend pytest suites, and frontend Vitest/jsdom suites now run from the root `npm test` chain. Backend runtime tests use a temp SQLite database and stub the TMDB provider; frontend tests stub `fetch` and `localStorage`. No test uses live secrets, live network, or production writes. Covered gaps are ticked below. Gaps that need missing product behavior or broader endpoint parameterization are explicitly moved to `sprint:release-prep`. Docker checks are out of scope for `sprint:tests` and also move to `sprint:release-prep`.

---

## Planned Test Areas

### API Endpoints
- [x] Search: returns results from TMDB on cache miss (stubbed provider, offline)
- [x] Search: returns cached results on cache hit (X-Cache Miss then Hit, no repeat provider call; `test_metadata_search_miss_and_hit_with_stub`).
- [x] Movie detail: full response returned and cached (stubbed provider, offline)
- [x] TV show / season / episode: full responses returned and cached through TV detail payload fields. Dedicated season/episode routes or fields are not present in the current API.
- [x] Image proxy: returns image with correct content-type (pre-seeded cache file, no network)
- [x] Webhooks: authenticated CRUD/test routes, 401 without key, masked + Fernet-encrypted signing secrets, SSRF rejection and private-target opt-in, test-send delivery id/status (`test_runtime_webhooks.py`)
- [x] All endpoints: reject requests without valid API key (401). Every route carrying `get_current_api_key` is discovered from the app and exercised in `test_runtime_auth_coverage.py`.
- [x] All endpoints: reject requests with revoked API key (401). Revoked-key test in `test_runtime_auth_coverage.py` exercises every protected route.

### Cache
- [x] TTL expiry: entry becomes stale after configured TTL
- [x] Cache hit count increments correctly (`hit_count` on cached metadata/images/searches, global hit/miss counters, `GET /v1/settings/cache/stats`; `test_cache_stats_reports_hit_count_increment`).
- [x] Purge: clears all entries (service/model layer; no purge API endpoint exists)
- [x] Purge by type: clears only specified content type (service/model layer; no purge API endpoint exists)
- [x] Cache writes emit one `cache.updated` delivery per active subscription from lazy fetch, bulk import, and background refresh; reads emit none; disabled default creates no rows or network calls

### Auth
- [x] Generate new API key: old key invalidated
- [x] Revoked key cannot authenticate
- [x] Provider API key masked in API responses

### Match Workflow
- [x] Register source folder: items appear in poster view
- [x] Unmatched poster: click opens match modal with candidates
- [x] Select candidate: match saved, poster moves to Matched
- [x] Unmatch: match cleared, poster moves to Unmatched
- [x] Duplicate match prevention

### UI
- [x] Poster view: filters work (All/Matched/Unmatched, type, source)
- [x] Settings: API key view/generate/revoke works
- [x] Settings: Webhook Notifications card lists subscriptions with masked secrets, creates, tests, deletes, and saves webhook settings separately from the main settings payload (`webhooks.test.jsx`)
- [x] Settings: provider key save + test connection (`POST /v1/settings/providers/{provider}/test`, Test Connection button; backend + `settings.test.jsx`).
- [x] Settings: cache stats display and purge works (`GET /v1/settings/cache/stats`, `POST /v1/settings/cache/purge`, stats grid + Purge Cache button; backend + `settings.test.jsx`).
- [x] Mobile view (320px–576px):
  - Posters reflow into 1–2 columns based on screen width (responsive class assertions)
  - Tap targets enlarged for touch (`px-4 py-2` nav controls)
  - [x] Collapsible navigation/hamburger menu with icons instead of text (`Open menu` toggle below `sm`, mobile nav panel; `responsive.test.jsx`).
- [x] Tablet/iPad view (768px–1024px):
  - Posters grid adapts to 2–4 columns based on screen width (responsive class assertions)
  - Match modal fits viewport without horizontal scroll (`max-w-4xl max-h-[90vh]`)
  - Font sizes remain legible (`text-sm` announcement)

### Docker
Runtime contract: `scripts/test-docker-runtime.js` (`test:docker-runtime`, skips only when the Docker daemon is unavailable).
- [x] Container builds successfully (multi-stage; `docker build` from `code/`) 
- [x] Container starts and connects to arr_network (external `arr_network`, `metadatarr` alias; helper container resolves `http://metadatarr:5253`)
- [x] No ports published to host (app container `HostConfig.PortBindings` empty and `docker port` maps nothing; only the Tailscale sidecar publishes host ports)
- [x] Frontend accessible via internal network (helper on `arr_network` fetches `/` and `/api/health` through nginx on `5253`)

---

## Test Scripts

Standing rule: [PROMPT-develop-tests.md](PROMPT-develop-tests.md).

- `scripts/test-<concern>.js` — focused root-level tests for contracts, assets, and workflows.
- `code/backend/tests/test_<concern>.py` — focused backend tests.
- `code/frontend/tests/<concern>.test.jsx` — focused frontend DOM tests.
- Root `package.json` `test` script chains every focused script.
- `test:<concern>` scripts run one concern without the full chain.

Deferred design-only checks stay in [DESIGN.md](DESIGN.md) and [ROADMAP.md](ROADMAP.md): per-type TTL and path mappings.
