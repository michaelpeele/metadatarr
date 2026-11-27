# Frontend API smoke — fully mapped implementation plan

Status: planned. This PLAN WRITE step creates mapping only; no implementation performed.
Plan item: `(plan) [sprint:frontend] Verify frontend against fixed API — see [PLAN-frontend-api-smoke.md](PLAN-frontend-api-smoke.md).`
Input: [PLAN-frontend-api-smoke.md](PLAN-frontend-api-smoke.md), `plan.md`, [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md), [PROMPT-develop-tests.md](PROMPT-develop-tests.md), [DESIGN.md](DESIGN.md), [PLAN-production-verification.md](PLAN-production-verification.md).

## Goal

Verify current frontend source against the fixed alpha backend contract using a live backend with a seeded API key. Fix frontend contract mismatches found during verification. Complete the full production gate before marking the task done.

## Current verified state

- `code/frontend/src/api.js` sets `API_BASE='/api/v1'` and sends `Authorization: Bearer <key>`.
- `validateKey(key)` directly calls `GET /auth/keys/status` and requires `data.active === true`.
- `apiFetch` clears stored key on 401, fires `_onUnauthorized()`, handles 204, then parses JSON.
- `App.jsx` calls `fetch('/api/health')`; nginx strips `/api/`, so browser `/api/health` should reach backend `/health`. Confirm live.
- `ApiKeySetup.jsx` validates before storing key and shows inline errors.
- `PosterGrid.jsx`, `MatchesPage.jsx`, and `SettingsPage.jsx` use inline error and empty states.
- Backend routers are auth, sources, metadata, matches, settings, images under `API_V1_STR='/v1'`.
- Backend health route is sole `@app.get('/health')` in `main.py`; no `api/health.py`.
- Existing static scripts cover API prefix, key flows, poster grid, UI descriptions, settings contract, health route, workflow, and production gate.
- No script enumerates all frontend API helpers against backend routes yet.

## Decisions

1. Run verification against a live backend with a seeded API key. Static scripts and build alone are insufficient.
2. Use browser prefix `/api/v1` and backend prefix `/v1`; nginx rewrite is the contract boundary.
3. Add `scripts/test-route-coverage.js` to enumerate every route-backed helper and assert matching backend route implementation.
4. Add one `plan.md` checklist task per route-backed helper, including direct `validateKey`.
5. Fix the frontend when a mismatch conflicts with the implemented backend contract. Do not redesign UI or add features.
6. Verify 401 clearing, key setup return, source filters/counts, match, unmatch, settings save, and cache cleanup against live responses.
7. Keep `DESIGN.md` as target design; rely on implemented backend routes and `plan.md` for this verification.
8. Apply the full production gate: build, documented injector promotion, container health, served asset match, favicon, and auth status through nginx.
9. `/app/scripts/validate-handoff.js` is absent in this environment. Use project `node scripts/validate-handoff.js <draft>` as the equivalent validator.

## Design

### Route coverage contract

| Helper | Browser call | Backend source of truth |
| --- | --- | --- |
| `createApiKey` | `POST /auth/keys` | `code/backend/app/api/v1/auth.py` |
| `getKeyStatus` | `GET /auth/keys/status` | `code/backend/app/api/v1/auth.py` |
| `revokeApiKey` | `DELETE /auth/keys` | `code/backend/app/api/v1/auth.py` |
| `rotateApiKey` | `POST /auth/keys/rotate` | `code/backend/app/api/v1/auth.py` |
| `validateKey` | `GET /auth/keys/status` | `code/backend/app/api/v1/auth.py` |
| `listSources` | `GET /sources` | `code/backend/app/api/v1/sources.py` |
| `getSource` | `GET /sources/{id}` | `code/backend/app/api/v1/sources.py` |
| `createSource` | `POST /sources` | `code/backend/app/api/v1/sources.py` |
| `updateSource` | `PATCH /sources/{id}` | `code/backend/app/api/v1/sources.py` |
| `deleteSource` | `DELETE /sources/{id}` | `code/backend/app/api/v1/sources.py` |
| `searchMatches` | `GET /matches/search` | `code/backend/app/api/v1/matches.py` |
| `listMatches` | `GET /matches` | `code/backend/app/api/v1/matches.py` |
| `getSourceItems` | `GET /sources/{id}/items` | `code/backend/app/api/v1/sources.py` |
| `createMatch` | `POST /matches` | `code/backend/app/api/v1/matches.py` |
| `deleteMatch` | `DELETE /matches/{id}` | `code/backend/app/api/v1/matches.py` |
| `unmatchByFolder` | `POST /matches/unmatch` | `code/backend/app/api/v1/matches.py` |
| `getSettings` | `GET /settings` | `code/backend/app/api/v1/settings.py` |
| `updateSettings` | `PATCH /settings` | `code/backend/app/api/v1/settings.py` |
| `cleanupCache` | `POST /settings/cache/cleanup` | `code/backend/app/api/v1/settings.py` |

