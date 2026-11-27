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
  - [ ] Update `code/README.md` search example to `q=` with `media_type`.
  - [ ] Update `code/README.md` match-create body to `MatchCreate` fields.
  - [ ] Fix `code/README.md` auth routes to `POST /v1/auth/keys/rotate` and `DELETE /v1/auth/keys`.
  - [ ] Create `code/backend/tests/test_health.py` asserting sole `/health` and no `api/health.py`.
  - [ ] Verify `code/frontend/src/api.js` uses `PATCH` for source and settings (no change).
  - [ ] Run `npm test` and confirm the standing suite passes.
- [ ] [sprint:backend] (validation: Backend) Run backend focused tests.

## Sprint: frontend
- [ ] (plan) [sprint:frontend] Verify frontend against fixed API — see [PLAN-frontend-api-smoke.md](.project_documents/PLAN-frontend-api-smoke.md).
  - Validate key setup, 401 clearing, and return to setup.
  - Verify source item filters, match/unmatch, settings save, and cache cleanup.
  - Confirm UI labels identify MetaDatarr or TMDB; no alert-based empty states.
- [ ] [sprint:frontend] (validation: Frontend) Build frontend bundle.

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
