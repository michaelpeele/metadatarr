# Build standing test suite — implementation plan

Status: planned.
Sprint task: [sprint:tests] Build standing test suite — see [PLAN-develop-tests.md](PLAN-develop-tests.md).
Directive: [PROMPT-develop-tests.md](PROMPT-develop-tests.md). Gaps: [PENDING_TESTS.md](PENDING_TESTS.md).

## Decisions (from clarifying answers)

1. **Baseline kept.** The existing passing suite is the baseline. All eleven `scripts/test-*.js` files already fit the `test-<concern>.js` naming convention, so they are preserved, documented, and extended — not rebuilt.
2. **Migrate backend to pytest.** Convert `code/backend/tests/test_health.py` and `test_backend_contract.py` from `unittest` classes to pytest-style test functions. Update root `package.json` scripts to `python3 -m pytest code/backend/tests -v`.
3. **Add runtime tests.** Add backend runtime tests with FastAPI `TestClient` against a temp SQLite DB, and frontend DOM/integration tests with Vitest + jsdom + Testing Library. Keep the existing static/offline checks as the fast first layer.
4. **PENDING_TESTS gaps are in scope.** Each gap area becomes one individual checklist task in `plan.md` and one focused test file here.

## Design

Three test layers, all wired into the root `npm test` chain:

1. **Static/offline layer (existing, kept).** Node scripts asserting source text and stubbed `fetch`/`localStorage` contracts. Fast, no dependencies to install.
2. **Backend runtime layer (new).** Pytest suites that start the real FastAPI app via `TestClient` with a temp SQLite database (env-overridden `DATABASE_URL` or dependency override), covering auth, sources, matches, settings end to end. No network, no live secrets, no production writes.
3. **Frontend runtime layer (new).** Vitest + jsdom + `@testing-library/react` suites under `code/frontend/tests/`, rendering real components with `api.js` stubbed at `fetch` level, covering key flows, poster grid filters, settings, 401-to-setup redirect, and responsive layout classes.

Each concern remains one focused file; each registers as `test:<concern>` in root `package.json` and appends to the `test` chain.

## File map

Existing (baseline, preserved):
- `scripts/test-plan-links.js`, `test-icon.js`, `test-api-prefix.js`, `test-route-coverage.js`, `test-settings-contract.js`, `test-health-route.js`, `test-key-flows.js`, `test-poster-grid.js`, `test-ui-descriptions.js`, `test-workflow.js`, `test-production-gate.js`.
- `code/backend/tests/test_health.py`, `test_backend_contract.py` (converted to pytest).
- `package.json` — root test chain.

New / modified:
- `code/backend/requirements-dev.txt` (or `requirements.txt` dev section) — `pytest`, `pytest-asyncio`, keep `httpx` for TestClient.
- `code/backend/tests/conftest.py` — temp-DB fixture, TestClient fixture, seeded API key fixture.
- `code/backend/tests/test_runtime_auth.py` — 401 without key, 401 revoked key, rotate invalidates old, status active flag, key masking.
- `code/backend/tests/test_runtime_sources.py` — source CRUD, items endpoint, filters, validation errors.
- `code/backend/tests/test_runtime_matches.py` — match create/delete, unmatch, list filters, duplicate match prevention.
- `code/backend/tests/test_runtime_settings.py` — GET/PATCH settings, masked `tmdb_api_key`, cache cleanup `deleted_count`, purge and purge-by-type, TTL expiry and cache-hit behavior where testable without TMDB (stubbed metadata service).
- `code/backend/tests/test_runtime_metadata.py` — search cache miss vs hit, movie/TV/season/episode detail caching, image proxy content-type (TMDB service stubbed).
- `code/frontend/package.json` — devDependencies: `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/user-event`; `test` script = `vitest run`.
- `code/frontend/vitest.config.js` — jsdom environment.
- `code/frontend/tests/setup.js` — `fetch`/`localStorage` stubs shared by suites.
- `code/frontend/tests/key-flows.test.jsx` — generate/rotate/revoke/validate, invalid key rejected, 401 clears to setup.
- `code/frontend/tests/poster-grid.test.jsx` — All/Matched/Unmatched + type + source filters, unmatch, error/retry.
- `code/frontend/tests/settings.test.jsx` — key actions, provider key save + test connection, cache stats and purge.
- `code/frontend/tests/responsive.test.jsx` — mobile (1–2 columns, tap targets, collapsible nav) and tablet (2–4 columns, modal fit) class/behavior assertions at 320–576px and 768–1024px breakpoints.
- `package.json` — new scripts: `test:backend-runtime`, `test:frontend-dom`, plus the pytest migration change and any new per-concern scripts.
- `.project_documents/PENDING_TESTS.md` — check boxes as tests land.

## Ordered steps

