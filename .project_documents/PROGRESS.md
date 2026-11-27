# MetaDatarr — Progress

> Implementation progress, most recent session first.

---

## Session 3 — Release prep: production asset verification (2026-11-27)

**Goal:** Promote the current frontend build to the `metadatarr` container and prove production serves it. Verification-only; no source change required.

**Branch:** `sprint/release-prep-verify-production-assets`

### Commands and observed results

1. Build frontend:
   ```
   cd code/frontend && npm run build
   ```
   → `vite v5.4.21`, `✓ 1450 modules transformed`, `✓ built in 4.78s`. Emitted:
   - `dist/index.html` (0.46 kB)
   - `dist/assets/index-CfRWDH3z.js` (189.56 kB)
   - `dist/assets/index-MAZOhmA3.css` (16.16 kB)
   - `dist/favicon.svg`

2. Tar dist into the project and stage for the injector:
   ```
   tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .
   cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar
   ```
   → `.looparr/metadatarr-dist.tar` = 215040 bytes; contents: `./index.html`, `./favicon.svg`, `./assets/index-CfRWDH3z.js`, `./assets/index-MAZOhmA3.css`.

3. Promote with the documented injector (never raw `docker compose`):
   ```
   node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js
   ```
   → Container `metadatarr` found (state: running); tar read (215040 bytes); `/var/www/html` cleaned; archive injected (HTTP 200); nginx reloaded.

4. Verify container state:
   ```
   docker inspect metadatarr --format 'status={{.State.Status}} running={{.State.Running}} health={{.State.Health.Status}}'
   ```
   → `status=running running=true health=healthy`.

5. Verify served HTML, asset names, and favicon through nginx:
   ```
   docker exec metadatarr sh -c 'curl -s http://127.0.0.1:5253/'
   docker exec metadatarr sh -c 'curl -s -o /dev/null -w "%{http_code} %{content_type}\n" http://127.0.0.1:5253/favicon.svg'
   docker exec metadatarr sh -c 'for a in assets/index-CfRWDH3z.js assets/index-MAZOhmA3.css; do curl -s -o /dev/null -w "$a %{http_code} %{content_type}\n" http://127.0.0.1:5253/$a; done'
   ```
   → Served `index.html` links `/assets/index-CfRWDH3z.js`, `/assets/index-MAZOhmA3.css`, and `/favicon.svg`.
   → `favicon.svg` HTTP 200, `image/svg+xml`.
   → `assets/index-CfRWDH3z.js` HTTP 200, `application/javascript`; `assets/index-MAZOhmA3.css` HTTP 200, `text/css`.

6. Verify served bytes match local `code/frontend/dist` (sha256):
   ```
   sha256sum code/frontend/dist/index.html code/frontend/dist/favicon.svg code/frontend/dist/assets/*
   docker exec metadatarr sh -c 'sha256sum /var/www/html/index.html /var/www/html/favicon.svg /var/www/html/assets/*'
   ```
   → Identical hashes (served == local):
   - `index.html` — `ca6199d3…52c24`
   - `favicon.svg` — `7d2d36a9…da8e8`
   - `assets/index-CfRWDH3z.js` — `a05d9096…98a10`
   - `assets/index-MAZOhmA3.css` — `15058417…3709`

7. Verify auth status through nginx (read-only; Bearer from seeded `INITIAL_API_KEY`, value redacted):
   ```
   docker exec metadatarr sh -c 'curl -s -w "\nhttp=%{http_code}\n" -H "Authorization: Bearer <seeded INITIAL_API_KEY>" http://127.0.0.1:5253/api/v1/auth/keys/status'
   ```
   → HTTP 200, body `{"active":true,"prefix":"metadatarr-test-","created_at":"2026-09-09T22:53:03.394634","last_used_at":"2026-11-27T18:15:34.951680"}`.

### Result

Production gate PASSED: container `metadatarr` healthy and running; served bundle name and bytes match current `code/frontend/dist`; favicon served (200); `/api/v1/auth/keys/status` responds 200 through nginx. No source change required.

---

## Session 2 — Backend + Docker Implementation (2026-09-08)

**Goal:** Implement complete backend API and Docker infrastructure.

### Backend Foundation (Complete ✅)

**Done:**
- [x] FastAPI application structure (`backend/app/`)
- [x] SQLAlchemy models with 6 tables:
  - `Setting` — Key-value configuration storage
  - `ApiKey` — Bearer token authentication (bcrypt hashed)
  - `CachedMetadata` — TMDB metadata cache with TTL
  - `CachedImage` — TMDB image cache with local storage
  - `ManualMatch` — Folder → TMDB ID mappings
  - `RegisteredSource` — Source roots with folder tree JSON
