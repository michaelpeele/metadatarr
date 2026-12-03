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
- [x] [sprint:tests] Build standing test suite — see [PLAN-sprint-tests-build-standing-test-suite-see-plan-develop-tests-md-project-documen.md](.project_documents/PLAN-sprint-tests-build-standing-test-suite-see-plan-develop-tests-md-project-documen.md).
  - [x] Document the eleven existing `scripts/test-*.js` suites plus backend tests as the preserved baseline.
  - [x] Migrate backend tests from `unittest` to pytest: convert `test_health.py` and `test_backend_contract.py`, add pytest deps, switch root `test`/`test:backend-contract` scripts to `python3 -m pytest code/backend/tests -v`.
  - [x] Add `code/backend/tests/conftest.py` with temp SQLite DB, seeded API key, and FastAPI `TestClient` fixtures.
  - [x] Add `test_runtime_auth.py`: 401 without key, 401 revoked key, rotate invalidates old key, key masking.
  - [x] Add `test_runtime_sources.py`: source CRUD, items endpoint, filters, register-then-items runtime flow.
  - [x] Add `test_runtime_matches.py`: match create/delete, unmatch, duplicate match prevention, list filters.
  - [x] Add `test_runtime_settings.py`: GET/PATCH, masked `tmdb_api_key`, cache cleanup `deleted_count`, purge and purge-by-type, TTL expiry.
  - [x] Add `test_runtime_metadata.py` with stubbed TMDB service: search cache miss vs hit, movie/TV/season/episode detail caching, image proxy content-type.
  - [x] Register `test:backend-runtime` in root `package.json` and the `test` chain.
  - [x] Add Vitest + jsdom + Testing Library to `code/frontend` with `vitest.config.js` and `tests/setup.js`.
  - [x] Add `code/frontend/tests/key-flows.test.jsx`: generate/rotate/revoke/validate, invalid key rejected, 401 clears to setup.
  - [x] Add `code/frontend/tests/poster-grid.test.jsx`: All/Matched/Unmatched + type + source filters, unmatch, error/retry.
  - [x] Add `code/frontend/tests/settings.test.jsx`: key actions, provider key save + test connection, cache stats and purge.
  - [x] Add `code/frontend/tests/responsive.test.jsx`: mobile 320-576px and tablet 768-1024px layout behaviors.
  - [x] Register `test:frontend-dom` in root `package.json` and the `test` chain.
  - [x] Tick each covered `PENDING_TESTS.md` checklist item as its test lands; move any uncovered item to a later sprint with a note.
  - [x] Document how to add a new focused test in README or the directive.
  - [x] (validation: Backend) Run `python3 -m pytest code/backend/tests -v`.
  - [x] (validation: Frontend) Run `npm --prefix code/frontend test`.
- [x] [sprint:tests] (validation: Sprint) Run full `npm test`.
- [x] [sprint:tests] (validation: Sprint) Run full `npm test`.

## Sprint: release prep
- [x] [sprint:release-prep] Verify production assets — see [fully mapped plan](.project_documents/PLAN-sprint-release-prep-verify-production-assets-see-plan-production-verification-md.md) and source [production verification plan](.project_documents/PLAN-production-verification.md).
  - [x] Run `cd code/frontend && npm run build`.
  - [x] Tar dist into the project: `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .`.
  - [x] Stage the tar for the injector: `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar`.
  - [x] Inspect `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` before use.
  - [x] Promote with that injector; never raw `docker compose`.
  - [x] Confirm `metadatarr` healthy and running on promoted content.
  - [x] Confirm served bundle name matches `code/frontend/dist`, and `favicon.svg` is served.
  - [x] Confirm `/api/v1/auth/keys/status` responds through nginx.
  - [x] Record exact commands and results in `.project_documents/PROGRESS.md`.
  - [x] On failure: repair source, rebuild, re-inject, re-verify; mark `[x]` only after evidence recorded.