1. **Baseline documentation.** Record the eleven existing Node scripts and the two backend test files as the preserved baseline (this document).
2. **Pytest migration.** Add pytest deps; convert `test_health.py` and `test_backend_contract.py` to pytest functions (asserts, parametrize where repetitive); switch `test` and `test:backend-contract` to `python3 -m pytest code/backend/tests -v`. Confirm old `unittest discover` invocation is gone.
3. **Backend runtime fixtures.** Create `conftest.py` with temp SQLite DB (tmp_path + `DATABASE_URL` override), seeded `INITIAL_API_KEY`, and TestClient fixture.
4. **Backend runtime suites.** Write `test_runtime_auth.py`, `test_runtime_sources.py`, `test_runtime_matches.py`, `test_runtime_settings.py`, `test_runtime_metadata.py` (TMDB stubbed at the service boundary).
5. **Frontend runtime tooling.** Add Vitest/jsdom/Testing Library to `code/frontend`, add `vitest.config.js` and `tests/setup.js`.
6. **Frontend runtime suites.** Write `key-flows.test.jsx`, `poster-grid.test.jsx`, `settings.test.jsx`, `responsive.test.jsx`.
7. **Register everything.** Add `test:backend-runtime`, `test:frontend-dom`, and per-concern scripts to root `package.json`; append in dependency order (static first, then backend runtime, then frontend DOM).
8. **Gap closure.** For each PENDING_TESTS area above, land the focused test, then tick the corresponding `PENDING_TESTS.md` box and the `plan.md` task.
9. **Validation.** Run each focused script, each layer, then full `npm test`. Update PENDING_TESTS.md "Current Status".

## Tests (mapping PENDING_TESTS gaps)

| Concern | File | Covers |
|---|---|---|
| Plan links / icon / api prefix / route coverage / settings contract / health route / key flows / poster grid / ui descriptions / workflow / production gate | existing `scripts/test-*.js` | kept baseline |
| Health | `test_health.py` (pytest) | sole `/health`, no `api/health.py` |
| Backend contract | `test_backend_contract.py` (pytest) | routes, auth, settings method, masking |
| Auth runtime | `test_runtime_auth.py` | 401 missing key, 401 revoked, rotate invalidates old, mask |
| Sources runtime | `test_runtime_sources.py` | CRUD, items, filters, register→items appear |
| Matches runtime | `test_runtime_matches.py` | create/delete, unmatch, duplicate prevention, filters |
| Settings runtime | `test_runtime_settings.py` | GET/PATCH, mask, cleanup count, purge, purge-by-type, TTL |
| Metadata runtime | `test_runtime_metadata.py` | search miss/hit + cache header, detail caching, image proxy |
| Frontend key flows | `key-flows.test.jsx` | generate/rotate/revoke/validate, 401 → setup |
| Frontend poster grid | `poster-grid.test.jsx` | filters, unmatch, error/retry |
| Frontend settings | `settings.test.jsx` | key actions, provider save+test, cache stats/purge |
| Frontend responsive | `responsive.test.jsx` | mobile + tablet layout behaviors |
| Docker | deferred to sprint:release-prep unless cheap — container build/network/no-host-ports checks added as `scripts/test-docker.js` if runnable offline | build config assertions |

## Acceptance criteria

- [ ] Backend tests run and pass via `python3 -m pytest code/backend/tests -v`; no `unittest` classes remain in `code/backend/tests`.
- [ ] Backend runtime suites exercise the real FastAPI app with a temp DB; no production DB path touched.
- [ ] Frontend runtime suites run and pass via `npm --prefix code/frontend test` (Vitest, jsdom).
- [ ] Every focused test (existing and new) has a `test:<concern>` root script and appears in the root `npm test` chain.
- [ ] Every PENDING_TESTS checklist item that this sprint covers is ticked or explicitly moved to a later sprint with a note.
- [ ] `npm test` passes end to end.
- [ ] No test depends on live secrets, network, or production writes.
- [ ] README or directive documents how to add a new focused test.

## Risks

- **TestClient + async SQLAlchemy**: app uses `aiosqlite`; fixture must override DB before app startup or use dependency overrides — verify `database.py` reads `DATABASE_URL` at import vs request time.
- **bcrypt/passlib in test env**: seeding API keys requires the same hashing path; pin behavior in `conftest.py`.
- **TMDB coupling**: metadata endpoints hit the network; stub at `services/metadata.py` boundary, never at HTTP.
- **React component coupling**: components may import Vite-specific env; jsdom setup may need `import.meta.env` shims.
- **Install risk**: pytest/vitest installs may be blocked by network policy; if so, document the blocker and stop at that step rather than weakening the suite.
- **Suite time**: runtime layers slow the chain; keep static layer first so failures surface fast.
- **Docker tests may require the daemon**; keep them config-assertion only or defer.
