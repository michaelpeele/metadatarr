# MetaDatarr Docker Infrastructure

This directory contains the complete Docker setup for MetaDatarr.

## Structure

```
code/
├── backend/                    # FastAPI backend
│   ├── app/
│   │   ├── api/               # API routes
│   │   │   ├── health.py      # Health check endpoint
│   │   │   └── v1/            # Version 1 API
│   │   │       ├── auth.py    # API key management
│   │   │       ├── sources.py # Source registration
│   │   │       ├── matches.py # Match workflow
│   │   │       └── settings.py # Configuration
│   │   ├── core/              # Core infrastructure
│   │   │   ├── config.py      # Settings management
│   │   │   ├── database.py    # SQLAlchemy async setup
│   │   │   └── security.py    # Bearer token auth
│   │   ├── models/            # SQLAlchemy models
│   │   │   └── __init__.py    # All 6 tables
│   │   ├── services/          # Business logic
│   │   │   ├── auth.py        # Key generation/validation
│   │   │   └── metadata.py    # Cache + TMDB provider
│   │   └── main.py            # FastAPI app + lifespan
│   └── requirements.txt
├── frontend/                   # React UI (to be implemented)
├── tailscale-serve.example.json # Repo-tracked Tailscale HTTPS template
├── tailscale-data/
│   └── serve.json             # Tailscale HTTPS config
├── doctor/
│   └── Dockerfile             # AI agent container
├── docker-compose.yml         # Production compose file
├── Dockerfile                 # Multi-stage build
├── docker-entrypoint.sh       # Service startup script
├── nginx.conf                 # Reverse proxy config
├── .env.example               # Environment template
├── .gitignore
└── README.md
```

## Services

### metadatarr (main container)
- **Ports:** 5252 (API), 5253 (UI) — internal only, no host ports published
- **Network:** Shares the Tailscale sidecar network stack, which joins the external `arr_network` with the `metadatarr` alias for Curatarr/Splitarr (`http://metadatarr:5252`, UI `http://metadatarr:5253`)
- **Volumes:** `/data` (database + image cache)
- **Components:**
  - nginx (frontend server + API reverse proxy)
  - uvicorn (FastAPI backend on 127.0.0.1:8000)

### tailscale (sidecar)
- **Ports:** 80 (HTTP), 443 (HTTPS)
- **Purpose:** WireGuard VPN + HTTPS termination
- **Config:** `tailscale-data/serve.json` routes 443 → 5253

### doctor (optional, profile: doctor)
- **Purpose:** AI agent with Docker + codebase access
- **Usage:** `COMPOSE_PROFILES=doctor docker compose up -d`

## Runtime hardening

The `metadatarr` container runs nginx and uvicorn as uid/gid `10001:10001`.
The image uses a read-only rootfs, so Python writes nothing to the image layer.
Only these paths are writable:

- `/data` — named `metadatarr_data` volume for the SQLite database and image cache.
- `/tmp` — `size=64m,mode=1777,uid=10001,gid=10001` tmpfs.
- `/var/cache/nginx` — `size=64m,mode=700,uid=10001,gid=10001` tmpfs for nginx temp files.

nginx writes access and error logs to stdout/stderr. Its pid and temp files stay in tmpfs.
The Tailscale sidecar and optional `doctor` profile keep their existing privileges.
No app ports published: `5252` and `5253` stay inside the container network; the app is reachable internally on `arr_network` as `http://metadatarr:5252` and `http://metadatarr:5253`, and only the sidecar publishes host ports.

For existing installs, migrate volume ownership before starting the hardened image:

```bash
docker run --rm -v metadatarr_data:/data alpine:3.20 sh -c 'chown -R 10001:10001 /data && chmod -R u+rwX /data'
```

## Quick Start

1. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env and add your TS_AUTHKEY
   ```

2. **Build and start:**
   ```bash
   docker network create arr_network 2>/dev/null || true
   docker compose up -d --build
   ```

3. **Get initial API key:**
   ```bash
   docker logs metadatarr 2>&1 | grep "Initial API key"
   ```

4. **Access UI:**
   - Via Tailscale: `https://metadatarr.tail0307d.ts.net`
   - Local (if WEB_PORT mapped): `http://localhost:5253`

## HTTPS Setup

Tailscale is the supported HTTPS terminator and reverse proxy for MetaDatarr.
The sidecar terminates TLS on `443` and proxies requests to nginx on
`127.0.0.1:5253`. nginx stays HTTP-only on `5252` and `5253`, and the local HTTP
flow and `5252` healthcheck stay unchanged. No new host ports are published.

1. Set an absolute `TS_DATA_DIR` in `.env` before starting the stack.
2. Copy the repo-tracked template to the runtime config:

   ```bash
   cp code/tailscale-serve.example.json "${TS_DATA_DIR}/serve.json"
   ```

3. Access the UI at `https://metadatarr.tail0307d.ts.net`.
4. Keep `CORS_ALLOWED_ORIGINS=https://metadatarr.tail0307d.ts.net,http://localhost:5253,http://127.0.0.1:5253`.
   Local `http://localhost:5253` still works.

Tailscale manages certificates under `${TS_DATA_DIR}/certs`. Never commit those
certificates or `code/tailscale-data/`; both are runtime-only.

The template serves HTTPS to the tailnet only: it deliberately contains no
`AllowFunnel` entry, so the UI is never published to the internet. Enabling
Funnel is a separate, explicit decision (`tailscale funnel --bg --https=443 5253`)
and should be paired with the login credential above.

Verify HTTPS:

```bash
curl -k -i https://metadatarr.tail0307d.ts.net/api/v1/auth/keys/status
docker exec ts-metadatarr tailscale serve status
```

