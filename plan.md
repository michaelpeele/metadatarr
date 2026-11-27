# MetaDatarr self-management plan

## Production verification gate (read first)
Production has shipped stale assets before. A source-changing task is not complete until all checks pass:

1. Build from current source: `cd code/frontend && npm run build`.
2. Promote frontend assets with the documented injector; never raw `docker compose`.
3. Confirm container `metadatarr` healthy and running on the promoted content.
4. Confirm served HTML, CSS, JS, and `favicon.svg` match local `code/frontend/dist`.
5. Confirm `/api/v1/auth/keys/status` responds through nginx.
6. Only then mark the task `[x]` and write handoff.

Standing workflow: [PROMPT-sandbox-first.md](.project_documents/PROMPT-sandbox-first.md).
Standing tests: [PROMPT-develop-tests.md](.project_documents/PROMPT-develop-tests.md).
Design decisions: [DESIGN.md](.project_documents/DESIGN.md) wins on conflict.

Remaining work is the unchecked sprint tasks below. Steps 9-12 stay in the release backlog at the very end.

## Sprint: foundation
- [x] [sprint:foundation] Pick icon #1 — see [PLAN-icon.md](.project_documents/PLAN-icon.md).
- [x] [sprint:foundation] Initialize local git repo — see [PLAN-local-git.md](.project_documents/PLAN-local-git.md).
- [x] (plan) [sprint:foundation] Add lowercase plan, directives, linked plans — see [PLAN-plan-scaffold.md](.project_documents/PLAN-plan-scaffold.md).

## Sprint: reconcile and backend
- [x] (plan) [sprint:backend] Reconcile docs with source of truth — see [PLAN-doc-code-reconciliation.md](.project_documents/PLAN-doc-code-reconciliation.md).
- [x] [sprint:backend] Fix API contract drift — see [PLAN-sprint-backend-fix-api-contract-drift-see-plan-api-contract-md-project-documents.md](.project_documents/PLAN-sprint-backend-fix-api-contract-drift-see-plan-api-contract-md-project-documents.md).
  - [x] Update `code/README.md` source-register example to `name`/`source_type`/`base_path`.
  - [x] Update `code/README.md` search example to `q=` with `media_type`.
  - [x] Update `code/README.md` match-create body to `MatchCreate` fields.
  - [x] Fix `code/README.md` auth routes to `POST /v1/auth/keys/rotate` and `DELETE /v1/auth/keys`.
  - [x] Create `code/backend/tests/test_health.py` asserting sole `/health` and no `api/health.py`.
  - [x] Verify `code/frontend/src/api.js` uses `PATCH` for source and settings (no change).
  - [x] Run `npm test` and confirm the standing suite passes.
- [x] [sprint:backend] (validation: Backend) Run backend focused tests.