- [x] [sprint:release-prep] Write handoff and scoped file list — see [PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md](.project_documents/PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md).
  - [x] Write the mapped plan document to `.project_documents/PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md`.
  - [x] Draft the analysis-prompt handoff scoped to the release backlog (small task sizing, expected-change plus context files) to `.looparr/next_prompt.handoff.tmp`.
  - [x] Validate the draft with `node /app/scripts/validate-handoff.js` (clean, exit 0).
  - [x] Move the clean draft to `.looparr/next_prompt.txt`, overwriting it.
  - [x] Record a short session note in `.project_documents/PROGRESS.md`.

## Sprint: roadmap reconciliation
Roadmap coverage gaps. Plex OAuth pieces first, then remaining roadmap items in roadmap order.

- [x] [sprint:roadmap-reconciliation] Plex OAuth 1: persist a unique Plex client identifier and product name per install.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 2: add server-side encrypted Plex token storage; never return the token to the browser.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 3: add `GET /api/v1/plex/status` reporting link state.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 4: add `POST /api/v1/plex/oauth/start` that creates a Plex classic PIN with `X-Plex-Product` and client identifier, then returns the auth URL (`app.plex.tv/auth` with code; `plex.tv/link` fallback) and pin id.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 5: add `GET /api/v1/plex/oauth/poll/{pinId}` that polls the PIN, stores the claimed token encrypted, and returns link status only.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 6: add Plex server discovery through `GET https://clients.plex.tv/api/v2/resources` with local-first, relay-last ordering.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 7: allow `plex` in source type validation and models while keeping manual token entry as fallback.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 8: build Settings → Plex page with `Link Plex account`, waiting state, and clear encrypted-token note, matching the verified Curatarr flow.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 9: add a server picker after OAuth using discovered servers and persist the selected server.
- [x] [sprint:roadmap-reconciliation] Plex OAuth 10: trigger Plex library rescan after MetaDatarr symlink/metadata changes.
- [x] (plan) [sprint:roadmap-reconciliation] Add explicit plan coverage for FastAPI project scaffold with SQLAlchemy + SQLite — see [PLAN-fastapi-scaffold-sqlalchemy-sqlite.md](.project_documents/PLAN-fastapi-scaffold-sqlalchemy-sqlite.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for provider adapter abstraction (BaseProvider + TMDB adapter) — see [PLAN-provider-adapter-abstraction.md](.project_documents/PLAN-provider-adapter-abstraction.md).
- [x] (plan) [sprint:roadmap-reconciliation] Add explicit plan coverage for cache layer (lazy caching, TTL-based expiry) — see [PLAN-cache-layer-lazy-caching-ttl-expiry.md](.project_documents/PLAN-cache-layer-lazy-caching-ttl-expiry.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for search endpoint (`GET /v1/search`) — see [PLAN-search-endpoint.md](.project_documents/PLAN-search-endpoint.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for movie detail endpoint (`GET /v1/movies/{id}`) — see [PLAN-movie-detail-endpoint.md](.project_documents/PLAN-movie-detail-endpoint.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for TV show / season / episode detail endpoints. — see [PLAN-tv-detail-endpoints.md](.project_documents/PLAN-tv-detail-endpoints.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for image proxy endpoint (`GET /v1/images/{provider}/{path}`) — see [PLAN-image-proxy-endpoint.md](.project_documents/PLAN-image-proxy-endpoint.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for request logging for stats — see [PLAN-request-logging-for-stats.md](.project_documents/PLAN-request-logging-for-stats.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for React + Vite + Tailwind scaffold. — see [PLAN-react-vite-tailwind-scaffold.md](.project_documents/PLAN-react-vite-tailwind-scaffold.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for multi-stage Dockerfile (Node build → Python + nginx) — see [PLAN-multi-stage-dockerfile-node-build-python-nginx.md](.project_documents/PLAN-multi-stage-dockerfile-node-build-python-nginx.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for docker-compose.yml with arr_network. — see [PLAN-docker-compose-arr-network.md](.project_documents/PLAN-docker-compose-arr-network.md).
- [x] [sprint:roadmap-reconciliation] Add explicit plan coverage for no ports published to host (internal only). — see [PLAN-no-ports-published-internal-only.md](.project_documents/PLAN-no-ports-published-internal-only.md).
- [x] [sprint:roadmap-reconciliation] Add TVDB provider adapter.
- [x] [sprint:roadmap-reconciliation] Add OMDb provider adapter.
- [x] [sprint:roadmap-reconciliation] Add AniList provider adapter (anime).
- [x] [sprint:roadmap-reconciliation] Add multi-provider search (query all enabled providers, merge).
- [x] [sprint:roadmap-reconciliation] Add provider API key encryption at rest.
- [x] [sprint:roadmap-reconciliation] Add bulk metadata import (pre-cache entire library).
- [x] [sprint:roadmap-reconciliation] Add background cache refresh for frequently-accessed entries.
- [x] [sprint:roadmap-reconciliation] Add request log retention / rotation.
- [x] [sprint:roadmap-reconciliation] Add CORS lockdown (explicit allowed origins).
- [x] [sprint:roadmap-reconciliation] Add rate limiting on API endpoints.
- [x] [sprint:roadmap-reconciliation] Add HTTPS support (TLS termination or reverse proxy config).
- [x] [sprint:roadmap-reconciliation] Add input validation / sanitization on all endpoints.
- [x] [sprint:roadmap-reconciliation] Add SQL injection audit.
- [x] [sprint:roadmap-reconciliation] Add API key rate limiting (per-key request quotas).
- [x] [sprint:roadmap-reconciliation] Add Docker security best practices (non-root user, read-only fs where possible).
- [x] [sprint:roadmap-reconciliation] Add environment variable / secrets handling audit.
- [x] [sprint:roadmap-reconciliation] Add SECURITY.md for GitHub disclosure policy.
- [x] [sprint:roadmap-reconciliation] Add dependency vulnerability scanning (pip-audit, npm audit).
- [x] [sprint:roadmap-reconciliation] Expand README with setup instructions, screenshots, and API docs.
- [x] [sprint:roadmap-reconciliation] Add contributing guidelines.
- [x] [sprint:roadmap-reconciliation] Add issue templates.
- [x] [sprint:roadmap-reconciliation] Add CI/CD lint and test jobs alongside Docker build.
- [x] [sprint:roadmap-reconciliation] Add versioning strategy (semver).

## Deferred / parked roadmap items
- [x] [sprint:deferred] User accounts / multi-user — only relevant if shared externally beyond GitHub.
- [x] [sprint:deferred] Webhook notifications — notify consumers when cache is updated.
- [x] [sprint:deferred] Plugin system — let third parties add provider adapters.

## Sprint: mobile layout
Phone and tablet layout work found by comparing this UI with splitarr's mobile pass. Frontend only; each task adds or extends one focused test, and the production gate above applies before any box is ticked.

- [x] [sprint:mobile] Make poster card actions reachable on touch instead of hover-only — see [PLAN-mobile-layout.md](.project_documents/PLAN-mobile-layout.md).
- [x] [sprint:mobile] Compact the header so the three nav buttons fit a 390px phone — see [PLAN-mobile-layout.md](.project_documents/PLAN-mobile-layout.md).
- [x] [sprint:mobile] Add the iOS install metadata and safe-area insets (apple-touch-icon, theme-color, viewport-fit) — see [PLAN-mobile-layout.md](.project_documents/PLAN-mobile-layout.md).
- [x] [sprint:mobile] Raise primary controls to a 44px touch target below the md breakpoint — see [PLAN-mobile-layout.md](.project_documents/PLAN-mobile-layout.md).
- [x] [sprint:mobile] (validation: Frontend) Run `npm --prefix code/frontend test` and `cd code/frontend && npm run build`.

## Sprint: local testing
Friction from the API-key gate when testing UI changes. Context, file list and both flags: linked plan.

- [x] [sprint:testing] Accept a `?key=` bootstrap link on load, store it, and strip it from the URL — see [PLAN-local-testing-auth.md](.project_documents/PLAN-local-testing-auth.md).
- [x] [sprint:testing] Add an `AUTH_DISABLED` flag with an unauthenticated `/api/v1/auth/status` the UI reads instead of requiring a stored key — see [PLAN-local-testing-auth.md](.project_documents/PLAN-local-testing-auth.md).
- [x] [sprint:testing] Replace the UI's API-key screen with username/password login (30-day sliding session cookie) while `/api/v1/*` consumers still authenticate with keys — see [PLAN-local-testing-auth.md](.project_documents/PLAN-local-testing-auth.md).

## Sprint: navigation
The active page is React state only, so a refresh always lands on Matches. Splitarr (`HashRouter`) and Curatarr (`#view` plus `hashchange`) already keep the page; this sprint brings the same behaviour without adding a router dependency.

- [x] [sprint:navigation] Keep the current page across a refresh with hash routing — see [PLAN-hash-routing.md](.project_documents/PLAN-hash-routing.md).
- [x] [sprint:navigation] (validation: Frontend) Run `npm --prefix code/frontend test`.

## Release backlog — steps 9-12 (after all sprints)
Alpha gate: do not start this section before sprints above are complete and production verified.

- [x] [sprint:release] Stage outstanding working-tree changes (9a) — see [PLAN-sprint-release-stage-outstanding-changes-9a-create-lowercase-github-repo-metadat.md](.project_documents/PLAN-sprint-release-stage-outstanding-changes-9a-create-lowercase-github-repo-metadat.md): add `.looparr/` and `code/tailscale-data/` to `.gitignore`; verify exclusions; add root `README.md` and MIT `LICENSE`; stage project files explicitly; scan staged diff for secrets; run `node scripts/test-plan-links.js` and `npm test`; commit on `sprint/release-prep-verify-production-assets`.
- [x] [sprint:release] Create public GitHub repo `michaelpeele/metadatarr` and push `main` and `v1.0` (9) — install/authenticate `gh` if needed; `gh repo create michaelpeele/metadatarr --public`; add `origin`; fast-forward `main`; push `main`; tag `v1.0`; push tag; verify `git remote -v`, `git log origin/main`, `git tag`, `git ls-remote --tags origin`.
  - [x] Add `.looparr/` and `code/tailscale-data/` to `.gitignore` before any staging.
  - [x] Confirm `node_modules/`, `code/frontend/dist/`, `code/backend/venv/`, `data/`, `.env*`, `*.log` stay excluded via `git status --porcelain --ignored`.
  - [x] Add minimal root `README.md` (project overview, quickstart pointing at `code/README.md`).
  - [x] Add root `LICENSE` (MIT, copyright Michael Peele 2026, matching sibling repos' MIT declaration) and set `"license": "MIT"` in root `package.json`.
  - [x] Stage only project files (explicit paths): `code/README.md`, `plan.md`, `.project_documents/*`, `code/**` project files, `src/`, `scripts/`, `public/`, `.gitignore`.
  - [x] Scan `git diff --cached` for secrets, tokens, passwords, API keys, or credentials; nothing from the exclusion list may appear.
  - [x] Run `node scripts/test-plan-links.js` and `npm test`; commit on the sprint branch.
  - [x] Install `gh` (project package manager) and authenticate if missing; fall back to manual repo creation + PAT remote if auth fails.
  - [x] Create repo `michaelpeele/metadatarr` (lowercase, public per the user's answer).
  - [x] Add `origin` remote and fast-forward local `main` to the sprint branch tip.
  - [x] Push `main`; tag `v1.0` on `main`; push the tag.
  - [x] Verify `git remote -v`, `git log origin/main`, `git tag`, and `git ls-remote --tags origin` show the lowercase repo and `v1.0` pushed.
  - [x] Record remote URL and tag in the handoff and `.project_documents/PROGRESS.md`.
- [x] [sprint:release] Publish multiarch Docker image — see [fully mapped plan](.project_documents/PLAN-sprint-release-publish-multiarch-docker-image-see-plan-multiarch-docker-md-proje.md) and source [multiarch Docker plan](.project_documents/PLAN-multiarch-docker.md).
  - [x] Add `.github/workflows/docker-publish.yml` ported from `~/ai-project/looparr/.github/workflows/docker-publish.yml`: image `ghcr.io/michaelpeele/metadatarr`, `linux/amd64` on `ubuntu-latest` + `linux/arm64` on `ubuntu-24.04-arm`, triggers `v*` tags + `workflow_dispatch` (input tag, default `v1.0`), tags = exact ref tag + `latest` only (no semver/SHA aliases), MetaDatarr OCI labels, build `context: code` for `code/Dockerfile`, push-by-digest with GHA cache, merge job via `docker buildx imagetools create` and inspect grepping both platforms.
  - [x] Validate the workflow YAML parses; run `node scripts/test-plan-links.js` and `npm test`; commit and push to `main` (install/authenticate `gh` if needed).
  - [x] Publish the image for the existing tag: `gh workflow run docker-publish.yml -f tag=v1.0` and watch the run to green; on arm64 failure, apply and record `code/Dockerfile` changes (pre-authorized) and re-run.
  - [x] Verify `docker buildx imagetools inspect ghcr.io/michaelpeele/metadatarr:v1.0` lists `linux/amd64` and `linux/arm64`, and `latest` exists.
  - [x] Make the GHCR package public and confirm an anonymous `docker pull` works.
  - [x] Add the workflow status badge, `docker pull` command, and package link to root `README.md`; commit and record evidence in `.project_documents/PROGRESS.md`.
- [x] [sprint:release] Link GitHub repo and Docker package in Looparr — see [fully mapped plan](.project_documents/PLAN-sprint-release-link-github-repo-and-docker-package-in-looparr-see-plan-looparr-l.md) and source [Looparr links plan](.project_documents/PLAN-looparr-links.md).
- [x] (plan) [sprint:release] Inspect existing linked Looparr projects through the API and record the stored form of `githubRepoUrl` and `dockerRepoUrl`.
- [x] Locate the MetaDatarr project record and capture its project ID and current link fields.
- [x] PATCH only `githubRepoUrl` (`https://github.com/michaelpeele/metadatarr`) and `dockerRepoUrl` (linked-repo convention for `ghcr.io/michaelpeele/metadatarr`) through the Looparr API.
- [x] GET the MetaDatarr project after PATCH and confirm both values persisted exactly.
- [x] Run `node scripts/test-plan-links.js`; leave rendered button verification to step 12.
- [x] (plan) [sprint:release] Verify Looparr card icon and both buttons — see [fully mapped plan](.project_documents/PLAN-sprint-release-verify-looparr-card-icon-and-both-buttons-see-plan-looparr-card-i.md) and source [card icon plan](.project_documents/PLAN-looparr-card-icon.md).
- [x] (plan) [sprint:release] Execute the step 12 verification: confirm the icon file locations, the stored button URLs, and curl both generated links; record evidence and tick the subtasks below.
- [x] Verify icon file locations: `code/frontend/public/favicon.svg` and `code/frontend/dist/favicon.svg` exist, and both `index.html` files reference `/favicon.svg` (file-presence evidence only; no hash, no browser check).
- [x] Verify survivability read-only: `code/frontend/vite.config.js` keeps the default `publicDir` (build copies `public/` into `dist/`) and `code/Dockerfile` copies `/frontend/dist` to `/var/www/html`; do not run a rebuild or promotion.
- [x] GET `http://127.0.0.1:4188/api/state` and confirm the MetaDatarr project still stores `githubRepoUrl` = `https://github.com/michaelpeele/metadatarr` and `dockerRepoUrl` = `https://github.com/users/michaelpeele/packages/container/package/metadatarr`.
- [x] curl the GitHub repo URL and the Docker package-page URL (`curl -L`, record HTTP status; expected 200) and record the evidence; report and leave unchecked anything that fails — no fixes in this step.
- [x] Run `node scripts/test-plan-links.js` after the plan edit; append the recorded evidence to `PROGRESS.md`.
- [x] Add a description to the repo and package of what metadatarr is
