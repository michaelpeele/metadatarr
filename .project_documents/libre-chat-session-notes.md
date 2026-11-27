# MetaDatarr — LibreChat Session Notes

## Current State
- **Container:** `metadatarr` — healthy, port 5253 (frontend) / 5252 (API)
- **Bundle:** see `code/frontend/dist/assets/` after `npm run build` — custom-injected dist via Docker socket
- **API key:** `metadatarr-test-key-12345` (dev only)
- **Docs:** `/home/michaelpeele/ai-projects/MetaDatarr/.project_documents/`

## 🚀 Deploy Flow (no image rebuild — verified 2026-09-11)

**Steps:**
1. Edit `code/frontend/src/**`
2. `cd code/frontend && npm run build`
3. `cd dist && tar cf /tmp/metadatarr-dist.tar index.html assets/`
4. `node /self-config/omniroute-data/patches/inject-metadatarr-dist.js` (HTTP PUT via Docker socket → cleans `/var/www/html`, reloads nginx)
5. Verify: `docker exec metadatarr curl -s http://127.0.0.1:5253/` shows new bundle

**Why this works:** MetaDatarr Dockerfile's COPY puts frontend build output into `/var/www/html`. inject script uses Docker socket `PUT /containers/metadatarr/archive` to overlay files. No image rebuild needed for frontend changes.

---

## 🔐 Auth Fix (LIVE — current source)

**Problem:** Initial login flow had no server-side key validation; stale keys caused silent 401 loops.

**Solution:** Dual-guard auth:
- `api.js`: `validateKey(key)` → `GET /auth/keys/status`; `apiFetch` 401 calls `clearApiKey()` + `_onUnauthorized()`
- `ApiKeySetup.jsx`: async validation before accept, shows "Invalid API key" or "Could not reach server"
- `App.jsx`: `setOnUnauthorized(() => () => setHasApiKey(false))` bounces to setup on 401

---

## 🚫 Popup Fix (LIVE — current source)

**Bug:** Navigating pages while no source configured fired `alert("Failed to load sources...")` on every mount. API returned 200 [] (empty, not error).

**Fix:** Both MatchesPage.jsx and SourcesPage.jsx:
- Removed `alert()` on load failure
- Added `error` state + `setError(err.message)`
- Inline error view with **Retry** button
- `handleDelete` error also uses `setError`

**Remaining alert() calls (4):** All user-initiated modal actions — correct to keep:
- SourcesPage.jsx: name required, save failed
- MatchModal.jsx: search failed, create failed

---

## 📋 Description Clarity Policy (2026-09-21)

**Rule:** All UI labels, descriptions, field names, and help text must be **explicit and concise about what they are for** — specifically identifying the **target system or software**.

**Why:** Users managing multiple self-hosted services (Plex, Overseerr, Radarr, MetaDatarr, etc.) need to immediately understand which system a credential or setting belongs to.

**Examples:**
| ❌ Bad | ✅ Good |
|--------|---------|
| "API Key" | "MetaDatarr API Key" |
| "Enter your API key" | "Enter your MetaDatarr API key to access the interface" |
| "TMDB Key" | "TMDB API Key (from themoviedb.org)" |
| "Plex Token" | "Plex Authentication Token" |
| "Find your API key in the logs" | "Find your MetaDatarr API key in the container logs: `docker logs metadatarr`" |

**Applies to:** MetaDatarr, LibreChat, Pi-AI Workspace, and all future projects.

---

## 📝 MVP Status (Roadmap Phase 1)

### Backend — ✅ Complete
All items implemented: FastAPI scaffold, TMDB provider, cache layer, API key system, search/detail endpoints, source registration, match management, cache cleanup, health endpoint.

### Frontend — ⚠️ Mostly Complete

| Item | Status | Notes |
|------|--------|-------|
| React + Vite + Tailwind scaffold | ✅ | Working |
| Poster view — grid layout | ✅ | `PosterGrid.jsx` uses real API via `getSourceItems` |
| Filter bar — All/Matched/Unmatched | ✅ | `MatchesPage.jsx` passes `filter` to `PosterGrid` |
| Match modal — search, select, skip | ✅ | MatchModal working |
| Unmatch button | ✅ | `PosterGrid.jsx` calls `deleteMatch(item.match_id)` |
| Settings — API Keys tab | ✅ | `SettingsPage.jsx` has Generate, Rotate, Revoke and "MetaDatarr API Key" label |
| Settings — Providers tab (TMDB) | ✅ | "TMDB Configuration" clear, has link to themoviedb.org |
| Settings — Cache tab | ✅ | Cleanup button working |
| Settings — Sources tab | ✅ | Full CRUD working |

### Docker — ✅ Complete
Multi-stage Dockerfile, docker-compose, internal-only networking.

### Current Verification Focus (2026-11-26)
Source fixes above are present. Production bundle not yet confirmed. Do not repeat the old gap list.

---

## 🔧 Next Steps (Priority Order)

1. Reconcile docs with source.
2. Fix API contract drift (`PUT`→`PATCH`).
3. Build focused tests under `PROMPT-develop-tests.md`.
4. Verify production assets.
5. Release backlog only after sprints complete.

---

*Last updated: 2026-11-26*