`scripts/test-route-coverage.js` must read source text, extract helper calls from `code/frontend/src/api.js` plus `validateKey`, and assert method, path, query parameter, request body, and backend decorator alignment. Register it as `test:route-coverage` and include it in root `npm test`.

### Live smoke contract

- Seed `INITIAL_API_KEY` before starting the backend.
- Confirm browser `/api/v1/auth/keys/status` succeeds through nginx with the seeded key.
- Confirm invalid key returns 401, clears stored key, and returns UI to setup.
- Confirm source item load returns `items`, `total_items`, `matched_count`, `unmatched_count`.
- Confirm movie, TV, all, matched, and unmatched filters call supported parameters.
- Confirm match create, match delete, and unmatch by folder use implemented bodies and parameters.
- Confirm settings GET, PATCH, and cache cleanup use implemented response shapes.
- Confirm labels identify `MetaDatarr` or `TMDB`; empty states stay inline, not alert-based.

## File map

- Create `.project_documents/PLAN-sprint-frontend-verify-frontend-against-fixed-api-see-plan-frontend-api-smoke-md.md` — this plan.
- Edit `plan.md` — replace the original `(plan)` task line with generated checklist tasks.
- Create `scripts/test-route-coverage.js` — static helper-to-route enumeration test.
- Edit `package.json` — add `test:route-coverage` and insert it in root `npm test`.
- Verify or fix `code/frontend/src/api.js` — helper paths, methods, headers, bodies, 401 handling.
- Verify or fix `code/frontend/src/App.jsx` — health check and unauthorized return to setup.
- Verify or fix `code/frontend/src/ApiKeySetup.jsx` — invalid key rejection and inline error.
- Verify or fix `code/frontend/src/PosterGrid.jsx` — source item filters, counts, inline empty/error states, unmatch and match modal entry.
- Verify or fix `code/frontend/src/MatchesPage.jsx` — filter and media type calls.
- Verify or fix `code/frontend/src/SettingsPage.jsx` — settings save, key actions, cache cleanup response.
- Verify or fix `code/frontend/src/MatchModal.jsx` — search and create request shapes.
- Verify only: `code/backend/app/api/v1/__init__.py`, `auth.py`, `sources.py`, `matches.py`, `settings.py`, `main.py`, `code/backend/app/core/config.py`, `code/nginx.conf`.
- Verify only: `code/backend/tests/test_backend_contract.py`, `code/backend/tests/test_health.py`.
- Run existing scripts: `scripts/test-key-flows.js`, `scripts/test-poster-grid.js`, `scripts/test-ui-descriptions.js`, `scripts/test-api-prefix.js`, `scripts/test-settings-contract.js`, `scripts/test-health-route.js`, `scripts/test-workflow.js`, `scripts/test-production-gate.js`.
- Edit `.looparr/next_prompt.txt` — validated handoff after production gate.
- External promotion input: `/self-config/omniroute-data/patches/inject-metadatarr-dist.js` — inspect before use.

## Ordered steps

1. Create or switch to the task branch per [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md).
2. Start a live backend through the documented local workflow with seeded `INITIAL_API_KEY`.
3. Confirm `/api/v1/auth/keys/status` responds through nginx with the seeded key.
4. Add `scripts/test-route-coverage.js` with the full helper-to-route table above.
5. Register `test:route-coverage` in `package.json` and add it to root `npm test`.
6. Verify `createApiKey` maps to `POST /auth/keys` and response fields `key`, `prefix`, `created_at`.
7. Verify `getKeyStatus` maps to `GET /auth/keys/status` and response fields `active`, `prefix`, `created_at`, `last_used_at`.
8. Verify `revokeApiKey` maps to `DELETE /auth/keys` and accepts 204.
9. Verify `rotateApiKey` maps to `POST /auth/keys/rotate` and response fields `key`, `prefix`, `created_at`.
10. Verify `validateKey` maps to `GET /auth/keys/status`, sends Bearer key, and requires `active === true`.
11. Verify `listSources` maps to `GET /sources`.
12. Verify `getSource` maps to `GET /sources/{id}`.
13. Verify `createSource` maps to `POST /sources` with `name`, `source_type`, `base_path`, optional `host_path`.
14. Verify `updateSource` maps to `PATCH /sources/{id}` with `name`, `base_path`, `host_path`, `is_active`.
15. Verify `deleteSource` maps to `DELETE /sources/{id}` and accepts 204.
16. Verify `searchMatches` maps to `GET /matches/search` with `q`, `media_type`, optional `year`.
17. Verify `listMatches` maps to `GET /matches` with optional `source_id` and `media_type`.
18. Verify `getSourceItems` maps to `GET /sources/{id}/items` with `media_type` and `filter`.
19. Verify `createMatch` maps to `POST /matches` with `MatchCreate` fields.
20. Verify `deleteMatch` maps to `DELETE /matches/{id}` and accepts 204.
21. Verify `unmatchByFolder` maps to `POST /matches/unmatch` with `source_id`, `media_type`, `local_folder_path`.
22. Verify `getSettings` maps to `GET /settings` and masked `tmdb_api_key`.
23. Verify `updateSettings` maps to `PATCH /settings` with allowed fields.
24. Verify `cleanupCache` maps to `POST /settings/cache/cleanup` and reads `deleted_count`.
25. Smoke key setup: invalid key stays rejected; valid seeded key stores and reaches authenticated UI.
26. Smoke 401: invalid or revoked key clears storage and returns UI to `ApiKeySetup`.
27. Smoke source items: load all, movie, TV, matched, and unmatched filters with correct counts.
28. Smoke match and unmatch: create from `MatchModal`, delete from grid, and unmatch by folder against live backend.
29. Smoke settings: save settings, rotate key, generate key, revoke key, and cleanup cache.
30. Confirm UI labels identify `MetaDatarr` or `TMDB`; confirm no alert-based empty states remain.
31. Fix any frontend/backend contract mismatch found in steps 6-30; rerun affected focused checks after each fix.
32. Run focused scripts: `test-key-flows`, `test-poster-grid`, `test-ui-descriptions`, `test-api-prefix`, `test-settings-contract`, `test-route-coverage`, `test-health-route`.
33. Run `cd code/frontend && npm run build`.
34. Run full `npm test`.
35. Build again if any frontend fix followed step 33.
36. Promote current assets with the documented injector; inspect the injector first and use no raw compose promotion.
37. Confirm container `metadatarr` healthy and running on promoted content.
38. Confirm served HTML, CSS, JS, and `favicon.svg` match local `code/frontend/dist`.
39. Confirm `/api/v1/auth/keys/status` responds through nginx.
40. Record exact commands and results for steps 35-39.
41. Only then mark source-changing task `[x]` and write validated handoff to `.looparr/next_prompt.txt`.

