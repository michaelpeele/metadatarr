# API contract drift — implementation plan

Status: planned.
Plan item: Fix API contract drift.
Input: [DESIGN.md](DESIGN.md), [TECHNICAL.md](TECHNICAL.md).

## Goal
Make frontend, backend, nginx, and docs agree on one alpha API contract.

## Current verified state
- Frontend uses `API_BASE = '/api/v1'`.
- Backend uses `API_V1_STR = "/v1"`.
- `code/nginx.conf` proxies `location /api/` to `http://127.0.0.1:5252/`; `/api/v1/*` becomes `/v1/*`.
- Frontend `updateSettings` uses `PUT`; backend settings route is `PATCH`.
- Backend uses `/v1/metadata/*`; design says `/v1/movies/*` and `/v1/tv/*`.
- `code/backend/app/api/health.py` defines `/health` but `api/v1/__init__.py` does not include it; `main.py` defines `/health`.
- No `/admin/*` provider routes; no per-content-type TTL endpoints.

## Decisions
1. Keep `/api/v1` at browser edge and `/v1` at backend. nginx rewrite is the contract.
2. Change frontend settings request from `PUT` to `PATCH`.
3. Keep `/v1/metadata/*` as alpha contract. Update docs; do not add aliases now.
4. Keep admin/provider and per-type TTL work in backlog.
5. Remove unused duplicate health route if no import references it.

## File map
- `code/frontend/src/api.js` — settings method and base URL comments.
- `code/backend/app/api/health.py` — remove or retire duplicate route.
- `.project_documents/DESIGN.md` — align endpoint list.
- `.project_documents/TECHNICAL.md` — document `/api/v1` browser edge.

## Tests
- `scripts/test-api-prefix.js` — nginx rewrite keeps `/api/v1` to `/v1`.
- `scripts/test-settings-contract.js` — frontend uses `PATCH /settings`.
- `code/backend/tests/test_health.py` — `/health` returns 200 once.

## Acceptance criteria
- [ ] Frontend settings save works against backend.
- [ ] Browser API calls resolve through nginx.
- [ ] No duplicate health route remains active.
- [ ] Docs match implemented endpoints.