- [x] Async database layer with SQLite + aiosqlite
- [x] Configuration management via Pydantic Settings
- [x] Bearer token auth middleware with dependency injection
- [x] Auth service (key generation, hashing, validation, rotation, revocation)
- [x] Cache service (TTL-based expiration, cleanup)
- [x] TMDB provider (search, details, image fetching)
- [x] API v1 routes:
  - `/health` — Health check (no auth required)
  - `/v1/auth` — POST create, POST rotate, POST revoke, GET status
  - `/v1/sources` — POST register, GET list, DELETE unregister
  - `/v1/matches` — GET search, POST create, GET list, DELETE unmatch
  - `/v1/settings` — POST tmdb-key, GET tmdb-key, PUT cache-ttl, POST cleanup
  - `/v1/images` — GET proxy endpoint (created, not yet integrated)
  - `/v1/metadata` — Metadata router (created, not yet integrated)
- [x] Application lifespan management (DB init, initial key seeding)
- [x] Secure initial API key logging (plaintext shown once at startup)
- [x] CORS middleware for frontend access

**Files Created:**
```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI app + lifespan
│   ├── api/
│   │   ├── __init__.py
│   │   ├── health.py              # Health check endpoint
│   │   └── v1/
│   │       ├── __init__.py        # API router aggregation
│   │       ├── auth.py            # API key management
│   │       ├── sources.py         # Source registration
│   │       ├── matches.py         # Match workflow
│   │       ├── settings.py        # Configuration
│   │       ├── images.py          # Image proxy
│   │       └── metadata.py        # Metadata cache
│   ├── core/
│   │   ├── config.py              # Pydantic settings
│   │   ├── database.py            # SQLAlchemy async setup
│   │   └── security.py            # Bearer token middleware
│   ├── models/
│   │   └── __init__.py            # All 6 models
│   └── services/
│       ├── auth.py                # AuthService
│       └── metadata.py            # CacheService + TMDBProvider
└── requirements.txt
```

### Docker Infrastructure (Complete ✅)

**Done:**
- [x] Multi-stage Dockerfile (Node 20 frontend build + Python 3.11 backend)
- [x] Nginx configuration (dual-port: 5252 API, 5253 UI)
- [x] Docker Compose with Tailscale sidecar pattern
- [x] Tailscale Serve configuration (`tailscale-data/serve.json`)
- [x] Doctor agent container for development
- [x] Health check implementation with 30s interval
- [x] Volume configuration (`metadatarr_data`)
- [x] Environment variable templates (`.env.example`)
- [x] Documentation:
  - README.md — Quick start guide
  - DOCKER.md — Infrastructure documentation
  - .env.example — Configuration template
  - .gitignore — Exclusions
- [x] Startup script (`docker-entrypoint.sh`) for nginx + uvicorn

**Files Created:**
```
code/
├── Dockerfile                     # Multi-stage build
├── docker-compose.yml             # Services: tailscale, metadatarr, doctor
├── docker-entrypoint.sh           # Startup script
├── nginx.conf                     # Reverse proxy config
├── .env.example                   # Environment template
├── .gitignore
├── README.md                      # User guide
├── DOCKER.md                      # Infrastructure docs
├── tailscale-data/
│   └── serve.json                 # HTTPS routing config
└── doctor/
    └── Dockerfile                 # AI agent container
```

**Testing Status (2026-11-26):**
- [x] Frontend source implemented
- [ ] Focused test suite in progress under `PROMPT-develop-tests.md`
- [ ] Production asset verification pending
- [ ] Tailscale connectivity pending re-verification

---

## Session 1 — Design Phase (2026-09-21)

**Goal:** Finalize design document for MetaDatarr.

**Done:**
- [x] Created `.project_documents/` structure
- [x] Reviewed existing projects (Curatarr, Splitarr) for patterns
- [x] Reviewed Docker network topology
- [x] Drafted DESIGN.md v1 (simple proxy/cache)
- [x] Revised DESIGN.md v2 after Michael's feedback:
  - Added MetaDatarr API key system
  - Added web UI with match workflow
  - Added source folder registration
  - Added provider configuration UI
  - Added security requirement (no internet exposure)
  - Added roadmap items
- [x] Created ROADMAP.md (4 phases)
- [x] Created all 7 mandatory project documents

**Result:** Design approved, implementation authorized.

---

## Up Next (2026-11-26)

Current work follows root [plan.md](../plan.md):

1. Reconcile docs with source.
2. Fix API contract drift.
3. Build standing focused tests.
4. Verify production assets.
5. Release backlog only after sprints complete.
