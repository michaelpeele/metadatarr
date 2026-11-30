# MetaDatarr — Technical Reference

> Stack, configuration, and deployment details.

## Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.11, FastAPI, Uvicorn |
| Frontend | React 18, Vite, JavaScript (JSX), Tailwind CSS |
| Database | SQLite 3, SQLAlchemy ORM |
| HTTP client | httpx (async) |
| Auth | bcrypt (API key hashing) |
| Container | Docker multi-stage: Node 20-alpine (build) → Python 3.11-slim + nginx (runtime) |
| Network | `arr_network` (Docker bridge) |

## Ports

| Port | Purpose | Exposed to host? |
|------|---------|-------------------|
| 5252 | Backend API (FastAPI) | No (arr_network only) |
| 5253 | Frontend (nginx) | No by default — accessed via Tailscale; end users can publish via docker-compose |

Browser calls use `/api/v1/*`. nginx at `code/nginx.conf:58-59` proxies `/api/*` to
`http://127.0.0.1:5252/` and rewrites `/api/v1/*` to backend `/v1/*`. API consumers on
`arr_network` call `http://metadatarr:5252/v1/*`.

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PROJECT_NAME` | No | `MetaDatarr` | Application name |
| `API_V1_STR` | No | `/v1` | API route prefix |
| `DATABASE_URL` | No | `sqlite+aiosqlite:////data/metadatarr.db` | SQLite path |
| `IMAGE_CACHE_DIR` | No | `/data/image_cache` | Image cache directory (always enabled) |
| `INITIAL_API_KEY` | No | — | Canonical name for the initial API key seeded on first boot. `METADATARR_INITIAL_API_KEY` is a deprecated deploy alias of this name; TMDB also uses it as an env fallback. |
| `CORS_ALLOWED_ORIGINS` | No | explicit localhost/Tailscale list | Comma-separated CORS allow-list, no wildcard |
| `PLEX_TOKEN_ENCRYPTION_KEY` | No | — | Fernet key for encrypted Plex tokens |
| `PROVIDER_KEY_ENCRYPTION_KEY` | No | — | Fernet key for encrypted provider keys |
| `TVDB_API_KEY` | No | — | TVDB key (also configurable via UI) |
| `TVDB_PIN` | No | — | TVDB PIN (also configurable via UI) |
| `OMDB_API_KEY` | No | — | OMDb key (also configurable via UI) |
| `ANILIST_API_KEY` | No | — | AniList token (also configurable via UI) |
| `DEFAULT_ENABLED_PROVIDERS` | No | `tmdb,tvdb,omdb,anilist` | Providers enabled by default |
| `CACHE_REFRESH_ENABLED` | No | `true` | Enable background metadata cache refresh |
| `CACHE_REFRESH_THRESHOLD` | No | `3` | Accesses before an entry is refreshed |
| `CACHE_REFRESH_WINDOW_MINUTES` | No | `1440` | Look-back window |
| `CACHE_REFRESH_LEAD_MINUTES` | No | `60` | Refresh lead time; must not exceed the window |
| `CACHE_REFRESH_INTERVAL_MINUTES` | No | `15` | Scheduler interval |
| `CACHE_REFRESH_MAX_ENTRIES` | No | `25` | Maximum entries refreshed per cycle |
| `CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES` | No | `60` | Retry cooldown after a failed refresh |
| `REQUEST_LOG_ENABLED` | No | `true` | Record one request-log row per request |
| `REQUEST_LOG_RETENTION_DAYS` | No | `30` | Delete request-log rows older than this |
| `REQUEST_LOG_MAX_ROWS` | No | `100000` | Trim request-log rows beyond this count |
| `REQUEST_LOG_SWEEP_INTERVAL_MINUTES` | No | `60` | Retention sweep interval |
| `REQUEST_LOG_BATCH_SIZE` | No | `1000` | Rows deleted per retention batch |
| `RATE_LIMIT_ENABLED` | No | `true` | Enable per-client rate limiting |
| `RATE_LIMIT_MAX_REQUESTS` | No | `600` | Requests per client per window |
| `RATE_LIMIT_WINDOW_SECONDS` | No | `60` | Rate-limit window in seconds |
| `RATE_LIMIT_EXEMPT_PATHS` | No | `/health,/docs,/redoc,/openapi.json` | Paths exempt from rate limiting |
| `RATE_LIMIT_TRUST_PROXY` | No | `false` | Trust forwarded client headers |
| `RATE_LIMIT_PER_KEY_ENABLED` | No | `true` | Enable per-key request quotas |
| `RATE_LIMIT_PER_KEY_MAX_REQUESTS` | No | `300` | Requests per key per fixed window |
| `RATE_LIMIT_PER_KEY_WINDOW_SECONDS` | No | `60` | Per-key quota window in seconds |

There are no per-type TTL variables. The cache lifetime is one setting in the
database (`cache_ttl_days`, exposed in UI Settings → Cache); the `CACHE_REFRESH_*`
names above control background refresh only. nginx listeners are fixed at `5252`
and `5253`; `WEB_PORT` maps the Tailscale sidecar's HTTP port on the host.

## Docker

### docker-compose.yml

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

No `ports:` by default — internal/ tailscale only.

### Access

- **API consumers** (Curatarr, Splitarr): `http://metadatarr:5252` on `arr_network`
- **Browser (UI):** over Tailscale (no host port). End users who don't use Tailscale
  can publish `5253:5253` under `ports:` in their docker-compose.yml.
- **Path mappings:** volume mounts must match paths consumers register (e.g.,
  `/media/movies`). UI path translation is deferred; see [ROADMAP.md](ROADMAP.md).

## Database Location

`/data/db/metadatarr.db` inside the container, in the named `metadatarr_data` volume.

## API Authentication

```
Authorization: Bearer <metadatarr_api_key>
```

All `/v1/*` endpoints require a valid, non-revoked API key.

Per-key quotas use fixed windows keyed by a SHA-256 digest of the active key.
Only one API key is active, so authenticated traffic shares one bucket until
rotation or revocation clears it. Counters are in-memory per process and reset
on restart.
