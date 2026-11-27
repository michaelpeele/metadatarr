# MetaDatarr — Roadmap

> **Last updated:** 2026-09-21

## Phase 1 — MVP (Design → Implementation)

Core proxy/cache with UI and auth.

### Backend
- [ ] FastAPI project scaffold with SQLAlchemy + SQLite
- [ ] Provider adapter abstraction (BaseProvider + TMDB adapter)
- [ ] Cache layer (lazy caching, TTL-based expiry)
- [ ] API key system (generate, rotate, revoke — one active key)
- [ ] Search endpoint (`GET /v1/search`)
- [ ] Movie detail endpoint (`GET /v1/movies/{id}`)
- [ ] TV show / season / episode detail endpoints
- [ ] Image proxy endpoint (`GET /v1/images/{provider}/{path}`)
- [ ] Source folder registration (`POST /v1/sources`)
- [ ] Match management (create/delete/list matches)
- [ ] Cache management endpoints (stats, purge)
- [ ] Health endpoint
- [ ] Request logging for stats

### Frontend
- [ ] React + Vite + Tailwind scaffold
- [ ] Poster view — grid layout with poster cards
- [ ] Filter bar — All/Matched/Unmatched, type, source folder
- [ ] Match modal — search candidates, select, skip
- [ ] Unmatch button on matched posters
- [ ] Settings page — API Keys tab (view, generate, revoke)
- [ ] Settings page — Providers tab (add TMDB key, test connection)
- [ ] Settings page — Cache tab (stats, purge)
- [ ] Settings page — Sources tab (view registered folders)
- [ ] **UI descriptions audit** — all labels, field names, placeholders, and help text must explicitly identify the target system (e.g., "MetaDatarr API Key", "TMDB API Key (from themoviedb.org)"). Reference: Description Clarity Policy

### Docker
- [ ] Multi-stage Dockerfile (Node build → Python + nginx)
- [ ] docker-compose.yml with arr_network
- [ ] No ports published to host (internal only)

---

## Phase 2 — Polish & Provider Extensibility

- [ ] TVDB provider adapter
- [ ] OMDb provider adapter
- [ ] AniList provider adapter (anime)
- [ ] Multi-provider search (query all enabled providers, merge)
- [ ] Provider API key encryption at rest
- [ ] Bulk metadata import (pre-cache entire library)
- [ ] Background cache refresh for frequently-accessed entries
- [ ] Request log retention / rotation
- [ ] **Plex OAuth connection flow** — one-click login via `plex.tv/link`, device discovery (list available servers/IPs), token stored securely in background, no manual token copy-paste. Reference: Overseerr/Seerr Agregar pattern.

---

## Phase 3 — Security Hardening (Pre-GitHub Release)

- [ ] CORS lockdown (explicit allowed origins)
- [ ] Rate limiting on API endpoints
- [ ] HTTPS support (TLS termination or reverse proxy config)
- [ ] Input validation / sanitization on all endpoints
- [ ] SQL injection audit (SQLAlchemy ORM mitigates, but verify)
- [ ] API key rate limiting (per-key request quotas)
- [ ] Docker security best practices (non-root user, read-only fs where possible)
- [ ] Environment variable / secrets handling audit
- [ ] Security.md / SECURITY.md for GitHub disclosure policy
- [ ] Dependency vulnerability scanning (pip-audit, npm audit)

---

## Phase 4 — GitHub Release

- [ ] Public repository setup
- [ ] README with setup instructions, screenshots, API docs
- [ ] Contributing guidelines
- [ ] Issue templates
- [ ] CI/CD (GitHub Actions: lint, test, Docker build)
- [ ] License selection
- [ ] Versioning strategy (semver)
- [ ] Release tagging

---

## Deferred / Parked

- **User accounts / multi-user** — only relevant if shared externally beyond GitHub
- **Webhook notifications** — notify consumers when cache is updated
- **Plugin system** — let third parties add provider adapters
