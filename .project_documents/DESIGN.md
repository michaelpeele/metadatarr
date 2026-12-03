# MetaDatarr — Design

> **Last updated:** 2026-11-29
> **Status:** Alpha implementation present — design remains reference; source wins on conflict.
> **API note:** Routes below are target design. Current alpha routes are in [TECHNICAL.md](TECHNICAL.md) and enforced by code.
> **Stack note:** TypeScript rows below are target design. Current alpha frontend uses JavaScript (JSX).

## 1. Vision

A self-hosted metadata proxy and library manager that sits between locally-developed
applications (Curatarr, Splitarr, future projects) and external metadata providers
(TMDB first). Every API response **including images** (posters, backdrops, stills,
logos) is cached locally so that identical requests never hit the upstream provider.

MetaDatarr also provides a web UI for:
- API key management (view, rotate)
- Provider configuration (TMDB, TVDB, OMDb, AniList)
- Poster library view with match/unmatch workflow
- Cache visibility
- TTL configuration (per content type, 30-day defaults)
- Path mappings for media folders (configurable per install)

Think of it as **a local SkyHook + mini library dashboard**.

```
                          ┌──────────────┐
                          │   TMDB API   │
                          └──────┬───────┘
                                 │ only on cache miss
                                 ▼
┌──────────┐    ┌─────────────────────────┐    ┌──────────┐
│ Curatarr │───►│      MetaDatarr         │◄───│ Splitarr │
│          │    │                         │    │          │
│ (API)    │    │  Backend (FastAPI)      │    │ (API)    │
│          │    │  + Frontend (React)     │    │          │
│          │    │  + SQLite               │    │          │
└──────────┘    └─────────────────────────┘    └──────────┘
                          ▲       ▲
                          │       │
                    browser (admin/management)
```

## 2. Problem Statement

- Multiple locally-developed apps each need metadata about movies, shows, and anime.
- Each app independently calling TMDB means redundant API calls against a single
  free-tier token, risking rate-limit exhaustion.