## Sprint: frontend
- [x] [sprint:frontend] Follow [fully mapped plan](.project_documents/PLAN-sprint-frontend-verify-frontend-against-fixed-api-see-plan-frontend-api-smoke-md.md) and source [frontend API smoke plan](.project_documents/PLAN-frontend-api-smoke.md).
- [x] [sprint:frontend] Start live backend with seeded `INITIAL_API_KEY` and confirm `/api/v1/auth/keys/status` through nginx.
- [x] [sprint:frontend] Add `scripts/test-route-coverage.js`, register `test:route-coverage`, and add it to root `npm test`.
- [x] [sprint:frontend] Verify helper `createApiKey` maps to `POST /auth/keys` in `code/backend/app/api/v1/auth.py`.
- [x] [sprint:frontend] Verify helper `getKeyStatus` maps to `GET /auth/keys/status` in `code/backend/app/api/v1/auth.py`.
- [x] [sprint:frontend] Verify helper `revokeApiKey` maps to `DELETE /auth/keys` in `code/backend/app/api/v1/auth.py`.
- [x] [sprint:frontend] Verify helper `rotateApiKey` maps to `POST /auth/keys/rotate` in `code/backend/app/api/v1/auth.py`.
- [x] [sprint:frontend] Verify helper `validateKey` maps to `GET /auth/keys/status` with Bearer key and `active === true`.
- [x] [sprint:frontend] Verify helper `listSources` maps to `GET /sources` in `code/backend/app/api/v1/sources.py`.
- [x] [sprint:frontend] Verify helper `getSource` maps to `GET /sources/{id}` in `code/backend/app/api/v1/sources.py`.
- [x] [sprint:frontend] Verify helper `createSource` maps to `POST /sources` with `SourceCreate` fields.
- [x] [sprint:frontend] Verify helper `updateSource` maps to `PATCH /sources/{id}` with allowed mutable fields.
- [x] [sprint:frontend] Verify helper `deleteSource` maps to `DELETE /sources/{id}` and accepts 204.
- [x] [sprint:frontend] Verify helper `searchMatches` maps to `GET /matches/search` with `q`, `media_type`, optional `year`.
- [x] [sprint:frontend] Verify helper `listMatches` maps to `GET /matches` with optional `source_id`, `media_type`.
- [x] [sprint:frontend] Verify helper `getSourceItems` maps to `GET /sources/{id}/items` with `media_type`, `filter`.
- [x] [sprint:frontend] Verify helper `createMatch` maps to `POST /matches` with `MatchCreate` fields.
- [x] [sprint:frontend] Verify helper `deleteMatch` maps to `DELETE /matches/{id}` and accepts 204.
- [x] [sprint:frontend] Verify helper `unmatchByFolder` maps to `POST /matches/unmatch` with `source_id`, `media_type`, `local_folder_path`.
- [x] [sprint:frontend] Verify helper `getSettings` maps to `GET /settings` and masked `tmdb_api_key`.
- [x] [sprint:frontend] Verify helper `updateSettings` maps to `PATCH /settings` with allowed fields.
- [x] [sprint:frontend] Verify helper `cleanupCache` maps to `POST /settings/cache/cleanup` and reads `deleted_count`.
- [x] [sprint:frontend] Validate key setup rejects invalid key, stores valid key, and clears key on 401 back to setup.
- [x] [sprint:frontend] Verify source item filters, counts, match create, match delete, and unmatch against live backend.
- [x] [sprint:frontend] Verify settings save, key actions, and cache cleanup against live backend responses.
- [x] [sprint:frontend] Confirm UI labels identify MetaDatarr or TMDB; no alert-based empty states.
- [x] [sprint:frontend] Fix frontend contract mismatches found during live verification and rerun affected checks.
- [x] [sprint:frontend] Run focused frontend and contract tests: key flows, poster grid, UI descriptions, API prefix, settings, route coverage, health route.
- [x] [sprint:frontend] Run `cd code/frontend && npm run build` from final source.
- [x] [sprint:frontend] (validation: Frontend) Run full `npm test`.
- [x] [sprint:frontend] Promote final assets with documented injector; confirm `metadatarr` healthy and served HTML/CSS/JS/`favicon.svg` match `code/frontend/dist`.
- [x] [sprint:frontend] Confirm `/api/v1/auth/keys/status` through nginx and record exact production evidence before marking done.
- [x] [sprint:frontend] Write validated handoff after production gate passes.

## Sprint: tests
- [ ] (plan) [sprint:tests] Build standing test suite — see [PLAN-develop-tests.md](.project_documents/PLAN-develop-tests.md).
  - Add one focused script per concern; register each in root `npm test`.
  - Cover plan links, icon, API contract, key flows, poster grid, UI descriptions, workflow, production gate, and backend contract.
  - Use `scripts/test-<concern>.js` and `code/backend/tests/test_<concern>.py`.
- [ ] [sprint:tests] (validation: Sprint) Run full `npm test`.

## Sprint: release prep
- [ ] (plan) [sprint:release-prep] Verify production assets — see [PLAN-production-verification.md](.project_documents/PLAN-production-verification.md).
  - `cd code/frontend && npm run build`.
  - Promote with the documented injector; never raw `docker compose`.
  - Confirm `metadatarr` healthy, served HTML/CSS/JS and `favicon.svg` match `code/frontend/dist`, and `/api/v1/auth/keys/status` responds through nginx.
  - Mark source-changing tasks `[x]` only after these checks pass.
- [ ] (plan) [sprint:release-prep] Write handoff and scoped file list.

## Release backlog — steps 9-12 (after all sprints)
Alpha gate: do not start this section before sprints above are complete and production verified.

- [ ] (plan) [sprint:release] Create lowercase GitHub repo `metadatarr` and push `v1.0` — see [PLAN-github-remote.md](.project_documents/PLAN-github-remote.md).
- [ ] (plan) [sprint:release] Publish multiarch Docker image — see [PLAN-multiarch-docker.md](.project_documents/PLAN-multiarch-docker.md).
- [ ] (plan) [sprint:release] Link GitHub repo and Docker package in Looparr — see [PLAN-looparr-links.md](.project_documents/PLAN-looparr-links.md).
- [ ] (plan) [sprint:release] Verify Looparr card icon and both buttons — see [PLAN-looparr-card-icon.md](.project_documents/PLAN-looparr-card-icon.md).
