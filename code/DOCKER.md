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
- **Ports:** 5252 (API), 5253 (UI)
- **Network:** Shares network stack with Tailscale sidecar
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

## Quick Start

1. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env and add your TS_AUTHKEY
   ```

2. **Build and start:**
   ```bash
   docker compose up -d --build
   ```

3. **Get initial API key:**
   ```bash
   docker logs metadatarr 2>&1 | grep "Initial API key"
   ```

4. **Access UI:**
   - Via Tailscale: `https://metadatarr.tail0307d.ts.net`
   - Local (if WEB_PORT mapped): `http://localhost:5253`

## Environment Variables

### Required
- `TS_AUTHKEY` — Tailscale auth key from Admin Console

### Optional
- `WEB_PORT` — Local HTTP port mapping (default: 5253)
- `TS_CERT_DOMAIN` — Override auto-detected Tailscale domain
- `METADATARR_INITIAL_API_KEY` — Pre-seed API key (generated if omitted)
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
- **TMDB integration:** Configurable API key, images cached locally

## Next Steps

1. ✅ Backend implementation complete
2. 🔄 Frontend implementation (Step 2)
3. ⏳ Build and test deployment (Step 3)
4. ⏳ Screenshot UI for review (Step 4)
5. ⏳ Production deployment (Step 5)