- Existing *arr apps use SkyHook (Sonarr's metadata cache) — but that's not
  available for custom apps.
- Manual metadata matching (poster selection, title resolution) is currently handled
  per-app with duplicated effort.
- A centralized cache + matching service eliminates duplicate calls and gives full
  control over data shape, TTLs, and match state.

## 3. Scope

**In scope (v1):**
- Four metadata provider adapters: TMDB, TVDB, OMDb, AniList.
- HTTP API that mirrors the subset of TMDB endpoints that consuming apps need.
- **Image proxying** — posters, backdrops, stills, logos cached and served locally.
- SQLite storage of raw provider responses + match state.
- **Configurable TTL per content type** (30-day defaults, adjustable in the UI).
- Cache-first request flow: check local → serve or fetch → store → return.
- **MetaDatarr API key system** for authenticating consuming apps.
- **Web UI** with:
  - API key management (view current, generate new / invalidate old)
  - Provider configuration (add/edit keys, enable/disable providers)
  - Poster view with filtering by type, source folder, match status
  - Match/unmatch workflow (poster click → candidate search → select)
  - TTL settings (per content type, with UI controls)
  - Path mappings (configure media folder paths per install)
- Docker deployment on `arr_network` (no host ports published).
- **Tailscale access** for the UI (end users adjust port via docker-compose).
- Multi-provider search across every enabled provider (`provider=all`) with merged,
  normalized candidates.

**Out of scope (v1):**
- Background refresh / proactive cache warming.
- Cross-provider field remapping beyond normalized search candidates.
- Media file management, library scanning, or playback — that's Curatarr/Splitarr's job.
- External-facing security hardening (see ROADMAP).
- Public GitHub release (see ROADMAP).

## 4. Architecture

### 4.1 Components

```
┌─────────────────────────────────────────────────┐
│                   MetaDatarr                     │
│                                                  │
│  ┌────────────────────────────────────────────┐  │
│  │             Frontend (React)               │  │
│  │  - Poster grid view                        │  │
│  │  - Match/unmatch workflow                  │  │
│  │  - Settings (API keys, provider config)    │  │
│  │  - Served by nginx in Docker               │  │
│  └──────────────────┬─────────────────────────┘  │
│                     │ API calls                   │
│  ┌──────────────────▼─────────────────────────┐  │
│  │            Backend (FastAPI)                │  │
│  │  - Search / detail / image proxy endpoints │  │
│  │  - Match state management                  │  │
│  │  - API key auth middleware                  │  │
│  │  - Admin endpoints (settings, key mgmt)    │  │
│  └──────────────────┬─────────────────────────┘  │
│                     │                             │
│  ┌──────────────────▼─────────────────────────┐  │
│  │           Cache + Match Layer              │  │
│  │  - SQLite (responses + matches + keys)     │  │
│  │  - TTL-based expiry                        │  │
│  │  - Source folder → provider mapping        │  │
│  └──────────────────┬─────────────────────────┘  │
│                     │                             │
│  ┌──────────────────▼─────────────────────────┐  │
│  │          Provider Adapters                 │  │
│  │  - TMDB, TVDB, OMDb, AniList adapters      │  │
│  │  - Enabled-provider registry + fan-out     │  │
│  └────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────┘
```

### 4.2 Request Flow — API Consumer

```
Curatarr: "Give me TMDB data for movie ID 550"

1. Curatarr sends GET /v1/movies/550 with Authorization: Bearer <metadatarr_key>
2. MetaDatarr validates API key
3. Cache lookup: provider=tmdb, content_type=movie, provider_id=550
4. HIT  → return cached JSON, X-Cache: HIT header
5. MISS → fetch https://api.themoviedb.org/3/movie/550
          → store raw JSON in cache with TTL
          → return JSON, X-Cache: MISS header
```

### 4.2.1 Image Request Flow

Images (posters, backdrops, stills, logos) follow the same cache-first pattern:

```
Consumer: "Give me TMDB poster /abc123.jpg"

1. Consumer sends GET /v1/images/tmdb/w500/abc123.jpg
2. Cache lookup: provider=tmdb, image_path=w500/abc123.jpg
3. HIT  → return cached image bytes, X-Cache: HIT header
4. MISS → fetch https://image.tmdb.org/t/p/w500/abc123.jpg
          → store image bytes in cache with TTL
          → return image bytes, X-Cache: MISS header
```

Images are cached as binary blobs alongside JSON responses. All image paths from
TMDB metadata responses (poster_path, backdrop_path, still_path, logo_path) are
rewritten to route through MetaDatarr's image proxy.

### 4.3 Match Workflow (UI)

```
User opens Poster View in browser
    │
    ├── Sees grid of posters from source folders
    ├── Filters: All / Matched / Unmatched | Type: Movie/TV/Anime | Source folder
    │
    ├── UNMATCHED poster clicked
    │   └── Modal opens:
    │       ├── Pre-filled search from shortened folder name
    │       ├── Search bar (editable)
    │       ├── Candidate results from enabled providers (merged)
    │       ├── User selects a candidate → match saved
    │       └── Modal closes, poster moves to Matched
    │
    └── MATCHED poster → "Unmatch" button
        └── Match cleared, poster moves back to Unmatched
```

### 4.4 How Consumers Discover Source Folders

Curatarr/Splitarr tell MetaDatarr about their source folders via the API:

```
POST /v1/sources
{
  "name": "Curatarr Movies",
  "app": "curatarr",
  "type": "movie",
  "path": "/media/movies",
  "items": [
    { "folder_name": "Inception (2010)", "folder_path": "/media/movies/Inception (2010)" },
    { "folder_name": "Breaking Bad (2008)", "folder_path": "/media/tv/Breaking Bad (2008)" }
  ]
}
```

MetaDatarr stores these and displays them in the poster view for matching.

**Path resolution:** MetaDatarr runs on the same server as its consumers by default,
so paths like `/media/movies/Inception (2010)` are directly resolvable when the media
volume is mounted so both sides see the same path. For installs where host and
container paths differ, the Settings → Path Mappings tab lets admins translate
them (see §8.4). End users adjust the volume mounts in docker-compose.yml to match
their media layout; full guidance goes in README.md at implementation time.

## 5. Tech Stack

| Layer | Technology | Rationale |
|-------|------------|-----------|
| Backend | Python 3.11 + FastAPI + Uvicorn | Matches Splitarr, lightweight, async |
| Frontend | React 18 + Vite + TypeScript | Matches Curatarr/Splitarr pattern |
| Styling | Tailwind CSS | Fast UI development |
| Database | SQLite + SQLAlchemy | Zero config, single file |
| HTTP Client | httpx (async) | Non-blocking upstream calls |
| Docker | Multi-stage: Node build → Python runtime + nginx | Small image, production-ready |
| Auth | HMAC-signed API keys, bcrypt-hashed storage | Secure but simple |
| Config | Environment variables + `.env` | Consistent with other projects |

## 6. API Design

### 6.1 Authentication

All `/v1/*` API endpoints (consumed by Curatarr, Splitarr, etc.) require:

```
Authorization: Bearer <metadatarr_api_key>
```

The MetaDatarr UI has its own session auth (local, not internet-exposed).

### 6.2 Search

```
GET /v1/metadata/search
  ?q=breaking+bad
  &media_type=movie|tv
  &year=2008
  &page=1
  &provider=tmdb|tvdb|omdb|anilist|all
```

`provider=all` queries every enabled provider from the `provider_enabled`
setting, returns candidates in fixed provider order, and keeps results from
single-provider failures isolated.

### 6.3 Movie Detail

```
GET /v1/movies/{provider_id}
  ?language=en-US
  &provider=tmdb
  &append_to_response=credits,images
```

### 6.4 TV Show Detail

```
GET /v1/tv/{provider_id}
  ?language=en-US
  &provider=tmdb
  &append_to_response=credits,images
```

### 6.5 TV Season / Episode

```
GET /v1/tv/{provider_id}/season/{season_number}
GET /v1/tv/{provider_id}/season/{season_number}/episode/{episode_number}
```

### 6.6 Images

```
GET /v1/images/{provider}/{size}/{path}
  e.g., GET /v1/images/tmdb/w500/abc123.jpg
```

Proxies and caches poster, backdrop, still, and logo images from the provider's
image CDN (e.g., TMDB's `image.tmdb.org`). The `{size}` parameter maps to the
provider's image size convention (`w92`, `w154`, `w185`, `w342`, `w500`, `w780`, `original`
for TMDB).

When consuming apps receive metadata with image paths (`poster_path`, `backdrop_path`,
etc.), they should rewrite those paths to route through MetaDatarr's image proxy:

```
// TMDB original:  https://image.tmdb.org/t/p/w500/abc123.jpg
// Rewritten:      http://metadatarr:5252/v1/images/tmdb/w500/abc123.jpg
```

### 6.7 Source Management

```
POST   /v1/sources              → register a source folder set
GET    /v1/sources              → list all registered sources
DELETE /v1/sources/{id}         → remove a source
```

### 6.8 Match Management

```
GET    /v1/matches              → list all matches (with filters)
POST   /v1/matches              → create a match (folder → provider ID)
DELETE /v1/matches/{id}         → remove a match (unmatch)
GET    /v1/matches/unmatched    → list unmatched items
GET    /v1/matches/search?q=... → search candidates for matching
```

### 6.9 Admin — API Key Management

```
GET    /admin/api-keys          → list active keys (masked)
POST   /admin/api-keys          → generate new key (invalidates old)
DELETE /admin/api-keys/{id}     → revoke a key
```

### 6.10 Admin — Provider Configuration

```
GET    /admin/providers         → list configured providers + status
POST   /admin/providers         → add/update provider config (API key, etc.)
DELETE /admin/providers/{id}    → remove a provider
GET    /admin/providers/{id}/test → test provider connectivity
```

### 6.11 Cache Management

```
GET    /v1/cache/stats          → entry counts, hit/miss ratios, DB size
POST   /v1/cache/purge          → clear all cached entries
POST   /v1/cache/purge/{type}   → clear cache for specific content type
```

### 6.12 Health

```
GET /v1/health                  → provider connectivity, cache DB size, uptime
```

## 7. Database Schema

### 7.1 Provider Responses

```sql
cached_responses (
    id              INTEGER PRIMARY KEY,
    provider        TEXT NOT NULL,           -- "tmdb"
    content_type    TEXT NOT NULL,           -- "movie", "tv", "tv/season", "tv/episode"
    provider_id     INTEGER NOT NULL,
    endpoint_key    TEXT NOT NULL,           -- normalized query params hash
    language        TEXT DEFAULT 'en-US',
    response_json   TEXT NOT NULL,
    response_size   INTEGER,
    fetched_at      DATETIME NOT NULL,
    expires_at      DATETIME NOT NULL,
    UNIQUE(provider, content_type, provider_id, endpoint_key, language)
)
```

### 7.2 Search Cache

```sql
cached_searches (
    id              INTEGER PRIMARY KEY,
    provider        TEXT NOT NULL,
    query           TEXT NOT NULL,
    search_type     TEXT NOT NULL,
    language        TEXT DEFAULT 'en-US',
    page            INTEGER DEFAULT 1,
    results_json    TEXT NOT NULL,
    total_results   INTEGER,
    total_pages     INTEGER,
    fetched_at      DATETIME NOT NULL,
    expires_at      DATETIME NOT NULL,
    UNIQUE(provider, query, search_type, language, page)
)
```

### 7.2.1 Image Cache

```sql
cached_images (
    id              INTEGER PRIMARY KEY,
    provider        TEXT NOT NULL,           -- "tmdb"
    image_path      TEXT NOT NULL,           -- "w500/abc123.jpg" (size + path)
    content_type    TEXT NOT NULL,           -- "image/jpeg", "image/png"
    image_bytes     BLOB NOT NULL,
    size_bytes      INTEGER NOT NULL,
    fetched_at      DATETIME NOT NULL,
    expires_at      DATETIME NOT NULL,
    UNIQUE(provider, image_path)
)
```

Poster/backdrop/still/logo images are cached as binary blobs. Image TTL defaults to
30 days and is configurable in the UI.

### 7.3 Source Folders

```sql
sources (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,           -- "Curatarr Movies"
    app             TEXT NOT NULL,           -- "curatarr", "splitarr"
    content_type    TEXT NOT NULL,           -- "movie", "tv"
    path            TEXT NOT NULL,           -- "/media/movies"
    created_at      DATETIME NOT NULL
)

source_items (
    id              INTEGER PRIMARY KEY,
    source_id       INTEGER NOT NULL REFERENCES sources(id),
    folder_name     TEXT NOT NULL,           -- "Inception (2010)"
    folder_path     TEXT NOT NULL,           -- "/media/movies/Inception (2010)"
    created_at      DATETIME NOT NULL,
    UNIQUE(source_id, folder_path)
)
```

### 7.4 Matches

```sql
matches (
    id              INTEGER PRIMARY KEY,
    source_item_id  INTEGER NOT NULL REFERENCES source_items(id),
    provider        TEXT NOT NULL,           -- "tmdb"
    provider_id     INTEGER NOT NULL,        -- TMDB ID
    content_type    TEXT NOT NULL,           -- "movie", "tv"
    matched_at      DATETIME NOT NULL,
    UNIQUE(source_item_id, provider)
)
```

### 7.5 API Keys

```sql
api_keys (
    id              INTEGER PRIMARY KEY,
    key_hash        TEXT NOT NULL UNIQUE,     -- bcrypt hash of the key
    key_prefix      TEXT NOT NULL,            -- first 8 chars for identification
    name            TEXT,                     -- optional label
    created_at      DATETIME NOT NULL,
    expires_at      DATETIME,                -- NULL = no expiry
    revoked_at      DATETIME                 -- NULL = active
)
```

### 7.6 Provider Configuration

```sql
providers (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,     -- "tmdb", "tvdb", etc.
    display_name    TEXT NOT NULL,            -- "The Movie Database"
    config_json     TEXT NOT NULL,            -- encrypted API key + settings
    enabled         BOOLEAN DEFAULT 1,
    created_at      DATETIME NOT NULL,
    updated_at      DATETIME NOT NULL
)
```

### 7.7 Request Log

One row per handled request, written by `RequestLogMiddleware` for stats. The
path is stored without its query string; raw API keys and secrets are never
persisted.

```sql
request_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    method          TEXT NOT NULL,          -- e.g. GET, POST
    path            TEXT NOT NULL,          -- path only, no query string
    status_code     INTEGER NOT NULL,
    latency_ms      INTEGER,
    api_key_id      INTEGER REFERENCES api_keys(id),
    client_host     TEXT,
    created_at      DATETIME NOT NULL
)
```

Indexed on `created_at` for retention sweeps.

#### 7.7.1 Retention / rotation

- **Age-based:** rows older than `REQUEST_LOG_RETENTION_DAYS` are deleted.
- **Count-based:** the oldest rows beyond `REQUEST_LOG_MAX_ROWS` are deleted.
- Deletes run in bounded batches (`REQUEST_LOG_BATCH_SIZE`) with a commit per
  batch and a hard iteration cap, so one sweep never holds a long SQLite write
  lock.
- Sweeps run once at startup and then every
  `REQUEST_LOG_SWEEP_INTERVAL_MINUTES`, off the request path.
- Logging is fail-open: a logging failure never turns a request into a 500.
- `REQUEST_LOG_ENABLED=false` disables both recording and retention.

### 7.7.1 Settings (UI-overridable values)

```sql
settings (
    key             TEXT PRIMARY KEY,        -- e.g. "ttl_movie", "ttl_tv", "ttl_image",
                                             -- "path_mapping:/media/movies", etc.
    value           TEXT NOT NULL,
    updated_at      DATETIME NOT NULL
)
```

Stores UI-driven overrides:
- **TTL overrides** per content type (seed from env vars on first boot, then UI-editable)
- **Path mappings** (host path ↔ container path translations configured in the UI)
- Future: any other admin-configurable value without a schema migration

### 7.8 TTL Defaults

| Content Type | Default TTL |
|-------------|-------------|
| Movie detail | 30 days |
| TV show detail | 30 days |
| TV season detail | 30 days |
| TV episode detail | 30 days |
| Search results | 30 days |
| Person | 30 days |
| Images | 30 days |

All TTLs are configurable in the UI Settings page under the Cache tab.

## 8. Frontend — Pages

### 8.1 Poster View (Main Page)

The primary view. Grid of posters from registered source folders.

**Top bar:**
- Search bar (filter visible posters)
- Filter dropdowns:
  - Status: All | Matched | Unmatched
  - Type: All | Movie | TV | Anime
  - Source: All | (registered source folder names)

**Poster grid:**
- Each poster shows the folder's image (or TMDB poster if matched)
- Matched posters: green indicator, title overlay, "Unmatch" button
- Unmatched posters: red/gray indicator, folder name, click to match
- Click unmatched → opens Match Modal

**Footer:** cache stats summary (entries, hit rate)

### 8.2 Match Modal

Opened when clicking an unmatched poster.

```
┌─────────────────────────────────────────┐
│  Match: "Inception (2010)"              │
│                                         │
│  ┌─────────────────────────────────┐    │
│  │  Search: [inception         ]   │    │
│  └─────────────────────────────────┘    │
│                                         │
│  ┌──────────┐ ┌──────────┐ ┌────────┐  │
│  │ Poster 1 │ │ Poster 2 │ │Poster 3│  │
│  │ Inception│ │ Inception│ │Incep.  │  │
│  │ 2010     │ │ 2024     │ │Short   │  │
│  │ [Select] │ │ [Select] │ │[Select]│  │
│  └──────────┘ └──────────┘ └────────┘  │
│                                         │
│         [ Skip ]  [ Cancel ]            │
└─────────────────────────────────────────┘
```

- Pre-populated search from folder name (stripped of year, cleaned up)
- Editable search bar for manual override
- Results from every enabled provider (merged, deduped, ordered)
- "Select" saves the match
- "Skip" closes without matching
- "Cancel" closes modal

### 8.3 Settings Page

**Tabs:**
1. **API Keys** — view masked active key, generate new (warns: old key invalidated), revoke
2. **Providers** — add/edit keys, test connection, enable/disable
3. **Cache** — view stats, purge by type or all, **edit TTL per content type**
4. **Sources** — view registered source folders, remove sources
5. **Path Mappings** — translate host paths ↔ container paths so source folders
   resolve on this install

### 8.4 Health / Status Page (optional, can be in Settings)

- Provider connectivity status
- Cache DB size and entry counts
- Request log summary
- Uptime

## 9. Security Design

### 9.1 Internal-Only Binding

MetaDatarr binds to `0.0.0.0:5252` (API) and `0.0.0.0:5253` (UI) inside the container.
The Docker network configuration ensures API consumers reach it on `arr_network`.

**UI access** is via Tailscale — MetaDatarr joins the `tailscale` network (same as
LibreChat) so it's reachable over Tailscale without exposing host ports.

```yaml
# docker-compose.yml (default — Tailscale access)
services:
  metadatarr:
    networks:
      - arr_network     # for API consumers (Curatarr, Splitarr)
      - tailscale       # for UI access over Tailscale
```

End users who don't use Tailscale can instead expose the UI port directly by
modifying docker-compose.yml:

```yaml
    ports:
      - "5253:5253"   # expose UI on host
```

Full guidance (Tailscale setup, alternative port exposure, path mappings) will be
documented in the README.md when the project reaches implementation.

### 9.2 API Key System

- Consumer apps authenticate with `Authorization: Bearer <key>`.
- Keys are stored as bcrypt hashes — plaintext never persisted.
- Only **one active key** at a time — generating a new key invalidates the old.
- Key prefix (first 8 chars) stored for identification in logs/stats.

### 9.3 UI Session Auth

- Simple local session (cookie-based or token-based).
- No internet exposure = no need for complex auth.
- Roadmap item: harden for eventual GitHub release.

### 9.4 Provider API Keys

- Stored in SQLite `providers.config_json` column.
- In v1: stored as plaintext (local only). Roadmap: encrypt at rest.
- Never returned in full via API — only masked representation shown in UI.

## 10. Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `INITIAL_API_KEY` | — | Canonical initial admin API key (first boot). `METADATARR_INITIAL_API_KEY` is a deprecated deploy alias; TMDB also uses this value as an env fallback. |
| `PROJECT_NAME` | `MetaDatarr` | Application name |
| `API_V1_STR` | `/v1` | API route prefix |
| `DATABASE_URL` | `sqlite+aiosqlite:////data/metadatarr.db` | SQLite path |
| `IMAGE_CACHE_DIR` | `/data/image_cache` | Image cache directory (always enabled) |
| `CORS_ALLOWED_ORIGINS` | explicit localhost/Tailscale list | Comma-separated CORS allow-list, no wildcard |
| `PLEX_TOKEN_ENCRYPTION_KEY` | — | Fernet key for encrypted Plex tokens |
| `PROVIDER_KEY_ENCRYPTION_KEY` | — | Fernet key for encrypted provider keys |
| `TVDB_API_KEY` | — | Optional TVDB key (also configurable via UI) |
| `TVDB_PIN` | — | Optional TVDB PIN (also configurable via UI) |
| `OMDB_API_KEY` | — | Optional OMDb key (also configurable via UI) |
| `ANILIST_API_KEY` | — | Optional AniList token (also configurable via UI) |
| `DEFAULT_ENABLED_PROVIDERS` | `tmdb,tvdb,omdb,anilist` | Providers enabled by default |
| `CACHE_REFRESH_ENABLED` | `true` | Enable background metadata cache refresh |
| `CACHE_REFRESH_THRESHOLD` | `3` | Accesses before an entry is refreshed |
| `CACHE_REFRESH_WINDOW_MINUTES` | `1440` | Look-back window |
| `CACHE_REFRESH_LEAD_MINUTES` | `60` | Refresh lead time; must not exceed the window |
| `CACHE_REFRESH_INTERVAL_MINUTES` | `15` | Scheduler interval |
| `CACHE_REFRESH_MAX_ENTRIES` | `25` | Maximum entries refreshed per cycle |
| `CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES` | `60` | Retry cooldown after a failed refresh |
| `RATE_LIMIT_ENABLED` | `true` | Enable per-client rate limiting |
| `RATE_LIMIT_MAX_REQUESTS` | `600` | Requests per client per window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Rate-limit window in seconds |
| `RATE_LIMIT_EXEMPT_PATHS` | `/health,/docs,/redoc,/openapi.json` | Paths exempt from rate limiting |
| `RATE_LIMIT_TRUST_PROXY` | `false` | Trust forwarded client headers |
| `REQUEST_LOG_ENABLED` | `true` | Record one request-log row per request |
| `REQUEST_LOG_RETENTION_DAYS` | `30` | Delete request-log rows older than this |
| `REQUEST_LOG_MAX_ROWS` | `100000` | Trim request-log rows beyond this count |
| `REQUEST_LOG_SWEEP_INTERVAL_MINUTES` | `60` | Retention sweep interval |
| `REQUEST_LOG_BATCH_SIZE` | `1000` | Rows deleted per retention batch |
| `RATE_LIMIT_PER_KEY_ENABLED` | `true` | Enable per-key request quotas |
| `RATE_LIMIT_PER_KEY_MAX_REQUESTS` | `300` | Requests per key per fixed window |
| `RATE_LIMIT_PER_KEY_WINDOW_SECONDS` | `60` | Per-key quota window in seconds |

The cache lifetime is a database setting exposed in the UI Settings page (Cache tab),
not a per-type TTL environment variable. The `CACHE_REFRESH_*` names above control
background refresh only. nginx listeners are fixed at `5252` and `5253`; `WEB_PORT`
maps the Tailscale sidecar's HTTP port on the host.

Copy `code/.env.example` to a local, ignored `code/.env` and replace placeholders
there. Real keys never belong in tracked files, docs, or image layers.

## 11. Project Structure

```
MetaDatarr/
├── code/
│   ├── backend/
│   │   ├── main.py               # FastAPI app entry
│   │   ├── config.py             # Settings from env
│   │   ├── database.py           # SQLAlchemy setup + models
│   │   ├── cache.py              # Cache layer logic
│   │   ├── auth.py               # API key + session auth
│   │   ├── providers/
│   │   │   ├── base.py           # Abstract provider adapter
│   │   │   └── tmdb.py           # TMDB adapter
│   │   ├── routers/
│   │   │   ├── search.py         # Search endpoints
│   │   │   ├── movies.py         # Movie detail
│   │   │   ├── tv.py             # TV / season / episode
│   │   │   ├── images.py         # Image proxy
│   │   │   ├── sources.py        # Source folder management
│   │   │   ├── matches.py        # Match/unmatch workflow
│   │   │   ├── cache.py          # Cache management
│   │   │   ├── health.py         # Health + stats
│   │   │   └── admin/            # Admin-only routes
│   │   │       ├── api_keys.py   # API key CRUD
│   │   │       ├── providers.py  # Provider config
│   │   │       └── settings.py   # General settings
│   │   └── models.py             # SQLAlchemy ORM models
│   └── frontend/
│       ├── src/
│       │   ├── App.tsx
│       │   ├── main.tsx
│       │   ├── pages/
│       │   │   ├── PosterView.tsx     # Main poster grid
│       │   │   └── Settings.tsx       # Settings tabs
│       │   ├── components/
│       │   │   ├── PosterCard.tsx     # Individual poster
│       │   │   ├── MatchModal.tsx     # Match/unmatch modal
│       │   │   ├── FilterBar.tsx      # Type/status/source filters
│       │   │   ├── ApiKeysTab.tsx     # API key management
│       │   │   ├── ProvidersTab.tsx   # Provider config
│       │   │   ├── CacheTab.tsx       # Cache stats/purge
│       │   │   └── SourcesTab.tsx     # Source folder list
│       │   ├── api/                  # API client functions
│       │   └── types/               # TypeScript interfaces
│       ├── index.html
│       ├── package.json
│       ├── vite.config.ts
│       └── tailwind.config.js
├── docker-compose.yml
├── Dockerfile                      # Multi-stage: Node → Python + nginx
├── .env.example
├── nginx.conf                      # Serves frontend, proxies /api to backend
└── .project_documents/
```

## 12. Docker Deployment

```yaml
services:
  metadatarr:
    build: .
    container_name: metadatarr
    networks:
      - arr_network
      - tailscale
    environment:
      - INITIAL_API_KEY=${METADATARR_INITIAL_API_KEY:-}  # deprecated host alias
    volumes:
      - ./data:/app/data
      - /media:/media:ro              # path mappings — adjust to match your layout
    restart: unless-stopped

networks:
  arr_network:
    external: true
  tailscale:
    external: true
```

**Port exposure:** None published to host by default. Access UI over Tailscale.

**Path mappings:** The media volume mount is where MetaDatarr can resolve paths
from consuming apps (e.g., Curatarr sends `/media/movies/Inception (2010)` —
MetaDatarr needs to see the same path). End users adjust this volume mount
to match their media layout. Full guidance in README.md.

### Dockerfile (multi-stage)

```
Stage 1: Node 20-alpine → build frontend (Vite)
Stage 2: Python 3.11-slim → backend + nginx serves frontend build
```

nginx serves the React build on port 5253 and proxies `/api/*` to the FastAPI
backend on an internal port.

## 13. How Curatarr/Splitarr Would Consume It

### API consumer integration

```csharp
// Curatarr MetadataProvider.cs — swap TMDB calls for MetaDatarr
var response = await httpClient.GetAsync(
    $"http://metadatarr:5252/v1/search?query={query}&type=movie");
// No API key needed if on arr_network with trusted access,
// or pass MetaDatarr's API key if you want auth
```

### Source registration

Curatarr/Splitarr register their library folders on startup or scan:

```
POST http://metadatarr:5252/v1/sources
Authorization: Bearer <metadatarr_key>
{
  "name": "Curatarr Movies",
  "app": "curatarr",
  "content_type": "movie",
  "path": "/media/movies",
  "items": [...]
}
```

This populates the poster view in MetaDatarr's UI for matching.

## 14. Future Extensibility

- **Provider adapters:** Add another provider by implementing `BaseProvider`,
  adding it to the registry order, and exposing its key in Settings.
- **Multi-provider search (delivered):** `provider=all` queries every enabled
  provider once, normalizes and dedupes candidates, and isolates failures.
- **Background refresh:** Periodic task to refresh expiring entries (v2).
- **Bulk import:** Pre-cache metadata for an entire library in one pass (v2).
- **Encrypted provider keys:** Encrypt API keys at rest (v2).
- **External auth hardening:** Rate limiting, CORS lockdown, HTTPS (v2 — for GitHub release).
- **User accounts:** Multi-user support if shared externally (v3).

## 15. Key Decisions

| Decision | Rationale |
|----------|-----------|
| **FastAPI + Python** | Matches Splitarr, lightweight, async-native |
| **React + Vite + Tailwind** | Matches Curatarr/Splitarr frontend pattern |
| **SQLite** | Zero config, single file, sufficient for metadata cache |
| **Lazy caching only (v1)** | Simplicity — entry refreshes on next request after TTL |
| **TMDB response shape preserved** | Minimizes changes in consuming apps |
| **One active API key at a time** | Simple rotation — generate new, old dies |
| **No ports published to host** | Security — internal network only, access via Tailscale |
| **Source folders registered by consumers** | MetaDatarr doesn't scan — consumers push their library structure |
| **Match state stored server-side** | Centralized — all apps share match knowledge |
| **Port 5252 (API) / 5253 (UI)** | No conflicts with existing services |
