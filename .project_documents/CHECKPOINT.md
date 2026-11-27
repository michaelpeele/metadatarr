# MetaDatarr — Checkpoint

> Latest session context for quick resumption.

**Last session:** 2026-11-26 — Plan scaffold and alpha reconciliation
**Status:** Steps 1-3 complete; steps 4-8 in progress

## What happened this session

### Phase 1: Backend Foundation (Complete)
1. **FastAPI Application Structure:**
   - Created complete backend under `code/backend/`
   - 6 SQLAlchemy models: `Setting`, `ApiKey`, `CachedMetadata`, `CachedImage`, `ManualMatch`, `RegisteredSource`
   - Async SQLite with aiosqlite
   - Bearer token authentication middleware

2. **API Implementation:**
   - `/health` — Health check (no auth)
   - `/v1/auth` — API key management (create, rotate, revoke, status)
   - `/v1/sources` — Source registration (CRUD operations)
   - `/v1/matches` — Match workflow (search TMDB, create/unmatch matches)
   - `/v1/settings` — Configuration (TMDB key, cache TTL, cleanup)
   - `/v1/images` — Image proxy endpoint (planned)
   - `/v1/metadata` — Metadata router (planned)

3. **Services Layer:**
   - `AuthService` — Key generation with bcrypt hashing, validation, rotation
   - `CacheService` — TTL management, expired cache cleanup
   - `TMDBProvider` — Search, details, image fetching from TMDB API

4. **Security:**
   - Only 1 active API key allowed at a time
   - Bearer token authentication on all `/v1/*` routes
   - Initial key seeding from `INITIAL_API_KEY` env var
   - Secure key logging (plaintext shown once at startup)

### Phase 2: Docker Infrastructure (Complete)
5. **Multi-stage Dockerfile:**
   - Stage 1: Node 20 builds React frontend (to be implemented)
   - Stage 2: Python 3.11 with nginx, serves both frontend + backend
   - Health check: `curl -f http://localhost:5252/health`

6. **Tailscale Sidecar Pattern:**
   - Adopted from Curatarr setup
   - `ts-metadatarr` container provides WireGuard VPN + HTTPS termination
   - `metadatarr` uses `network_mode: "service:tailscale"`
   - `serve.json` routes 443 → 5253 (frontend)

7. **Nginx Configuration:**
   - Port 5252: Backend API (proxies to uvicorn on 127.0.0.1:8000)
   - Port 5253: Frontend UI (serves React SPA, proxies `/api/*` to backend)
   - SPA routing, gzip compression, asset caching

8. **Docker Compose:**
   - Three services: `tailscale`, `metadatarr`, `doctor` (profile)
   - Volume: `metadatarr_data` for database + image cache
   - No published ports (Tailscale-only access)
   - Health check with 30s interval

9. **Documentation:**
   - README.md — Quick start guide with Tailscale setup
   - DOCKER.md — Complete infrastructure documentation
   - .env.example — Environment variable template
   - Updated CHECKPOINT.md and PROGRESS.md

## Next steps

### Step 2: Frontend Implementation
1. Initialize React + Vite + Tailwind CSS project in `code/frontend/`
2. Create layout with navigation
3. Implement poster grid component with TMDB image display
4. Add match workflow UI (search modal, match confirmation, unmatch)
5. Build settings page (TMDB API key configuration)
6. API key management UI (view masked key, rotate, revoke)
7. Source registration form

### Step 3: Build & Test
1. Build frontend: `cd code/frontend && npm run build`
2. Promote frontend assets with `/self-config/omniroute-data/patches/inject-metadatarr-dist.js`; never raw `docker compose`.
3. Verify `docker exec metadatarr curl -s http://127.0.0.1:5253/` serves current bundle.
4. Verify `/api/v1/auth/keys/status` through nginx.
5. Tailscale access remains pending re-verification.

### Step 4: UI Screenshots
1. Take screenshots of key UI screens
2. Present to Michael for design approval
3. Iterate based on feedback

## Key decisions made

- **Architecture:** Single-container deployment (nginx + uvicorn) with Tailscale sidecar
- **Database:** SQLite with async SQLAlchemy (aiosqlite)
- **Authentication:** Bearer token with bcrypt-hashed API keys (only 1 active key)
- **Metadata Source:** TMDB API v3 with local image caching
- **Deployment:** Docker Compose, no published ports (Tailscale only)
- **Security:** API key rotation/revocation, masked key responses, secure initial seeding
- **Library Decoupling:** No media scanning—consuming apps push folder trees via API
- **Cache Strategy:** TTL-based expiration with manual cleanup endpoint

## Environment

**Ports:**
- 5252 — Backend API (internal)
- 5253 — Frontend UI (exposed via Tailscale)
- 443 — HTTPS (Tailscale)

**Volumes:**
- `metadatarr_data` — SQLite DB + image cache

**Access:**
- Via Tailscale: `https://metadatarr.tail0307d.ts.net`
- Local (if WEB_PORT mapped): `http://localhost:5253`