## Environment Variables

`code/.env.example` is the tracked, placeholder-only template. Copy it to the
local, ignored `code/.env`; real keys must never be committed or baked into an
image. Deploy-only names (such as `TS_DATA_DIR`, `TS_STATE_DIR`, `TS_EXTRA_ARGS`,
and `TS_SERVE_CONFIG`) are listed there alongside all backend `Settings` names.

### Required
- `TS_AUTHKEY` — Tailscale auth key from Admin Console

### Optional
- `WEB_PORT` — Local HTTP port mapping (default: 5253)
- `TS_CERT_DOMAIN` — Override auto-detected Tailscale domain
- `INITIAL_API_KEY` — canonical name for the API key pre-seeded on first boot (generated if omitted)
- `AUTH_DISABLED` — set `true` to disable the API-key gate entirely (UI skips the key screen, all `/api/v1/*` requests are unauthenticated). Default `false`; only use it on a private tailnet.
- `ADMIN_USERNAME` / `ADMIN_PASSWORD_HASH` — enable the browser UI login (signed `HttpOnly` session cookie). Generate the hash with `python3 scripts/hash-ui-password.py`; unset means the UI asks for an API key instead
- `SESSION_SECRET` — signs session cookies; use a long random value (falls back to `PROVIDER_KEY_ENCRYPTION_KEY` when unset)
- `SESSION_TTL_DAYS` — session lifetime in days (default: `30`, refreshed on each UI load)
- `LOGIN_MAX_ATTEMPTS` / `LOGIN_LOCKOUT_WINDOW_SECONDS` — lock a client IP out of `/api/v1/auth/login` after N attempts in the window (defaults `5` / `900`), returning `429` with `Retry-After`. Tailscale proxies every browser from one address, so on this deployment it behaves as a single global lockout
- `METADATARR_INITIAL_API_KEY` — **deprecated** deploy alias of `INITIAL_API_KEY`, still accepted by compose and the start scripts
- `DATABASE_URL` — defaults to `sqlite+aiosqlite:////data/metadatarr.db`
- `IMAGE_CACHE_DIR` — defaults to `/data/image_cache`
- `PLEX_TOKEN_ENCRYPTION_KEY` / `PROVIDER_KEY_ENCRYPTION_KEY` — Fernet keys for encrypted secrets
- `MEDIA_ROOT` — host media library bind-mounted read-only at `/media` (default: `/mnt/data`); a source's `base_path` is a container path such as `/media/movies`
- `TVDB_API_KEY`, `TVDB_PIN`, `OMDB_API_KEY`, `ANILIST_API_KEY` — env fallbacks for provider credentials (TMDB uses `INITIAL_API_KEY`)
- `CORS_ALLOWED_ORIGINS` — explicit comma-separated allow-list, no wildcard
- `CACHE_REFRESH_*`, `REQUEST_LOG_*`, `RATE_LIMIT_*` — see the template for all supported names and defaults
- `RATE_LIMIT_PER_KEY_ENABLED` — Enable per-key request quotas (default: `true`)
- `RATE_LIMIT_PER_KEY_MAX_REQUESTS` — Requests per key per window (default: `300`)
- `RATE_LIMIT_PER_KEY_WINDOW_SECONDS` — Per-key quota window in seconds (default: `60`)
- `CODEBASE_ROOT` — Mount path for doctor profile (default: `./`)
- `DOCKER_GID` — Docker socket group ID for doctor (default: 0)

## Development

### Enable doctor agent
```bash
COMPOSE_PROFILES=doctor docker compose up -d
```

### View logs
```bash
docker compose logs -f metadatarr
docker compose logs -f tailscale
```

### Rebuild after code changes
```bash
docker compose up -d --build metadatarr
```

### Shell access
```bash
docker exec -it metadatarr bash
docker exec -it metadatarr-doctor bash
```

## API Endpoints

All `/api/v1/*` routes require `Authorization: Bearer <api_key>` header.

### Health Check (no auth)
- `GET /health` — Service health status

### Authentication
- `POST /api/v1/auth` — Generate new API key
- `POST /api/v1/auth/rotate` — Rotate current key
- `POST /api/v1/auth/revoke` — Revoke current key
- `GET /api/v1/auth/status` — Get key status

### Sources
- `POST /api/v1/sources` — Register source root + folder tree
- `GET /api/v1/sources` — List all registered sources
- `DELETE /api/v1/sources/{id}` — Unregister source

### Matches
- `GET /api/v1/matches/search?query=...&year=...` — Search TMDB
- `POST /api/v1/matches` — Create manual match
- `GET /api/v1/matches` — List all matches
- `DELETE /api/v1/matches/{folder_path}` — Remove match

### Settings
- `POST /api/v1/settings/tmdb-key` — Set TMDB API key
- `GET /api/v1/settings/tmdb-key` — Get masked TMDB key status
- `PUT /api/v1/settings/cache-ttl` — Update cache TTL
- `POST /api/v1/settings/cleanup` — Trigger cache cleanup

## Architecture Notes

- **Single container deployment:** Frontend (nginx) + backend (uvicorn) in one image
- **No published ports:** All access via Tailscale network
- **SQLite persistence:** Database + images stored in `metadatarr_data` volume
- **Bearer token auth:** Only 1 active API key allowed at a time
- **Per-key quotas:** In-memory fixed-window counters for the active key; reset on restart
- **TMDB integration:** Configurable API key, images cached locally

## Next Steps

1. ✅ Backend implementation complete
2. 🔄 Frontend implementation (Step 2)
3. ⏳ Build and test deployment (Step 3)
4. ⏳ Screenshot UI for review (Step 4)
5. ⏳ Production deployment (Step 5)
