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
| `METADATARR_KEY` | Yes | — | Initial admin API key (first boot) |
| `TMDB_API_KEY` | No | — | Pre-configure TMDB key (also configurable via UI) |
| `PORT` | No | `5252` | Backend API port |
| `UI_PORT` | No | `5253` | Frontend nginx port |
| `DATABASE_URL` | No | `sqlite:///./data/metadatarr.db` | SQLite path |
| `CACHE_TTL_MOVIE` | No | `2592000` | Movie cache TTL (seconds, 30 days) |
| `CACHE_TTL_TV` | No | `2592000` | TV show cache TTL (30 days) |
| `CACHE_TTL_SEASON` | No | `2592000` | Season cache TTL (30 days) |
| `CACHE_TTL_EPISODE` | No | `2592000` | Episode cache TTL (30 days) |
| `CACHE_TTL_SEARCH` | No | `2592000` | Search cache TTL (30 days) |
| `CACHE_TTL_PERSON` | No | `2592000` | Person cache TTL (30 days) |
| `CACHE_TTL_IMAGE` | No | `2592000` | Image cache TTL (30 days) |
| `IMAGE_CACHE_ENABLED` | No | `true` | Cache poster/backdrop images locally |
| `LOG_LEVEL` | No | `info` | Python log level |
| `RATE_LIMIT_PER_KEY_ENABLED` | No | `true` | Enable per-key request quotas |
| `RATE_LIMIT_PER_KEY_MAX_REQUESTS` | No | `300` | Requests per key per fixed window |
| `RATE_LIMIT_PER_KEY_WINDOW_SECONDS` | No | `60` | Per-key quota window in seconds |

TTL env rows above are design targets for future per-type configuration. Current backend
uses one cache TTL setting. UI Settings → Cache exposes cleanup only.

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
      - METADATARR_KEY=${METADATARR_KEY}
      - TMDB_API_KEY=${TMDB_API_KEY}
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

`/app/data/metadatarr.db` inside the container, mapped to `./data/` on the host.

## API Authentication

```
Authorization: Bearer <metadatarr_api_key>
```

All `/v1/*` endpoints require a valid, non-revoked API key.

Per-key quotas use fixed windows keyed by a SHA-256 digest of the active key.
Only one API key is active, so authenticated traffic shares one bucket until
rotation or revocation clears it. Counters are in-memory per process and reset
on restart.
