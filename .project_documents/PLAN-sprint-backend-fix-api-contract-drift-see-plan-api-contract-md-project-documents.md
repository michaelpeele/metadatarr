# API contract drift — implementation plan

Status: planned.
Plan item: Fix API contract drift (sprint:backend).
Input: [PLAN-api-contract.md](PLAN-api-contract.md), [DESIGN.md](DESIGN.md), [TECHNICAL.md](TECHNICAL.md).

## Goal

Make frontend, backend, nginx, and docs agree on one alpha API contract, using
`plan.md` as the contract reference. `DESIGN.md` stays a target-design document.

## Current verified state

- Frontend `code/frontend/src/api.js` uses `PATCH` for `updateSource` (L82-85) and
  `updateSettings` (L128-131). Already conformant.
- Backend `code/backend/app/api/v1/settings.py` exposes `@router.patch("")` (L55).
  Already conformant.
- `code/backend/app/api/health.py` does not exist; `main.py` defines `/health`
  (L61); `api/v1/__init__.py` does not include a health router. Already conformant.
- `code/nginx.conf` proxies `location /api/` to `http://127.0.0.1:5252/` (L58-59);
  `/api/v1/*` becomes `/v1/*`. Contract holds.
- `metadata.py` (L74) and `matches.py` (L60) read `settings.INITIAL_API_KEY`. Keep.
- Remaining drift: `code/README.md` API examples are stale; `test_health.py` missing.

## Decisions

1. Keep `/api/v1` at browser edge and `/v1` at backend. nginx rewrite is the contract.
2. Frontend settings/source saves use `PATCH` (already true; verify, no change).
3. Keep `/v1/metadata/*` as alpha contract. Update docs only; no aliases now.
4. Keep admin/provider and per-type TTL work in backlog.
5. `main.py` is the sole `/health`; no duplicate route.
6. Docs: update `code/README.md` and `plan.md` only. `DESIGN.md` stays target design;
   `TECHNICAL.md`, `PROGRESS.md`, `CHECKPOINT.md`, `ROADMAP.md` unchanged.
7. `metadata.py` keeps `settings.INITIAL_API_KEY` as the alpha TMDB key source.
8. Create `code/backend/tests/test_health.py`.

## File map

- `code/README.md` — fix stale API examples (source register body, search `q=`,
  match create body, auth rotate/revoke routes).
- `code/backend/tests/test_health.py` — create; assert single `/health`, no `api/health.py`.
- `plan.md` — replace the `(plan)` task line with concrete checklist tasks.
- `.project_documents/PLAN-sprint-backend-fix-api-contract-drift-see-plan-api-contract-md-project-documents.md` — this plan.
- Verify only (no change): `code/frontend/src/api.js`,
  `code/backend/app/api/v1/settings.py`, `code/nginx.conf`,
  `code/backend/app/main.py`.
- Keep unchanged: `metadata.py`, `matches.py`, `DESIGN.md`, `TECHNICAL.md`.

## Ordered steps

1. In `code/README.md`, replace the source-register example body with the real
   `SourceCreate` shape: `name`, `source_type` (`curatarr|splitarr|manual`),
   `base_path`, optional `host_path`.
2. In `code/README.md`, change the search example from `query=` to `q=` and add the
   required `media_type` param.
3. In `code/README.md`, replace the match-create body with `MatchCreate`:
   `source_id`, `media_type`, `local_title`, `local_folder_path`, `tmdb_id`,
   optional `local_year`.
4. In `code/README.md`, fix the Security routes to `POST /v1/auth/keys/rotate` and
   `DELETE /v1/auth/keys`.
5. Create `code/backend/tests/test_health.py` asserting `main.py` has
   `@app.get("/health")`, `api/v1/__init__.py` has no `health`, and
   `app/api/health.py` is absent.
6. Verify `code/frontend/src/api.js` uses `PATCH` for source and settings (no change).
7. Run the test suite and confirm green.

## Tests

- `node scripts/test-settings-contract.js` — frontend uses `PATCH /settings` and
  `PATCH /sources/{id}`; backend decorators are `@router.patch`.
- `node scripts/test-health-route.js` — no `api/health.py`; `main.py` sole `/health`.
- `python3 -m unittest discover -s code/backend/tests -v` — includes new
  `test_health.py` plus `test_backend_contract.py`.
- `npm test` — full standing suite.

## Acceptance criteria

- [ ] `code/README.md` examples match implemented routes, methods, and bodies.
- [ ] `code/backend/tests/test_health.py` exists and passes.
- [ ] No duplicate health route remains active.
- [ ] Frontend source/settings saves use `PATCH`; browser calls resolve via nginx.
- [ ] `metadata.py` still reads `settings.INITIAL_API_KEY`.
- [ ] `DESIGN.md` and `TECHNICAL.md` unchanged.
- [ ] `npm test` passes.

## Risks

- README examples can drift again; keep edits minimal and mirror code exactly.
- `test_health.py` must resolve repo root like `test_backend_contract.py`
  (`Path(__file__).resolve().parents[3]`).
- Editing docs beyond `code/README.md`/`plan.md` contradicts the user decision.
- Source-changing task is not done until the production verification gate passes.