## Tests

- `node scripts/test-route-coverage.js` — enumerates every frontend helper and asserts backend route alignment.
- `node scripts/test-api-prefix.js` — browser prefix, Bearer auth, nginx rewrite, backend `API_V1_STR`.
- `node scripts/test-key-flows.js` — key validation, storage, 401, and setup return.
- `node scripts/test-poster-grid.js` — source item fields, filters, inline empty/error states, unmatch path.
- `node scripts/test-ui-descriptions.js` — MetaDatarr/TMDB labels and no stale alert empty states.
- `node scripts/test-settings-contract.js` — settings PATCH and source PATCH methods.
- `node scripts/test-health-route.js` — sole backend `/health`, no `api/health.py`.
- `node scripts/test-workflow.js` — standing workflow markers.
- `node scripts/test-production-gate.js` — production gate markers and promotion constraints.
- `python3 -m unittest discover -s code/backend/tests -v` — backend contract and health tests.
- `npm test` — full standing suite after all fixes.
- `cd code/frontend && npm run build` — frontend bundle from current source.
- Live smoke results from steps 3 and 25-30 against seeded backend.
- Production verification evidence from steps 35-40.

## Acceptance criteria

- [ ] Live backend runs with seeded `INITIAL_API_KEY`.
- [ ] `/api/v1/auth/keys/status` succeeds through nginx with seeded key.
- [ ] `scripts/test-route-coverage.js` exists, is registered, passes, and covers all 19 helpers.
- [ ] Each helper maps to the implemented backend method and route in the design table.
- [ ] Invalid key rejection, 401 clearing, and return to setup pass live.
- [ ] Source filters, counts, match create, match delete, and unmatch pass live.
- [ ] Settings save, key actions, and cache cleanup pass live with expected response shapes.
- [ ] UI labels identify `MetaDatarr` or `TMDB`.
- [ ] No alert-based empty states remain.
- [ ] Frontend fixes stay within contract correction; no visual redesign or new UI feature.
- [ ] `npm test` passes.
- [ ] `cd code/frontend && npm run build` succeeds from final source.
- [ ] Production promotion uses the documented injector, never raw compose.
- [ ] Container `metadatarr` is healthy on promoted content.
- [ ] Served HTML, CSS, JS, and `favicon.svg` match local `code/frontend/dist`.
- [ ] Exact production verification commands and results are recorded.
- [ ] Handoff is validated and written only after the production gate passes.

## Risks

- Health path can look mismatched: browser `/api/health`, backend `/health`; nginx strip must be verified live.
- Backend masks `tmdb_api_key` on GET; frontend must not treat mask as writable secret.
- `cleanupCache` response uses `deleted_count`; old `metadata_deleted` fallback may hide contract drift.
- 401 handling depends on both `apiFetch` and `App.jsx` callback; one side alone is insufficient.
- Route enumeration script can drift if it checks names but not methods, parameters, and bodies.
- Revoke and rotate can invalidate the seeded key; reseed or regenerate before later live checks.
- Invalid CLI path `/app/scripts/validate-handoff.js` needs project validator fallback.
- Build after fixes can change asset hashes; production gate must use final build.
- Source-changing task is not done until the production verification gate passes.
