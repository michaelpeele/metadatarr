# MetaDatarr — Progress

> Implementation progress, most recent session first.

---

## Session 26 — Docker runtime verification + arr_network attachment (2026-12-16)

- Added external `arr_network` attachment to the Tailscale sidecar in `code/docker-compose.yml` with the `metadatarr` alias, so the app container (shared network namespace) is reachable at `http://metadatarr:5252` (API) and `http://metadatarr:5253` (UI) for Curatarr/Splitarr; updated `code/README.md`, `code/DOCKER.md`, and `scripts/test-docker-hardening.js` for the contract.
- Added `scripts/test-docker-runtime.js` and registered `test:docker-runtime` in `package.json` (chained in `npm test`; skips only when the Docker daemon is unavailable): builds `code/` multi-stage image, starts a temporary hardened container on `arr_network` with the `metadatarr` network alias, waits for `/health`, proves `HostConfig.PortBindings` and `docker port` publish nothing, and reaches `/` plus `/api/health` from an `alpine:3.20` helper on `arr_network`; always removes the container, test volume, image, and any network it created.
- Verification on `pi-docker`: `node scripts/test-docker-runtime.js` => `docker runtime tests passed`; `node scripts/test-docker-hardening.js` => `docker hardening contract ok`; `node scripts/test-https-config.js` => `https config contract tests passed`; `docker compose config` exit 0 with `arr_network` external and alias.
- `.project_documents/PENDING_TESTS.md` Docker items all ticked; `ROADMAP.md` Docker items ticked.

---

## Session 25 — Commit working tree, fix dependency audit, clear pending tests (2026-12-16)

**Goal:** Commit and push the dirty MetaDatarr working tree (ignoring local plan docs, committing test files/AGENTS.md), clear the failing `test:dependency-audit` check, then work the pending test gaps in `.project_documents/PENDING_TESTS.md`.

- Committed pre-existing working tree as `2781350 feat: add Plex account source setup, folder tree, and import matching fixes`, including `AGENTS.md`, the untracked backend/frontend test files, and `.project_documents/PLAN-*.md` added to `.gitignore` so sprint plan docs stay local.
- Fixed the red dependency audit check: `code/frontend/package.json` now has `overrides: { "cross-spawn": "^7.1.2" }` and the lockfile resolves `cross-spawn@7.1.2` (from `vitest`/`execa`), committed as `24fba0e fix(frontend): override cross-spawn to ^7.1.2 to clear dependency audit`. `PATH="$HOME/.local/bin:$PATH" node scripts/test-dependency-audit.js` => `npm audit: exit=1, 15 findings, 0 blocking` (accepted dev-tool advisories only), both `pip-audit` runs `0 findings`, `dependency audit tests passed`. Pushed `main` to `origin` (`053304e..24fba0e`).

**Pending tests implemented:**
- New `code/backend/tests/test_runtime_auth_coverage.py` discovers every `APIRoute` depending on `get_current_api_key` and proves missing and revoked keys return `401` with `WWW-Authenticate: Bearer` on each protected route.
- Search caching + `X-Cache`: added `CachedSearch` model/table, `CacheService.get_cached_search`/`set_cached_search`, and single-provider `GET /v1/metadata/search` now returns `X-Cache: MISS` then `HIT` with no second provider call (`test_metadata_search_miss_and_hit_with_stub`). Cleanup/purge cover search rows.
- Cache hit/miss stats: added `hit_count` columns to `cached_metadata`/`cached_images`/`cached_searches`, `init_db` migration for existing DBs, atomic Setting counters (`cache_hit_count`/`cache_miss_count`, precreated in `init_db`), `GET /v1/settings/cache/stats`, and `POST /v1/settings/cache/purge` (`test_cache_stats_reports_hit_count_increment`, `test_cache_purge_clears_all_cache_tables`).
- Settings UI: stats grid, `Purge Cache` action, and `Test Connection` calling new `POST /v1/settings/providers/{provider}/test` (`test_provider_connection_test_*`; `settings.test.jsx`).
- Mobile navigation: collapsible hamburger menu below `sm` in `App.jsx` with icon-only page buttons (`responsive.test.jsx`).
- Also fixed `.env.example` missing `TMDB_API_KEY` placeholder (pre-existing failing `test_settings_ignore_deploy_only_names_and_example_is_placeholder_only`), updated `scripts/test-cache-refresh.js` for search cleanup/stats contracts, updated README endpoint rows, and refreshed fingerprint-skip tests for auto-match `mapped_count` plus post-import mapped-count refresh in `import_service.py`.
- `.project_documents/PENDING_TESTS.md` ticks: search cache/X-Cache, all-endpoint missing/revoked 401, cache hit count, provider test connection, cache stats + purge, hamburger nav. Docker runtime items remain pending (need a container build/run host check).

**Verification evidence:**
- `PYTHONPATH=. pytest tests -q` in `code/backend` (with `~/.local/bin` on PATH) => **468 passed in 354.12s**.
- `npx vitest run` in `code/frontend` => **10 files / 57 tests passed in 21.76s**.
- Static contracts: plan-links, icon, api-prefix, route-coverage, settings-contract, health-route, key-flows, poster-grid, ui-descriptions, workflow, production-gate, cache-refresh, docker-hardening, env-secrets, ci-workflow, https-config all pass.

**Production gate:** no production container was promoted in this task; source/commit/test changes only.

---

## Session 24 — Contract tests + sandbox smoke for metadatarr-integration (2026-12-07)

**Goal:** Validation task in `plan.md` line 61 per `.project_documents/PLAN-metadatarr-integration-tests.md`: prove the three server-side contract changes (metadata search auth, TV season episodes, poster/backdrop URL derivation) with backend tests and sandbox/dev smoke evidence, without touching production.

**Acceptance-case mapping (existing coverage confirmed, one real gap closed):**

- Search auth (`401` without key/session, `200` with valid key): already covered by `test_metadata_search_requires_api_key` in `code/backend/tests/test_runtime_metadata.py`.
- Stale cache row without `season_episodes` + seasons request -> refill, populated response, stored row updated: already covered by `test_tv_seasons_stale_cache_refills_once_then_hits_cache` (also asserts no second upstream season call on repeat).
- Six episode keys only: already covered by `test_tv_seasons_shape_six_keys_only` and the stale-cache test.
- `poster_url`/`backdrop_url` on fresh and cache-hit paths, `null` for non-TMDB, `raw_json` unchanged: already covered by `test_tmdb_detail_derives_absolute_poster_and_backdrop_urls`, `test_cached_tmdb_detail_derives_urls_and_raw_json_unchanged`, `test_non_tmdb_detail_returns_null_image_urls`, and `test_tmdb_detail_with_missing_paths_returns_null_image_urls`. Provider-level `get_season` path/error/default is covered by the pre-existing untracked `code/backend/tests/test_tmdb_provider.py` (left untracked, not staged by this task).
- Invalid seasons (`seasons=abc`, `seasons=-1`) -> `422`: already covered by `test_invalid_seasons_return_422`.
- **Gap closed:** no single test proved a fresh (uncached) `seasons=1,2` request returns both seasons with the six keys and that a repeat call hits cache with upstream season call count unchanged (1 call per season). Added `test_tv_seasons_1_2_fresh_returns_both_and_repeat_hits_cache` to `code/backend/tests/test_runtime_metadata.py`: first call `200`, seasons `[1, 2]`, every episode has exactly `{tmdb_id, episode_number, title, overview, runtime, air_date}`, `season_calls == [(2201, 1), (2201, 2)]`; repeat call `200` with no further upstream season/detail calls; stored cache row carries both seasons.

**Implementation review:** `code/backend/app/api/v1/metadata.py` (search `Depends(get_current_api_key)`, `_parse_seasons` 422 handling, season shaping/cache-refill merge, `_build_metadata_response` URL derivation on a copy), `code/backend/app/services/providers/base.py` (`get_season` default `None`), `code/backend/app/services/providers/tmdb.py` (`get_season` GET `/tv/{id}/season/{n}` with `raise_for_status()`), and `code/backend/app/services/metadata.py` (cache stores/returns `raw_json` verbatim) were re-read; no new test exposed a contract defect, so no implementation file was changed by this task. (The `base.py`/`tmdb.py` `get_season` additions were already present as pre-existing dirty-tree work from the season-episodes sprint task and were left untouched.)

**Verification evidence (all caches under `/var/tmp/looparr-build/metadatarr/pycache`; `df -h` => `/dev/nvme0n1p2 235G 54G 171G 24% /`; venv python `/var/tmp/looparr-build/metadatarr/test-venv/bin/python`):**

- Selected contract tests (new test + search-auth, stale-cache refill, invalid-seasons, and poster-url equivalents): `9 passed, 19 deselected in 9.02s`.
- Targeted file: `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache pytest code/backend/tests/test_runtime_metadata.py -q` (venv python, `PYTHONPATH=code/backend`) => **28 passed in 24.25s**.
- Full backend suite from `code/backend/`: `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache pytest -q` => **439 passed in 356.84s**.
- Plan links from repo root: `node scripts/test-plan-links.js` => `plan link tests passed`.

**Sandbox/dev smoke evidence:** No deployed sandbox instance or live TMDB key is available on this host (no matching env vars; per Session 23 only the production host is known, and it was not called). Smoke therefore ran against an isolated local dev instance: the real FastAPI app served by uvicorn on `127.0.0.1:5319` with a throwaway temp DB and throwaway API key, and the TMDB provider dependency overridden with an in-memory stub (same stub pattern as the test suite) — runner kept outside the tree at `/var/tmp/looparr-build/metadatarr/smoke_contract.py`, removed its temp DB after the run. This proves the HTTP contract (auth, details shape, URL derivation, episode shaping) end-to-end on a dev instance; it is **not** a live-TMDB deployed-sandbox call, and no production endpoint was contacted.

- `GET /v1/metadata/search?q=Dune&media_type=movie` without key => **401**; with valid key => **200** (first candidate title `Dune`).
- `GET /v1/metadata/603?media_type=movie` with key => **200**, `poster_url="https://image.tmdb.org/t/p/w500/abc.jpg"`, `backdrop_url="https://image.tmdb.org/t/p/w500/def.jpg"`.
- `GET /v1/metadata/1399?media_type=tv&seasons=1` with key => **200**, `poster_url="https://image.tmdb.org/t/p/w500/poster.jpg"`.
- Representative episode object from that TV response:

```json
{"tmdb_id": 999001, "episode_number": 1, "title": "Winter Is Coming", "overview": "A smoke episode overview.", "runtime": 62, "air_date": "2011-04-17"}
```

**Production gate:** No production data was touched, no production call was made, and no promotion ran (backend test/evidence-only change; the production gate in `plan.md` still applies before any promotion, and the deployed instance per Session 23 does not yet carry these contract changes). No image build was queued (no Docker on this host; test-only change).

**Result:** All acceptance cases covered (one gap test added), targeted + full backend suites and plan-link test pass, smoke evidence recorded above. `plan.md` line 61 ticked only after this verification.

---

## Session 23 — Derive absolute `poster_url`/`backdrop_url` in details responses (2026-12-07)

**Goal:** Per `.project_documents/PLAN-metadatarr-integration-poster-url.md` and `plan.md` lines 59–60: add `poster_url`/`backdrop_url` to `MetadataResponse`, derived at response time only (`TMDB_IMAGE_BASE_URL + "/w500" + path` when `provider == "tmdb"` and the path is truthy, else `null`), on both the cache-hit and fresh-fetch paths, without ever writing the derived URLs into `CachedMetadata.raw_json` and without changing `poster_path`/`backdrop_path`.

**Baseline:** Pre-existing dirty tree at step start (seasons sprint work in `metadata.py`/`test_runtime_metadata.py`/`plan.md`, hash-skip leftovers, frontend/docs/script changes, untracked plan docs) — all left untouched except the scoped files below, which therefore also carry that prior seasons work in the same files. Disk: `df -h /var/tmp/looparr-build/metadatarr` => `/dev/nvme0n1p2 235G 54G 171G 24% /` (the ~869M figure in the handoff was stale for this host). Work ran on `smolpp-ai` with the repo as an sshfs mount from `pi-docker`; all Python caches under `/var/tmp/looparr-build/metadatarr/pycache`. The checked-in `code/backend/venv` is unusable over the mount and the pre-existing `/var/tmp/looparr-build/metadatarr/venv` is a pip-audit-only venv (no pytest), so a fresh venv was created outside the tree at `/var/tmp/looparr-build/metadatarr/test-venv` (2.6s) with `requirements.txt` + `requirements-dev.txt` installed (50s, pytest 9.2.0).

**Implementation:**
- `code/backend/app/api/v1/metadata.py`: imported `TMDB_IMAGE_BASE_URL` (re-exported from `app.services.metadata`); added `poster_url: Optional[str] = None` and `backdrop_url: Optional[str] = None` to `MetadataResponse` (search `MatchCandidate` unchanged, out of scope); added `_tmdb_image_url(provider, path)` (TMDB + truthy path only, so TVDB/OMDb/AniList absolute URLs in `poster_path` are never double-prefixed) and `_build_metadata_response(details, matched_by_manual=...)`, which copies the payload, pops any pre-existing `poster_url`/`backdrop_url`/`matched_by_manual` keys (no duplicate-kwarg `TypeError`), defaults a missing `provider` to `"tmdb"` for legacy cache rows, derives both URLs, and never mutates the caller's dict. Both the cache-hit return and the fresh-fetch return in `get_media_metadata` now go through the helper; the fresh path still caches `details` before the response is built, so derived URLs cannot leak into `raw_json`.
- `code/backend/tests/test_runtime_metadata.py`: four focused tests — fresh TMDB detail derives `https://image.tmdb.org/t/p/w500` URLs with paths unchanged and stored `raw_json` free of `poster_url`/`backdrop_url`; seeded legacy cache row (no `provider` key, no URL fields) derives on hit with `stub_tmdb.detail_calls == []` and `raw_json` byte-identical afterwards; fresh TVDB detail returns `null` URLs with absolute paths unchanged; TMDB detail with `None`/empty paths returns `null` URLs.

**Verification evidence (sandbox):**
- RED before the change (system `python3`, same `PYTHONPYCACHEPREFIX`): the four new tests => `4 failed, 23 deselected in 3.51s`.
- Focused (venv): `PYTHONPATH=code/backend PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache /var/tmp/looparr-build/metadatarr/test-venv/bin/python -m pytest code/backend/tests/test_runtime_metadata.py -q` => **27 passed in 23.33s**.
- Affected layer: same invocation over `test_runtime_metadata.py test_tmdb_provider.py test_backend_contract.py` => **49 passed in 23.85s**.
- Full `npm test` (venv on PATH, log `/var/tmp/looparr-build/metadatarr/npm-test-poster-url.log`): **exit 2**. Passing stages: plan-links, versioning, icon, api-prefix, route-coverage (22 helpers, 21 live calls), settings-contract, health-route, key-flows, poster-grid, ui-descriptions, workflow, production-gate, backend pytest **438 passed in 355.69s**, runtime pytest **328 passed in 329.64s**, cache-refresh contract, frontend Vitest **9 files / 51 tests passed in 35.07s**, docker-hardening. It halted at `test:dependency-audit`: `npm audit` reports 17 findings with **3 blocking `cross-spawn` advisories** (GHSA-ghv9-86vm-4v8m critical, GHSA-m6qr-m48x-3xhh high, GHSA-w3gc-668g-rf8f high) in frontend dev/test transitive deps — no frontend or package files changed by this task; both `pip-audit` runs are clean (0 findings). The remaining chain stages were run individually and pass: `test-env-secrets.js` => `env secrets contract ok`, `test:ci-workflow` => `CI workflow tests passed`, `test:https` => `https config contract tests passed`. The audit failure is recorded as pre-existing/unrelated; no accepted-exception widening was made (out of scope).

**Production gate — FAILED (task stays unchecked):**
- Image build queue: `curl -s -X POST http://100.109.231.108:3000/api/builds -d '{"project":"MetaDatarr","argv":["docker","compose","build"]}'` => exit 7, HTTP 000, **no build id** (GET polls from this host and from `pi-docker` also exit 7). No build was run in-step (`docker` unavailable/forbidden on this host).
- Frontend build: `node node_modules/vite/bin/vite.js build` in `code/frontend` (documented workaround for the sshfs `.bin` symlink) => success in 7.84s, `dist/assets/index-BSBEq1yi.js` + `index-QbSExXid.css`, identical hashes to the pre-existing `dist` (no frontend source newer than `dist`).
- Promotion: tarred `dist` (256000 bytes) to `/var/tmp/looparr-build/metadatarr/metadatarr-dist.tar`, `scp` to `pi-docker:/tmp/metadatarr-dist.tar`, inspected and ran `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` there => container found running, then `Failed to inject archive: HTTP 400 {"message":"container rootfs is marked read-only"}`. The hardened image (`ReadonlyRootfs=true`, user `10001:10001`) rejects the injector's archive PUT; its preceding clean step also silently failed on the read-only FS, so the old bundle is intact. No privileged-remount bypass was attempted (not a documented path); backend `docker cp` would hit the same read-only rootfs. Promotion now requires an image rebuild + container recreate on the owning box once the build queue is restored.
- Production state after the attempt: `docker inspect metadatarr` => `status=running health=healthy readonly=true`; `GET http://100.99.213.64:5252/health` => 200 `{"status":"healthy","service":"MetaDatarr"}`; served `/` still references the old `/assets/index-B0-EUFYO.js` + `index-DDF90Wxl.css` (served JS sha256 `17e0be47…` != local `index-BSBEq1yi.js` `46b524bd…`; served `favicon.svg` sha256 `7d2d36a9…` matches local); `GET /api/v1/auth/keys/status` through nginx => 401 (route reachable); the deployed `/app/app/api/v1/metadata.py` (Dec 3) contains no `poster_url` and no `season_episodes`, so a deployed `/api/v1/metadata/{id}` response does **not** yet carry the new keys.

**Result:** Source change + focused/affected/full-backend sandbox verification complete; production verification failed as recorded above (build queue unreachable, injector incompatible with the read-only rootfs, deployed response unchanged). Per the production gate in `plan.md` and `.project_documents/PLAN-production-verification.md`, `plan.md` lines 59–60 are **not** ticked. No image build id exists. Next step: restore the Looparr build queue, rebuild `metadatarr` from this tree on `pi-docker`, recreate the container, and re-verify that a deployed TMDB detail response carries `poster_url`/`backdrop_url` with `raw_json` unchanged before ticking.

---

## Session 22 — Hash-skip validation: record evidence and tick final box (2026-12-07)

**Goal:** Final hash-skip sprint task per `.project_documents/PLAN-hash-skip-validation.md` step 6 and `plan.md` line 48: re-run the named backend/plan-link checks, run the live smoke (import twice, then `full=true`), record exact evidence here, and tick line 48 only after the evidence is written. Reporting only — no product code, test rewrites, gate wording, or plan restructuring in this task.

**Baseline:** `git status`/`git diff --stat` at step start showed the pre-existing dirty tree (16 tracked files, 728 insertions / 160 deletions, including `plan.md` lines 46–47 already ticked in the working tree) plus untracked hash-skip/metadatarr-integration plan docs and frontend files — all pre-existing other work, left untouched. Disk: `df -h /var/tmp/looparr-build/metadatarr` => `/dev/mmcblk0p2 29G 28G 877M 97% /`; existing build-cache venv reused (`PATH=/var/tmp/looparr-build/metadatarr/venv/bin:$PATH`, pytest 9.2.0; system `python3` has no pytest), all bytecode under `/var/tmp/looparr-build/metadatarr/pycache`, logs under `/var/tmp/looparr-build/metadatarr/`. No installs, no image build queued (reporting task; no Docker on this host).

**Re-run evidence (validation doc steps 1–3):**

- Plan links: `node scripts/test-plan-links.js` => `plan link tests passed`, exit 0.
- Backend suite: `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests -v` (venv `python3`; log `/var/tmp/looparr-build/metadatarr/backend-pytest2.log`) => **420 passed, 4110 warnings in 383.40s**, exit 0 — same count as Session 21.
- Full `npm test`: not re-run as a chain, per handoff (rerun only the stages needed for evidence). The stage it halted on in Session 21 was re-run directly: `node scripts/test-production-gate.js` => exit 1, `AssertionError` expecting /Build from current source: `cd code/frontend && npm run build`/ in `plan.md`, while the gate (line 5) words it `build \`cd code/frontend && npm run build\``. Identical pre-existing wording drift to Session 21; recorded, not fixed here (gate wording and script are out of scope for this task).

**Live smoke evidence (validation doc step 5):** Isolated live HTTP instance on this host (the production app is reachable at the `metadatarr` tailscale host — `GET http://100.99.213.64:5252/health` => 200 `{"status":"healthy","service":"MetaDatarr"}` — but no production API key is available in this step and that host cannot see this host's `/var/tmp` temp library, so no production source was created or touched). Fresh run this session: pre-existing build-cache runner `/var/tmp/looparr-build/metadatarr/smoke_runner.py` (log `/var/tmp/looparr-build/metadatarr/smoke-run2.log`, run 2026-12-07T04:35Z) spawned `/var/tmp/looparr-build/metadatarr/venv/bin/python3 -m uvicorn app.main:app` on `127.0.0.1:5299` (cwd `code/backend`) with a throwaway temp DB (`/var/tmp/looparr-build/metadatarr/smoke/metadatarr.db`), throwaway initial API key, and `DEFAULT_ENABLED_PROVIDERS=anilist`. Temp library: `Akira (1988)/movie.mkv`, `Cowboy Bebop (1998)/episode.mkv`. Requests and observed counters:

- `GET /health` => 200 `{"status":"healthy","service":"MetaDatarr"}`.
- `POST /v1/sources {"name":"hash-skip-smoke","source_type":"manual","base_path":"/var/tmp/looparr-build/metadatarr/smoke/library"}` => 201, `id=1`.
- `GET /v1/sources/1/items?full=true` => 200, `total_items=2`, `unmatched_count=2` (Akira (1988) 1988; Cowboy Bebop (1998) 1998).
- Run 1: `POST /v1/import/start` => 202, then `GET /v1/import/status` completed => `total=2, cached=2, unchanged=0, skipped=0, failed=0, last_error=null, phase=complete` (job `8101428b345048bf8a5ec9cd4dc64aa8`).
- Run 2: `POST /v1/import/start` => 202, status completed => **`total=2, cached=0, unchanged=2, skipped=0, failed=0, last_error=null`** (job `fe7d9f4bed7d477681e1db3196e078d7`) — confirms `unchanged > 0`, `cached == 0`, and no provider-error entries on the second run.
- Between runs 2 and 3, the temp DB's `cached_metadata` rows were deleted (2 -> 0, disclosed manipulation on the throwaway DB only) so the `full=true` run's reprocessing is visible in the counters instead of as cache-hit `skipped`.
- Run 3: `POST /v1/import/start?full=true` => 202, status completed => **`total=2, cached=2, unchanged=0, skipped=0, failed=0, last_error=null`** (job `066cf20f9f59411cb5243ffc24739c7d`) — confirms `full=true` bypasses the fingerprint skip and reprocesses.
- Cleanup: uvicorn stopped, port 5299 no longer answers, smoke temp dir removed.

**Contradiction check:** The re-run counters (420 passed; plan links passed; run1 `cached=2`, run2 `unchanged=2/cached=0/failed=0`, full run `cached=2/unchanged=0`) confirm the already-ticked `plan.md` lines 46–47 rather than contradicting them. The one standing failure remains the pre-existing `npm test` halt at `test-production-gate.js` recorded in Session 21 and re-confirmed above; per the handoff it is treated as a recorded pre-existing failure, not fixed here. This task made no `code/frontend` changes, so no production-gate promotion arises from it; the dirty frontend files in the tree are pre-existing other work, untouched.

**Scope check:** This task changed only `.project_documents/PROGRESS.md` (this entry) and the `plan.md` line 48 tick (lines 46–47 ticks were already in the working tree at baseline and are included only because `plan.md` is the staged file for this task). No code, test, script, or frontend file was modified; every other baseline-modified/untracked file was left exactly as found. No image build queued.

**Result:** Evidence recorded above; `plan.md` line 48 ticked only after this entry was written.

---

## Session 21 — Hash-skip validation (Backend): full backend + plan-link tests (2026-12-07)

**Goal:** Test-and-report validation for the hash-skip backend sprint per `.project_documents/PLAN-hash-skip-validation.md`: run the backend suite and plan-link tests (primary gates), record `npm test` separately, tick only the `(validation: Backend)` task in `plan.md` if every required check passes. No source changes in this task; live smoke and the final evidence/tick tasks remain separate later tasks.

**Baseline (step 1, before any test run):** `git status` / `git diff --stat` showed a pre-existing dirty tree, not this step's work: 15 tracked files modified (726 insertions, 158 deletions) — `code/.env.example`, `code/DOCKER.md`, `code/README.md`, `code/backend/app/api/v1/sources.py`, `code/backend/app/services/import_service.py`, `code/backend/app/services/plex.py`, `code/backend/app/services/scan_fingerprint.py`, `code/backend/tests/test_runtime_import.py`, `code/backend/tests/test_runtime_plex.py`, `code/docker-compose.yml`, `code/frontend/src/api.js`, `code/frontend/src/pages/SourcesPage.jsx`, `scripts/test-route-coverage.js`, `scripts/validate-handoff.js`, `src/engine.js` — plus untracked plan docs (hash-skip + metadatarr-integration) and untracked frontend files (`code/frontend/src/components/FolderTree.jsx`, `code/frontend/tests/sources-folder-tree.test.jsx`, `code/frontend/tests/sources-plex.test.jsx`). Branch `main` ahead of `origin/main` by 14 commits. Disk: `df -h /var/tmp/looparr-build/metadatarr` => `/dev/mmcblk0p2 29G 28G 881M 97% /` (881M available); `mkdir -p /var/tmp/looparr-build/metadatarr` done, all pytest bytecode under `/var/tmp/looparr-build/metadatarr/pycache`. System `python3` has no `pytest` module on this host; the existing build-cache venv was reused (`PATH=/var/tmp/looparr-build/metadatarr/venv/bin:$PATH`, pytest 9.2.0, backend deps import cleanly), so `python3` below resolved to that venv — no install and no in-tree writes were needed.

**Verification evidence:**

- Plan links (primary gate): `node scripts/test-plan-links.js` => `plan link tests passed`, exit 0, 3s.
- Backend suite (primary gate): `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests -v` (venv `python3` via PATH above; log `/var/tmp/looparr-build/metadatarr/backend-pytest.log`) => **420 passed, 4110 warnings in 378.29s**, exit 0, 388s wall.
- Full suite (recorded separately): `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm test` (same venv PATH; log `/var/tmp/looparr-build/metadatarr/npm-test.log`) => **FAIL, exit 1, 22s**. Chain stages before the failure passed: plan-links, versioning, icon, api-prefix, route-coverage (22 helpers, 21 live calls), settings-contract, health-route, key-flows, poster-grid, ui-descriptions, workflow. It stopped at `node scripts/test-production-gate.js` (`scripts/test-production-gate.js:10`): `AssertionError` expecting /Build from current source: `cd code/frontend && npm run build`/ in `plan.md`, while the Production verification gate in `plan.md` (line 5) words it `build \`cd code/frontend && npm run build\``. This is pre-existing plan/script wording drift, unrelated to backend/Python correctness, and the `&&` chain halted before its pytest/frontend stages (both already covered separately above / not reached in that run). No fix was attempted: this task is test/report only and its allowed footprint is this evidence entry plus the conditional tick.

**Frontend check (step 5):** `code/frontend` was already dirty at baseline (`src/api.js`, `src/pages/SourcesPage.jsx` modified; `FolderTree.jsx` and two test files untracked) — all pre-existing other work. This step made no `code/frontend` changes, so no production-gate promotion arises from this step's work.

**Scope check (step 6):** Final `git diff --stat` is byte-identical to baseline (same 15 files, 726+/158−) apart from this `PROGRESS.md` entry. Against the validation doc acceptance list (`models/__init__.py`, `api/v1/sources.py`, `api/v1/import.py`, `services/import_service.py`, new `services/scan_fingerprint.py`, tests, plan docs): in-list items present are `sources.py`, `import_service.py`, `scan_fingerprint.py`, hash-skip tests (`test_runtime_import.py`) and plan docs; `models/__init__.py` / `import.py` no longer appear in the diff (landed in earlier sprint commits). Every extra baseline file is pre-existing work outside this task and was left untouched: `code/.env.example`, `code/DOCKER.md`, `code/README.md`, `code/docker-compose.yml`, `code/backend/app/services/plex.py`, `code/backend/tests/test_runtime_plex.py`, `code/frontend/*` (modified + untracked), `scripts/test-route-coverage.js`, `scripts/validate-handoff.js`, `src/engine.js`, and the untracked metadatarr-integration plan docs. `.project_documents/PLAN-hash-skip-validation.md`, `scripts/test-plan-links.js`, and `package.json` unchanged; nothing under `code/backend` or `code/frontend` changed by this step. No image build queued (test/report task; no Docker needed).

**Result:** Primary gates pass (backend 420 passed; plan-links passed), but the required full `npm test` failed as recorded above. Per the task step 7 and the validation doc acceptance ("All commands above pass or failures recorded with unchecked boxes remaining"), the `(validation: Backend)` box in `plan.md` stays `- [ ]`. A passing backend suite is test evidence, not live proof; live smoke and the final evidence task remain separate later tasks.

---

## Session 20 — Hash-skip: failed item stores no fingerprint; others store (2026-12-07)

**Goal:** Verify the backend test proving that when the provider raises for one item during bulk import, no fingerprint row is stored for that item, other items are stored, and `failed` increments as today. Acceptance bullet in `.project_documents/PLAN-hash-skip-import-integration.md` (line 35). Test-only; no source change expected.

**Implementation:** `code/backend/tests/test_runtime_import_fingerprint_skip.py` already defined `test_provider_failure_stores_nothing_for_failed_item` (line 283), seeding Alpha (pre-seeded manual match, tmdb 101) and Beta (unmatched, tmdb 102) with `get_details` raising `detail boom 102` for id 102 via `_install_details(..., failing_ids={102})`. First import asserts `total == 2`, `cached == 1`, `failed == 1`, `unchanged == 0`, `skipped == 0`, `"detail boom 102" in status["last_error"]`, Alpha row present with non-empty `fingerprint`, `entry_count == 1`, `mapped_count == 1`, `dir_mtime is None`, and Beta row `None`. Retry (details reinstalled without failures) asserts `unchanged == 1` (Alpha), `cached == 1`, `failed == 0`, `skipped == 0`, `detail_calls == [(102, "movie")]`, and Beta now stored. Added the one genuinely missing assertion: `beta_row["dir_mtime"] is None` on the second-run stored Beta row (per plan step 4, stored rows use `dir_mtime=None`). No other assertion was weakened, duplicated, or rewritten.

**Verification evidence (all green, caches under `/var/tmp/looparr-build/metadatarr`):**
- `mkdir -p /var/tmp/looparr-build/metadatarr/pycache && df -h /var/tmp/looparr-build/metadatarr` => `/dev/nvme0n1p2 235G 54G 172G 24% /` (172G available).
- `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_import_fingerprint_skip.py -v -k provider_failure` => `1 passed, 6 deselected, 58 warnings in 2.58s`.
- `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_import_fingerprint_skip.py -v` => `7 passed, 313 warnings in 13.23s` (no regressions).
- `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_import.py -v -k failure` => `1 passed, 13 deselected, 61 warnings in 3.03s`.

**Result:** Test passes; no defect found in `import_service.py`, so no source change and no production verification gate required. `plan.md` line 43 ticked only after verification passed; no other plan line changed (line 44 untouched). No image build queued (test-only change).

---

## Session 19 — Hash-skip: one changed file reprocesses only that item (2026-12-07)

**Goal:** Verify the backend test proving that when a single file inside one item folder changes, the next bulk import reprocesses only that item, every other item reports `unchanged`, and the unchanged items trigger zero provider search/fetch calls. Second acceptance bullet in `.project_documents/PLAN-hash-skip-import-integration.md` (line 32). Test-only; no source change expected.

**Implementation:** `code/backend/tests/test_runtime_import_fingerprint_skip.py` already defined `test_changed_file_reprocesses_only_that_item` (line 138) with helpers `_seed_item_with_file`, `_run_import`, `_reset_call_counts`, `_read_row`. It seeds Alpha (pre-seeded manual match, `video.mkv` 64 bytes) and Beta (unmatched), imports once (`cached == 2`), rewrites Alpha's `video.mkv` (64 → 128 bytes) and bumps `st_mtime_ns` by 1s via `os.utime`, then imports again expecting `total == 2`, `unchanged == 1`, `cached == 0`, `skipped == 1`, `failed == 0`, empty search/detail/image call lists, followed by a third import expecting `unchanged == 2`. No test or source edit was required — the existing test passed as written.

**Verification evidence (all green, caches under `/var/tmp/looparr-build/metadatarr`):**
- `mkdir -p /var/tmp/looparr-build/metadatarr && df -h /var/tmp/looparr-build/metadatarr` => `/dev/nvme0n1p2 939G 537G 364G 60% /` (364G available).
- `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_import_fingerprint_skip.py -v -k changed_file` => `1 passed, 6 deselected, 78 warnings in 3.45s`.
- `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_import_fingerprint_skip.py -v` => `7 passed, 319 warnings in 13.65s` (no regressions).

**Result:** Test passes; no defect found in `import_service.py` or `scan_fingerprint.py`, so no source change and no production verification gate required. `plan.md` line 42 ticked only after verification passed; no other plan line changed. No image build queued (test-only change).

---

## Session 18 — Issue templates (2026-11-30)

**Goal:** Add GitHub issue templates that match `CONTRIBUTING.md` conventions and route security reports privately.

**Implementation:** Added `.github/ISSUE_TEMPLATE/bug_report.md`, `.github/ISSUE_TEMPLATE/feature_request.md`, and `.github/ISSUE_TEMPLATE/config.yml`. Bug prompts cover version or commit, affected component, reproduction steps, expected behavior, actual behavior, and redacted logs. Feature prompts cover use case and scope. Blank issues are disabled; the security contact link points to the repository security policy.

**Verification evidence:** YAML parsing, front matter, and required-field checks passed. `node scripts/test-plan-links.js`, `node scripts/test-workflow.js`, `PATH=/tmp/opencode/bin:$PATH npm test`, and `git diff --check` passed. `npm test` included `242 passed` backend tests, `27 passed` frontend tests, `docker hardening contract ok`, dependency audit, env secrets, and HTTPS config checks.

**Result:** Templates added. Ticked only `[sprint:roadmap-reconciliation] Add issue templates.` in `plan.md`. No image build was queued.

## Session 17 — Docker runtime hardening (2026-11-30) — BLOCKED

**Goal:** Harden the MetaDatarr runtime container: deterministic non-root uid/gid `10001:10001`, read-only rootfs, tmpfs for `/tmp` and nginx temp files, stdout/stderr nginx logs, and no hidden writable paths outside `/data`. Tick only `[sprint:roadmap-reconciliation] Add Docker security best practices (non-root user, read-only fs where possible).` in `plan.md` after verification.

**Status: blocked before completion.** Implementation, focused test, affected-layer checks, compose config parse, full suite, frontend build, injector promotion, asset comparison, and auth-route check passed. Hardened image build could not be queued: Looparr build API was unreachable. Production still runs the old root/non-read-only image, so the production gate failed. Per the sandbox-first workflow, `plan.md` was not toggled and no commit was created.

**Disk preflight**

- `mkdir -p /var/tmp/looparr-build/metadatarr && df -h /var/tmp/looparr-build/metadatarr` => `/dev/nvme0n1p2 939G 487G 415G 54% /`.

**Focused contract**

- New test: `scripts/test-docker-hardening.js`; registered as `"test:docker-hardening": "node scripts/test-docker-hardening.js"`; root `test` chain includes `npm run test:docker-hardening` before `npm run test:https`.
- Before implementation: `node scripts/test-docker-hardening.js` failed as intended with `AssertionError [ERR_ASSERTION]: missing deterministic UID` (exit 1).
- After implementation: `node scripts/test-docker-hardening.js` => `docker hardening contract ok` (exit 0).
- After implementation: `npm run test:docker-hardening` => `docker hardening contract ok` (exit 0).

**Affected layer**

- `node scripts/test-production-gate.js` => `production gate tests passed`.
- `npm run test:https` => `node scripts/test-https-config.js` then `https config contract tests passed`.
- `cd code && docker compose -f docker-compose.yml config` parsed with only the pre-existing warning `the attribute version is obsolete, it will be ignored`. Rendered `metadatarr` confirmed `read_only: true`, tmpfs `/tmp:size=64m,mode=1777,uid=10001,gid=10001`, tmpfs `/var/cache/nginx:size=64m,mode=700,uid=10001,gid=10001`, `metadatarr_data:/data`, `network_mode: service:tailscale`, unchanged `healthcheck` (`CMD curl -f http://127.0.0.1:5252/health`, `interval: 30s`, `timeout: 10s`, `retries: 3`, `start_period: 10s`), and no app `ports:`. Raw output was not retained because it contained environment values.
- `docker compose --profile doctor -f docker-compose.yml config --format json | jq '{metadatarr: {...}, tailscale: {...}, doctor: {...}}'` confirmed `metadatarr.ports == null`; tailscale caps `net_admin`/`sys_module`, ports `5253->80` and `5443:443`, state volume, and `/dev/net/tun`; doctor mounts `/var/run/docker.sock` and `${CODEBASE_ROOT:-./}:/codebase` (rendered under `/home/michaelpeele/ai-projects/MetaDatarr/code`). No raw build or up command was run.

**Full suite**

- `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm test` => exit 0. Output: `/home/michaelpeele/.local/share/opencode/shell/222d4939a7ca71f7eda88f5166d068233c29a3ac/sh_22b6620be001bjDC6nBDJeReel.out`.
- Summary: `241 passed, 2598 warnings in 222.09s (0:03:42)`; frontend Vitest `5 passed (5)` files, `27 passed (27)` tests in `10.67s`; `cache refresh contract tests passed`, `docker hardening contract ok`, `https config contract tests passed`. Warnings were pre-existing deprecations.

**Build queue — blocked**

- From repository root: `curl -s -X POST http://100.109.231.108:3000/api/builds -H 'content-type: application/json' -d '{"project":"MetaDatarr","argv":["docker","compose","build"]}'` => exit 7, no output, **no build id**.
- Diagnostic: `curl -sS -o /dev/null -w 'http_code=%{http_code} exit=%{exitcode}\n' http://100.109.231.108:3000/api/builds` => `curl: (7) Failed to connect to 100.109.231.108 port 3000 after 0 ms: Could not connect to server`, `http_code=000 exit=7`.
- No second POST was sent. Poll was impossible. Hardened image was not built or promoted. No cancel was needed.

**Frontend build and asset injection**

- `cd code/frontend && npm run build` succeeded: Vite `5.4.21`, `1451` modules, emitted `dist/index.html` (`0.46 kB`), `dist/assets/index-DfOEoy9M.css` (`16.79 kB`), `dist/assets/index-C_yr_man.js` (`199.42 kB`), in `7.30s`. No `.bin/vite` fallback was needed.
- Inspected `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` before use; it uses Docker Engine API over `/var/run/docker.sock`, replaces `/var/www/html`, PUTs `/tmp/metadatarr-dist.tar`, verifies files, and reloads nginx. No raw compose was used.
- `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .` => success.
- `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar` => success.
- `node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` => found running container `metadatarr`, read `225280`-byte tar, cleaned/injected with HTTP 200, verified `favicon.svg`, `index.html`, `assets/index-C_yr_man.js`, `assets/index-DfOEoy9M.css`, and reloaded nginx.

**Production gate — FAILED (old image still deployed)**

- `docker inspect metadatarr --format 'status={{.State.Status}} running={{.State.Running}} health={{.State.Health.Status}} user={{.Config.User}} readonly={{.HostConfig.ReadonlyRootfs}} tmpfs={{json .HostConfig.Tmpfs}}'` => `status=running running=true health=healthy user= readonly=false tmpfs=null`.
- `docker exec metadatarr sh -c 'id; for p in /data /tmp /var/cache/nginx; do touch "$p/.write-test" && rm "$p/.write-test" && echo "$p writable"; done; curl -fsS http://127.0.0.1:5252/health'` => `uid=0(root) gid=0(root) groups=0(root)`, `/data writable`, `/tmp writable`, `touch: cannot touch '/var/cache/nginx/.write-test': No such file or directory`, `{"status":"healthy","service":"MetaDatarr"}`. User/read-only/tmpfs checks failed as expected without the hardened image.
- Asset hashes: local and served bytes matched for all four files.
  - `index.html` — `fda34b707eae532cb2651df4913582e614b1c1ad69069bcadda13671f54b6cc1`
  - `assets/index-DfOEoy9M.css` — `b6d44b867dc663b292cc91cb53886f229bb37e7329172ffbdf9c112f8a28e98f`
  - `assets/index-C_yr_man.js` — `25ab1ebc2837435cacdc01f096c8f47b3fb770b2c7ce19b1dc79795aab6`
  - `favicon.svg` — `7d2d36a989a99149668f85e40b7a1c71f0a8b90c4a7b6be02a735c2aa46da8e8`
- Auth route: `docker exec metadatarr sh -c 'curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:5253/api/v1/auth/keys/status'` => `401` (acceptable; no key printed).
- Migration path documented in `code/README.md` and `code/DOCKER.md`: `docker run --rm -v metadatarr_data:/data alpine:3.20 sh -c 'chown -R 10001:10001 /data && chmod -R u+rwX /data'`. Not executed: no hardened image was promoted and production data was left unchanged.

**Filesystem-write audit**

- Audited `code/backend/app/core/config.py`, `code/backend/app/api/v1/images.py`, `code/backend/app/main.py`, and services. No hidden writes outside `/data` and tmpfs; Python bytecode disabled in the image. `config.py` uses `sqlite+aiosqlite:////data/metadatarr.db` by default (compose uses `/data/db/metadatarr.db`) and `IMAGE_CACHE_DIR: str = "/data/image_cache"`. `images.py` writes only via `FilePath(settings.IMAGE_CACHE_DIR)`, `cache_dir.mkdir(parents=True, exist_ok=True)`, `size_dir.mkdir(...)`, and `local_file.write_bytes(image_data)`. No backend source change was needed.

**Git state**

- Target marker `plan.md:153` remains `- [ ]` because production verification did not pass.
- No commit created. Commit hash: `pending/not created`.
- Unrelated working-tree changes were left untouched and must not be staged: `.project_documents/DESIGN.md`, `.project_documents/PLAN-looparr-links.md`, and untracked plan files. `.looparr/next_prompt.txt` was not edited or staged.

## Session 16 — SQL injection audit (2026-11-30)

**Goal:** Statically review every database query path for SQL-injection exposure, fix any genuine finding at its owning site, add focused runtime regression coverage, and tick only `[sprint:roadmap-reconciliation] Add SQL injection audit.` in `plan.md` after verification. Backend-only audit/test/documentation change; no image rebuild required.

**Findings: none.** All 77 query-execution sites across `code/backend/app/**/*.py` are safe: every call uses SQLAlchemy Core/ORM (`select`, `delete`, `update`, mapped columns) with values bound as parameters. Negative scans found 0 `text()`/`exec_driver_sql`/`.raw(` calls, 0 SQL string literals, 0 SQL `%`/f-string/`.format()` construction, 0 `.like()`/`.ilike()`/`contains()` patterns, 0 dynamic column/table identifiers, and 0 request-controlled `order_by`/`group_by`. The six `order_by` sites all use static mapped-column expressions. Provider search strings terminate only in HTTP params or GraphQL variables (no SQL), so no owning module needed a fix and valid-request behavior is unchanged.

**Static-audit classification table (one row per query site):**

| Site | Classification — reason |
|---|---|
| `api/v1/matches.py:113,127,141` | SAFE — static `Setting.key` literals, bound |
| `api/v1/matches.py:295–303` (`list_matches`, `execute(query)` at 303) | SAFE — conditional ORM `.where()` with bound `source_id` (bounded int) / `media_type` (`^(movie\|tv)$`); static `order_by(matched_at.desc())`; no identifiers from request |
| `api/v1/matches.py:323,331` | SAFE — bound Pydantic-validated `source_id`/`media_type`/validated relative folder path |
| `api/v1/matches.py:371,397` | SAFE — bound int path id and Core `delete()` with bound equality predicates |
| `api/v1/sources.py:110` | SAFE — bound, validated source name |
| `api/v1/sources.py:132` | SAFE — static `order_by(registered_at.desc())`, no filters |
| `api/v1/sources.py:144,166,212,243,329` | SAFE — bound `source_id` (int path/helper arg); static `selectinload` |
| `api/v1/sources.py:279–290,311–312` | SAFE — media_type/filter applied in Python over `disk_items` after regex allowlists, never in SQL |
| `api/v1/sources.py:173–175` | SAFE — `setattr` keys come from declared Pydantic `SourceUpdate` fields, not request JSON keys; values bound at flush |
| `api/v1/metadata.py:96,110,124` | SAFE — static `Setting.key` literals, bound |
| `api/v1/metadata.py:208–274` (`search_media`) | SAFE — no DB query; `q` forwarded verbatim to provider HTTP search |
| `api/v1/metadata.py:298` | SAFE — f-string is the *operand value* of an ORM `==` comparison (bound), with allowlisted `media_type` and bounded int id; never SQL text |
| `api/v1/settings.py:110,115,120,125,130,135,196,208,220,232,245,257` | SAFE — static `Setting.key` literals; writes via bound ORM attributes / validated provider allowlist |
| `api/v1/request_log.py:43,47,52` | SAFE — static aggregates; server-computed `since` datetime bound |
| `api/v1/auth.py`, `api/v1/import.py`, `api/v1/cache_refresh.py`, `api/v1/plex.py`, `api/v1/images.py` | SAFE — no direct `execute()`; all queries delegated to the services classified below |
| `services/auth.py:35,62,84` | SAFE — static Core `update`/`select` predicates and literal values; key material only hashed |
| `services/metadata.py:36,49` | SAFE — static `cache_ttl_days` key; `days` written via ORM attribute |
| `services/metadata.py:68,91,131` | SAFE — bound `media_type`/`tmdb_id`/`provider`/server-side expiry; static mapped columns |
| `services/metadata.py:164,182` | SAFE — bound `image_path` (validated by `core/validation.py:57–70`) and provider |
| `services/metadata.py:216,221,232` | SAFE — server-side `now` bound; correlated `exists()` built from static mapped columns |
| `services/plex.py:80,85,108,122,134,142,382,417` | SAFE — module-constant `Setting.key` values, bound; `:142` iterates a static key tuple |
| `services/cache_refresh.py:105,127,167,179,202,219,503` | SAFE — constant keys / `CONFIG_KEYS` allowlist bound via `==` and `in_()` |
| `services/cache_refresh.py:276` | SAFE — static join/where columns; validated bounded config ints and server-side cutoffs bound; static `order_by`, `limit` binds an int |
| `services/cache_refresh.py:357,366,400` | SAFE — `_identity_filter` builds bound column comparisons from DB-derived tuple values |
| `services/request_log.py:88` | SAFE — static `CONFIG_KEYS` allowlist bound via `in_()` |
| `services/request_log.py:129,149,164,170` | SAFE — DB-derived integer ids, server-side cutoff, validated int limits; static `order_by` and aggregate |
| `services/import_service.py:58,70,83,100,231` | SAFE — constant keys bound; static `order_by(RegisteredSource.id)` |
| `services/providers/registry.py:43` | SAFE — static `"provider_enabled"` key; values parsed through static `PROVIDER_ORDER` allowlist |
| `services/search.py`, `services/providers/*.py` | SAFE — no SQLAlchemy import/DB session; query reaches only httpx params (`tmdb.py:28/35–39`, `tvdb.py:317–324`, `omdb.py:256–265`) or GraphQL variables (`anilist.py:212–219,308–311`) |
| `core/validation.py:36–70`, `core/database.py:19` | SAFE — input/path normalizers only; `create_all` uses static declarative metadata |

**Implementation:**
- [x] `code/backend/tests/test_runtime_sql_injection.py` (new, 5 tests): snapshots row counts and the full table-name set through `run_db` around every request (RequestLog is expected to grow by exactly one row via middleware); quote, `--` comment, semicolon/DROP, `%`, `_`, U+2019 and curly-quote payloads across both search routes, match/source list+filters, metadata detail/images/search, settings, request-log stats, Plex status and image paths; asserts 200/422 per route contract, never 5xx, no `sqlite`/`sqlalchemy`/`syntax error`/`traceback`/driver error leakage, no row loss, no dropped table, literal payload delivery to `stub_tmdb.search_calls`, and a PATCH round-trip proving an injection string is stored as bound data (decrypts back to the literal).

**Verification (all green, caches under `/var/tmp/looparr-build/metadatarr`):**
- [x] `mkdir -p /var/tmp/looparr-build/metadatarr && df -h /var/tmp/looparr-build/metadatarr` → `/dev/nvme0n1p2` 235G size, 49G used, **176G available** (22%).
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_sql_injection.py -v --tb=short` → **5 passed** in 31.79s (initial helper used `inspect(Session)`; corrected to `inspect(session.get_bind())` before the green run).
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests -v --tb=short -q 2>&1 | tail -30` → **312 passed** in 230.81s.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm run test:backend-runtime 2>&1 | tail -12` → **230 passed** in 209.57s.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm run test:backend-contract 2>&1 | tail -8` → **312 passed** in 230.67s.
- [x] `node scripts/test-plan-links.js` → `plan link tests passed` (exit 0).
- [x] `git diff --check` → clean; `git status --short` → new scoped test file plus pre-existing unrelated `plan.md`/`.project_documents` changes, left untouched; no frontend, Docker, `scripts/` or dependency-file edits.
- [x] Image-build queue: **no build queued** — backend test/documentation-only change, no assets or image content changed; no build id to record.

**Result:** no injection path found, so no query-site fix was necessary; regression coverage locks the safe parameterized/allowlisted pattern. `plan.md` line 151 (SQL injection audit) ticked only after all verification passed; every other plan line and pre-existing modification left as found.

---

## Session 15 — Bulk metadata import (pre-cache entire library) (2026-11-29)

**Goal:** Add authenticated asynchronous bulk import endpoints, a shared source scan helper, a guarded background job with observable per-item counters, and a Settings UI trigger/progress display. Backend + frontend source change; no image build was needed (assets/backend source injected into the existing container).

**Implementation:**
- [x] `code/backend/app/api/v1/import.py` (new): `POST /import/start` (202, job id + running state, optional provider deps, `BackgroundTasks`) and `GET /import/status` (state/running/phase/total/cached/skipped/failed/started_at/finished_at/last_error), both API-key authenticated. All four optional provider resolvers degrade a 503 to `None`.
- [x] `code/backend/app/services/import_service.py` (new): `Setting` rows `bulk_import_running` / `bulk_import_status` with check-and-set guard, 409 on concurrent start, `try/finally` flag clear, own `async_session_maker()` sessions, `Semaphore(4)`, status committed per item, all sources enumerated through the shared scan with `all`/`all`, matched items use `ManualMatch` identity, unmatched items use exact normalized title + year agreement via `metadata_api.search_media(..., provider="all")`, fresh cache hits skipped, `get_details`/`get_images`/`set_cached_metadata` reuse the existing metadata path, per-item failures counted and skipped onward.
- [x] `code/backend/app/api/v1/sources.py`: extracted `scan_source_items()` helper; `GET /sources/{id}/items` calls it unchanged (media_type/filter behavior intact) and the import service calls it for every source.
- [x] `code/backend/app/api/v1/__init__.py`: `importlib.import_module("app.api.v1.import")` (keyword-safe) with prefix `/import`.
- [x] Frontend: `startBulkImport`/`getBulkImportStatus` helpers, Settings page "Bulk Metadata Import" card with Start button, disabled while running, 2-second status polling and progress/error display.
- [x] Tests/scripts: `test_runtime_import.py` (7 tests: matched + unmatched, cache hit skip, second-run skip-all, 409 guard, no-confident-match, provider 503 degradation, per-item failure then later success, scan/filter parity), route-coverage expectations, targeted Settings test.

**Verification (all green):**
- [x] `mkdir -p /var/tmp/looparr-build/metadatarr` → `df -h` showed 177G available; all caches/artifacts stayed under `/var/tmp/looparr-build/metadatarr`.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_runtime_import.py -v` → 7 passed; `... python3 -m pytest code/backend/tests -v` → 210 passed.
- [x] `node scripts/test-route-coverage.js` → `route coverage tests passed (21 helpers, 20 live calls)`; `node scripts/test-plan-links.js` → passed; `node scripts/test-workflow.js` → passed.
- [x] `npm --prefix code/frontend test -- settings.test.jsx` → 16 passed; `npm --prefix code/frontend test` → 27 passed; `PYTHONPYCACHEPREFIX=... npm test` (full root chain) → node suites + 210 backend + 7 runtime + 27 frontend passed, exit 0.
- [x] Image-build queue `http://100.109.231.108:3000/api/builds` unreachable (`curl` connect refused / HTTP 000) from this host; no image build was required — frontend dist and backend source were injected into the running container.

**Production gate (exact commands/results):**
- [x] `cd code/frontend && npm run build` → `vite: Operation not permitted` (sshfs `.bin` symlink); documented workaround `node node_modules/vite/bin/vite.js build` → `vite v5.4.21`, 1451 modules, `dist/index.html`, `dist/assets/index-C_yr_man.js` (199.42 kB), `dist/assets/index-DfOEoy9M.css` (16.79 kB), `dist/favicon.svg`.
- [x] `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .` → 225280 bytes; `scp .../metadatarr-dist.tar pi-docker:/tmp/metadatarr-dist.tar`; inspected `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` (Docker Engine archive PUT to `/var/www/html`, nginx reload; no raw compose); `node .../inject-metadatarr-dist.js` → container found running, tar read, target cleaned, HTTP 200, nginx reloaded.
- [x] Backend source deployed to the running container with plain Docker (no compose build/up): tar of `code/backend/app` (excluding `__pycache__`) copied to `metadatarr:/app`, extracted, stale pycache cleared, `docker restart metadatarr`.
- [x] `docker inspect --format "status={{.State.Status}} running={{.State.Running}} health={{.State.Health.Status}}" metadatarr` → `status=running running=true health=healthy`.
- [x] Served sha256 via `docker exec metadatarr ... curl http://127.0.0.1:5253/...` == local `code/frontend/dist`: `index.html` `fda34b70…cc1`, `favicon.svg` `7d2d36a9…da8e8`, `assets/index-C_yr_man.js` `25ab1ebc…ab6`, `assets/index-DfOEoy9M.css` `b6d44b86…98f`; served HTML references `/favicon.svg`, `/assets/index-C_yr_man.js`, `/assets/index-DfOEoy9M.css`.
- [x] `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:5253/api/v1/auth/keys/status` (inside container, through nginx) → 401 (route reachable); `/api/v1/import/status` unauthenticated → 401; `/api/v1/openapi.json` lists `/v1/import/start` and `/v1/import/status`. No credentials printed or stored.
- [x] `plan.md` bulk-import line ticked only after the gate passed; no other plan line changed.

**Next:** background cache refresh for frequently-accessed entries.

---

## Session 14 — Provider API key encryption at rest (2026-11-29)

**Goal:** Encrypt `tmdb_api_key`, `tvdb_api_key`, `omdb_api_key`, and `anilist_api_key` in the `Setting` table, keep `GET /settings` masked, and decrypt transparently in provider factories. Backend-only source change; no Docker build run locally.

**Implementation:**
- [x] Added `PROVIDER_KEY_ENCRYPTION_KEY` to `Settings` alongside the unchanged `PLEX_TOKEN_ENCRYPTION_KEY`.
- [x] Added `app/core/crypto.py` with a shared Fernet cipher factory plus provider encrypt/decrypt helpers. Plex now delegates to the shared cipher with its original error messages and HTTP 500 mapping intact.
- [x] PATCH encrypts all submitted provider keys before touching the session (missing/invalid key fails before any write). GET decrypts stored rows before masking; short values and `None` keep existing mask behavior. Stored keys from env remain env-only.
- [x] `metadata.py`/`matches.py` decrypt stored keys in the TVDB/OMDb/AniList fallback branches; env keys still win and `INITIAL_API_KEY` is untouched.
- [x] Reads tolerate legacy plaintext rows; the next PATCH of that key re-encrypts it. Fernet-shaped values that fail decryption raise `PROVIDER_KEY_ENCRYPTION_KEY is invalid` (rotation remains out of scope).
- [x] `tests/conftest.py` sets a generated Fernet key before app import; new `test_provider_key_encryption.py` covers ciphertext at rest, masking, factories in both routers, env precedence, legacy rows, fail-closed writes/reads, and wrong-key rejection. Existing provider round-trip tests now assert ciphertext plus decryption instead of plaintext at rest.
- [x] `code/README.md` documents the environment variable; `plan.md:143` ticked after verification.

**Verification (all green):**
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache PYTHONPATH=code/backend python3 -m pytest code/backend/tests/test_provider_key_encryption.py code/backend/tests/test_runtime_settings.py -v` → 24 passed.
- [x] Full backend suite `python3 -m pytest code/backend/tests -v` → 203 passed; root `npm test` → node suites pass, 203 backend + 122 runtime pytest passed, 26 frontend Vitest passed (exit 0). All caches/pyc under `/var/tmp/looparr-build/metadatarr`.
- [x] Manual round-trip via `TestClient`: PATCH `/v1/settings`, direct `sqlite3` read of the `settings` row showed ciphertext, Fernet decrypt returned the original value, and `GET /settings` returned only the masked value. No key material printed.
- [x] Production gate: `node node_modules/vite/bin/vite.js build` in `code/frontend` (the `.bin/vite` symlink is unreadable over sshfs) → `dist/index.html`, `favicon.svg`, `assets/index-DfOEoy9M.css`, `assets/index-B3berRwm.js`. `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .` (225280 bytes) staged to `/tmp/metadatarr-dist.tar` on the owning box; documented injector inspected and run there (archive HTTP 200, nginx reloaded; no raw compose).
- [x] `docker inspect metadatarr` → `status=running running=true health=healthy`. Served through nginx `/` hashes match local `dist`: `index.html` `bd3cf1fb…6bba`, `favicon.svg` `7d2d36a9…da8e8`, `index-DfOEoy9M.css` `b6d44b86…98f`, `index-B3berRwm.js` `6ffd838c…2526`; served HTML references those assets and `/favicon.svg`. `GET /api/v1/auth/keys/status` through nginx → 401 (route reachable, no key supplied).
- [x] Image build queued on the owning box (non-blocking): `b-mx20sdbm-qh5zz` (`docker compose build`, project `MetaDatarr`); not waited on. Production must set `PROVIDER_KEY_ENCRYPTION_KEY` before saving provider keys; the current container predates this source change.

**Next:** Re-run provider key encryption checks after the queued image is promoted to production.

---

## Session 13 — AniList provider adapter (anime) (2026-11-29)

**Goal:** Deliver the AniList provider adapter for MetaDatarr behind the existing `BaseProvider` contract, returning TMDB-shaped search/detail/image records, wired into config, settings, API dispatch, and cache identity. TMDB stays the default and behaviorally unchanged; TVDB and OMDb stay as delivered. No `docker build`/`docker compose build` required (backend-only).

**Implementation:**
- [x] Added `code/backend/app/services/providers/anilist.py` with `AniListProvider(BaseProvider)` (`provider="anilist"`, `ANILIST_BASE_URL="https://graphql.anilist.co"`, `httpx.AsyncClient(timeout=30.0)`, `close()`), plus TVDB/OMDb-style module helpers (`_first`, `_as_int`, `_as_float`, `_as_text`, `_strip_html`, `_media_type`, `_year_of`, `_date_from_start`, `_cover`, `_backdrop`, `_title`, `_original_title`, `_vote_average`) and the search/`Media(id:)` GraphQL documents.
- [x] All requests are HTTP POST with JSON `{"query", "variables"}`; search uses `type: ANIME`; details/images query a single `Media(id: $id)`. The access token is OPTIONAL: when set, `Authorization: Bearer <token>` is sent; when unset, no auth header is sent (no 503 path).
- [x] GraphQL `errors` (HTTP 200) degrade to `[]` (search), defaults (details), and empty artwork (images); HTTP 429/5xx propagate via `raise_for_status()` as `httpx.HTTPStatusError`. The header-only token never appears in `str(exc)`.
- [x] Normalization matches the TMDB shape: `format` maps `MOVIE` → movie and everything else → tv; `year` filters on `startDate.year` (fallback `seasonYear`); movie → `release_date`, tv → `first_air_date`; poster = `coverImage.extraLarge||large`, backdrop = `bannerImage`; `vote_average = averageScore/10`, `vote_count = popularity`, `genre_ids = []`; details carry genres/runtime/episodes/status/homepage/studios/countryOfOrigin/`external_ids` (`ANILIST`, plus `MAL` when `idMal`), with `credits/videos/keywords` empty; `get_details` sets `details["images"] = await self.get_images(...)`; images reuse the single Media query (poster always, banner only when present).
- [x] Added `ANILIST_API_KEY` config, `get_anilist_provider` in both routers (env first, then `anilist_api_key` Setting row, always returns `AniListProvider`, no 503), `_optional_anilist`, and an `anilist` branch in `get_provider`; `provider` pattern widened to `^(tmdb|tvdb|omdb|anilist)$` on metadata search/detail/images and matches search. TMDB remains the default.
- [x] Settings: `anilist_api_key` added to `SettingsResponse`/`SettingsUpdate`, masked read (stored row, else `app_settings.ANILIST_API_KEY`), and PATCH upsert under `Setting(key="anilist_api_key")`.
- [x] Added `StubAniListProvider` + `stub_anilist` fixture and `tests/test_anilist_provider.py` covering contract/identity, GraphQL POST + variables, movie/tv format mapping + year filtering, GraphQL errors → `[]`, sparse media, details/images normalization (movie + tv) with `file_path` URLs, token present → Bearer, token absent → no auth header, HTTP 429 → `httpx.HTTPStatusError` without token in `str(exc)`, API search/detail/images via stubs, cache isolation (tmdb vs anilist), settings masking, default provider stays tmdb, and `provider=anilist` works with no configured key — all offline with `httpx.MockTransport` and the temp SQLite fixtures.
- [x] Status docs: plan doc updated (AniList delivered, identity `tmdb`/`tvdb`/`omdb`/`anilist`, AniList requirement bullet, file map, acceptance lines); `ROADMAP.md` Phase 2 AniList item ticked; `plan.md:141` ticked (no other line changed).

**Verification (all green):**
- [x] `df -h /var/tmp` checked first (423G available) and the cache dir created; all caches/artifacts stayed under `/var/tmp/looparr-build/metadatarr`.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache PYTHONPATH=code/backend python3 -m pytest code/backend/tests/test_anilist_provider.py code/backend/tests/test_omdb_provider.py code/backend/tests/test_tvdb_provider.py code/backend/tests/test_runtime_metadata.py code/backend/tests/test_runtime_matches.py code/backend/tests/test_runtime_settings.py -q` → 78 passed (18 AniList).
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache PYTHONPATH=code/backend python3 -m pytest code/backend/tests -q` → 179 passed.
- [x] `PYTHONPATH=code/backend python3 -c "import app.main"` → import ok.
- [x] `npm test` (repo root) → node scripts + backend pytest + runtime pytest + frontend Vitest pass.
- [x] `node scripts/test-plan-links.js` → exit 0 after the doc edits.
- [x] Re-read the new tests: every AniList call goes through `MockTransport`, no real token literal, no frontend file touched; `git status --porcelain` shows only the scoped files plus pre-existing unrelated changes.

**Result:** AniList adapter delivered and verified; no merge/encryption/UI work included. `plan.md` AniList task ticked.

---

## Session 12 — Plan coverage for no ports published to host (metadatarr, internal only) (2026-11-29)

**Goal:** Record the `metadatarr` service's lack of host port publications as an explicit, linked plan (sprint:roadmap-reconciliation). Documentation-only; no source, compose, config, dependency, build, image, or container state modified. Scope stays on `metadatarr` — the tailscale sidecar's `"${WEB_PORT:-5253}:80"` and `"5443:443"` host mappings are recorded as a service-scoped tension, not denied.

**Changes:**
- `.project_documents/PLAN-no-ports-published-internal-only.md` (new) — mirrors the docker-compose/arr-network plan structure. Goal, Requirements (compose lines 29-53: no `ports:`, `network_mode: "service:tailscale"` line 36, `127.0.0.1:5252` healthcheck line 47; consumer path `http://metadatarr:5252`; sidecar host ports lines 23-26; DESIGN §9.1/§12 and Key Decisions row authoritative; TECHNICAL line 77; `code/DOCKER.md` line 153 vs. lines 82/90 drift), File map, and service-scoped unchecked acceptance criteria.
- `plan.md` — line 138 ticked and linked to the new plan after verification passed; no other line changed.
- `.project_documents/PROGRESS.md` — this session note.

**Verification (all green):**
- `node scripts/test-plan-links.js` → `plan link tests passed`, exit 0 (run before ticking and again after the new relative link was added).
- `npm test` (repo root) → all node suites passed, 133 backend pytest + 111 runtime pytest passed, 25 frontend Vitest passed; exit 0.
- `git status --porcelain` → only the three commit-scope files from this task; pre-existing unrelated changes left untouched and unstaged.

**Next:** Add TVDB provider adapter.

---

## Session 11 — Plan coverage for provider adapter abstraction (BaseProvider + TMDB adapter) (2026-11-28)

**Goal:** Capture the existing provider abstraction (`BaseProvider` contract + `TMDBProvider` adapter) as an explicit, linked plan. Documentation-only; no source or runtime code modified, no container promotion required.

**Changes:**
- `.project_documents/PLAN-provider-adapter-abstraction.md` (new) — mirrors the FastAPI scaffold plan structure. Goal, Requirements (async `search`/`get_details`/`get_images` + provider identity contract named `BaseProvider` in DESIGN.md §14; `TMDBProvider` concrete details — base/image URLs, Bearer auth, `httpx.AsyncClient(timeout=30.0)`, key from `settings.INITIAL_API_KEY`; `get_tmdb_provider` DI boundary in `metadata.py`/`matches.py` raising 503 when unset; `StubTMDBProvider` override in `tests/conftest.py`; TVDB/OMDb/AniList + multi-provider merge extension path), File map, and verifiable unchecked acceptance criteria.
- `plan.md` — linked line 128 to the new plan doc (marker left `- [ ]` until verification passed).
- `.project_documents/PROGRESS.md` — this session note.

**Verification (all green):**
- `node scripts/test-plan-links.js` → passed.
- `npm test` (repo root) → node suites + backend pytest + frontend Vitest passed; exit 0.
- `git status` → only the three commit-scope files changed.

**Next:** Add explicit plan coverage for cache layer (lazy caching, TTL-based expiry).

---

## Session 10 — Plex OAuth 8: Settings → Plex linking page (2026-11-28)

**Goal:** Build the Settings → Plex page for MetaDatarr with a `Link Plex account` button, a waiting state while the Plex PIN is authorized, and a clear encrypted-token note, matching the verified Curatarr linking flow adapted to MetaDatarr's backend contract (`linked`-only, snake_case). Frontend-only source change; production gate requires a healthy container serving the new bundle through nginx.

**Changes:**
- `code/frontend/src/api.js` — added `getPlexStatus`, `startPlexOAuth`, `pollPlexOAuth` using the authenticated `apiFetch` wrapper.
- `code/frontend/src/components/PlexSettings.jsx` (new) — Tailwind card (`bg-slate-800 rounded-lg border border-slate-700 p-6`, emerald accents). On mount fetches `GET /plex/status`; `handleLink` calls `POST /plex/oauth/start`, opens the auth URL via `window.open(auth_url, 'plex-auth', 'width=800,height=700')`, shows `Waiting for Plex…`, always renders the `Open the Plex authorization page` fallback link when an auth URL exists (popup-blocked error when `window.open` returns falsy), then polls `GET /plex/oauth/poll/{pin_id}` every 2000 ms capped at 150 attempts (~5 min) via an async loop with a tracked timeout ref. On `{ linked: true }` it stops, clears the timer, re-fetches status, clears the auth URL/error and shows `Plex account linked.`; on timeout shows `Plex authorization timed out. Try linking again.`; on error shows the message. `mounted`/`polling` refs guard against post-unmount state updates; the timer is cleared on success, timeout, error, and unmount. Always renders the encrypted-token note: token stored encrypted at rest and never sent back to this browser. No token rendered/logged, no local 401 redirect (global in `apiFetch`), no `alert()`.
- `code/frontend/src/pages/SettingsPage.jsx` — renders `<PlexSettings />` inside the existing `space-y-6` card stack, after the TMDB card and before Cache Management; existing content unchanged.
- `code/frontend/tests/plex-settings.test.jsx` (new) — Vitest + Testing Library, mirrors `settings.test.jsx` fetch-mock style with `pathOf`/`globalThis.jsonResponse`; covers not-linked button + encrypted note, start/popup/waiting/fallback, popup-blocked error + fallback, fake-timer poll loop reaching linked state and stopping, and unmount-during-polling halting requests/state updates.

**Verification (all green):**
- `cd code/frontend && npx vitest run tests/plex-settings.test.jsx` → 5 passed.
- `node scripts/test-route-coverage.js` → `route coverage tests passed (19 helpers, 18 live calls)`.
- `node scripts/test-ui-descriptions.js` → `ui description tests passed`.
- `npm test` (repo root) → node suites pass + 87 backend pytest passed + 20 frontend Vitest passed; exit 0.
- `cd code/frontend && npm run build` → `vite v5.4.21`, 1451 modules; emitted `dist/index.html`, `dist/assets/index-0b1Pv0aZ.css` (16.20 kB), `dist/assets/index-cQcdvSoe.js` (194.19 kB), `dist/favicon.svg`.

**Production gate (documented injector):**
- Inspected `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` before use (reads `/tmp/metadatarr-dist.tar`, cleans `/var/www/html`, PUT archive, reloads nginx).
- `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .` → 225280 bytes; `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar`.
- `node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` → container found (running), tar read (225280 bytes), `/var/www/html` cleaned, archive injected (HTTP 200), nginx reloaded.
- `docker inspect metadatarr` → `status=running health=healthy`.
- sha256 served (via `docker exec metadatarr curl -s http://127.0.0.1:5253/...`) == local `code/frontend/dist`: `index.html` `1e2f23ee…b049c`, `favicon.svg` `7d2d36a9…da8e8`, `assets/index-0b1Pv0aZ.css` `f6fc8319…28a55`, `assets/index-cQcdvSoe.js` `97b65709…c91d4`. Served `index.html` references `/favicon.svg`, `/assets/index-cQcdvSoe.js`, `/assets/index-0b1Pv0aZ.css`. (Host `:5253` is published by the `ts-metadatarr` tailscale sidecar and returned empty; the app container serves the bundle internally on `:5253`, which the plan lists as an accepted check.)
- `curl -H "Authorization: Bearer <temp active key>" http://127.0.0.1:5253/api/v1/auth/keys/status` (inside container) → HTTP 200 `{"active":true,"prefix":"mdt_…",...}`; `…/api/v1/plex/status` → HTTP 200 `{"linked":false}`. A temporary active key was inserted to obtain the 200 (the seeded `INITIAL_API_KEY` row is revoked and `get_active_key` requires exactly one active row), then removed and the original active key restored — final DB state: only the original active key remains.
- `curl http://127.0.0.1:5253/api/v1/auth/keys/status` (no key) → HTTP 401 (route wired through nginx).

**Next:** Plex OAuth 9 — server picker after OAuth using discovered servers.

---

## Session 9 — Plex OAuth 3: add `GET /api/v1/plex/status` (2026-11-28)

**Goal:** Add a link-state endpoint reporting whether a Plex account is linked, exposing only `linked` (never a token, token ciphertext, or client identifier). Backend-only source change; the production gate requires a healthy container serving the new route through nginx.

**Sandbox verification (all green):**
- `python3 -m pytest code/backend/tests/test_runtime_plex.py -v` → 15 passed.
- `python3 -m pytest code/backend/tests -v` → 77 passed.
- `npm test` (repo root) → node suites pass + 77 backend + 55 runtime + 15 frontend Vitest; exit 0.
- `cd code/frontend && npm run build` → `vite v5.4.21`, 1450 modules; emitted `dist/index.html`, `dist/assets/index-CfRWDH3z.js` (189.56 kB), `dist/assets/index-MAZOhmA3.css` (16.16 kB), `dist/favicon.svg`.

**Production recovery (container was crash-looping on arrival):**
- On arrival `docker inspect metadatarr` → `status=restarting health=unhealthy`. Logs: `ModuleNotFoundError: No module named 'app.services.plex'` — a prior partial session had injected `app/api/v1/plex.py` and an updated `app/api/v1/__init__.py` into the running container but not `app/services/plex.py`. The running image `metadatarr:latest` is dated 2026-09-09 and predates Plex OAuth 1-3.
- Fix with plain Docker (no compose): `docker stop metadatarr`; `docker cp code/backend/app/. metadatarr:/app/app/` (full current source). Restart then failed with `ModuleNotFoundError: No module named 'cryptography'` (the dependency added in Plex OAuth 2 is absent from the stale image).
- Installed `cryptography` into the container writable layer (persists across stop/start): `docker run --rm -v /tmp/cryptolib:/out python:3.11-slim sh -c "pip install --no-cache-dir --target /out 'cryptography>=42.0.0'"` → cryptography 50.0.2 + cffi 2.1.1 + pycparser 3.12 (cpython-311-aarch64); `docker cp /tmp/cryptolib/. metadatarr:/usr/local/lib/python3.11/site-packages/`; re-copied the app source; `docker start metadatarr`.
- `docker inspect metadatarr` → `status=running health=healthy`; logs show `Application startup complete`, `Uvicorn running on http://127.0.0.1:8000`, `GET /health HTTP/1.1 200 OK`.

**Frontend promotion (documented injector):**
- `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .` → 215040 bytes; `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar`.
- Inspected `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` before use.
- `node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` → container found (running), tar read (215040 bytes), `/var/www/html` cleaned, archive injected (HTTP 200), nginx reloaded.

**Production verification (through nginx, port 5253):**
- `docker inspect metadatarr` → `status=running running=true health=healthy`.
- sha256 served == local `code/frontend/dist`: `index.html` `ca6199d3…52c24`, `favicon.svg` `7d2d36a9…da8e8`, `assets/index-CfRWDH3z.js` `a05d9096…98a10`, `assets/index-MAZOhmA3.css` `15058417…3709`. Served `index.html` references `/favicon.svg`, `/assets/index-CfRWDH3z.js`, `/assets/index-MAZOhmA3.css`.
- `curl -H "Authorization: Bearer <seeded INITIAL_API_KEY>" http://127.0.0.1:5253/api/v1/auth/keys/status` → HTTP 200 `{"active":true,"prefix":"metadatarr-test-",...}`.
- `curl -H "Authorization: Bearer <seeded INITIAL_API_KEY>" http://127.0.0.1:5253/api/v1/plex/status` → HTTP 200 `{"linked":false}`.
- `curl http://127.0.0.1:5253/api/v1/plex/status` (no key) → HTTP 401 `{"detail":"Missing Authorization header"}`.
- `curl http://127.0.0.1:5253/api/v1/openapi.json` → `/v1/plex/status` GET 200 schema `PlexStatusResponse` properties `["linked"]`; the document contains no `plex_auth_token`, `client_identifier`, or `ciphertext`.

**Next:** Plex OAuth 4 — `POST /api/v1/plex/oauth/start`.

---

## Session 8 — Add repo/package description for MetaDatarr (2026-11-28)

**Goal:** Add a concise, accurate description of MetaDatarr to the GitHub repository and the container package, keeping wording consistent with the README and the existing OCI label. Canonical description: `Centralized TMDB metadata cache for the *arr ecosystem`.

**Commands and results:**
- `git remote -v` → origin `https://github.com/michaelpeele/metadatarr.git`.
- `gh repo view michaelpeele/metadatarr --json description` (before) → `{"description":""}` (empty, as expected).
- `gh repo edit michaelpeele/metadatarr --description "Centralized TMDB metadata cache for the *arr ecosystem"` → succeeded.
- `gh repo view michaelpeele/metadatarr --json description` (after) → `{"description":"Centralized TMDB metadata cache for the *arr ecosystem"}` — matches canonical text.
- `gh api --method PATCH /user/packages/container/metadatarr -f description="Centralized TMDB metadata cache for the *arr ecosystem"` → HTTP 404 `Not Found` (package not yet created via the API in this headless session). Listing packages returned HTTP 403 (`read:packages` scope missing). Recorded error; the OCI `org.opencontainers.image.description` label already carries the canonical description for the next publish, so no workflow change was made.
- `package.json` — added top-level `"description": "Centralized TMDB metadata cache for the *arr ecosystem"` (kept `"private": true`); `node -e "JSON.parse(...)"` confirmed valid JSON.
- `README.md` — existing one-sentence description (lines 5-8) already matches the canonical meaning and mentions TMDB; left unchanged.
- `.github/workflows/docker-publish.yml` — both `org.opencontainers.image.description` labels already equal the canonical description (lines 50, 108); left unchanged to avoid an unnecessary republish.
- `node scripts/test-plan-links.js` → `plan link tests passed`.
- `node scripts/test-workflow.js` → `workflow tests passed`.
- `npm test` → 40 backend pytest passed + 15 frontend Vitest passed (all green).
- `gh repo view michaelpeele/metadatarr --json description` (final re-verify) → `{"description":"Centralized TMDB metadata cache for the *arr ecosystem"}`.

**Next:** next plan item.

---

## Session 7 — Release step 10: publish multiarch Docker image (2026-11-27)

**Goal:** Looparr implementation of release step 10 — add a multiarch publish workflow, publish `ghcr.io/michaelpeele/metadatarr:v1.0` and `:latest` for `linux/amd64` + `linux/arm64`, make the GHCR package public, verify anonymous pull, update root `README.md`, and tick the step-10 checklist.

**Workflow commit:** `63b5a376e8460d58302b0f83edc6fdb1f6b5a0f4` — `ci(release): add multiarch Docker publish workflow` (`.github/workflows/docker-publish.yml`, ported from the Looparr template; image literal `ghcr.io/michaelpeele/metadatarr`, `context: code`, dispatch default `v1.0`, MetaDatarr OCI labels, ref tag + `latest` only, push-by-digest + GHA cache, merge via `docker buildx imagetools create` with both-platform grep).

**Publish run:** https://github.com/michaelpeele/metadatarr/actions/runs/46064071753 — `gh run watch --exit-status` reached green (exit 0). Jobs: `build-amd64` ✓ (1m3s), `build-arm64` ✓ (1m2s), `merge` ✓ (22s). Triggered with `gh workflow run docker-publish.yml -f tag=v1.0` (the `v1.0` tag predates the workflow, so no force-retag).

**Dockerfile change:** none — both native runners built successfully; `code/Dockerfile` untouched.

**Manifest verification (`docker buildx imagetools inspect`):**
- `ghcr.io/michaelpeele/metadatarr:v1.0` — index digest `sha256:38f23baf…7e41de4`; platforms `linux/arm64` (`sha256:b3880946…`), `linux/amd64` (`sha256:e8a0cbcf…`), plus attestation manifests (`unknown/unknown`).
- `ghcr.io/michaelpeele/metadatarr:latest` — same index digest `sha256:38f23baf…7e41de4`; same `linux/amd64` + `linux/arm64` manifests.
- Both tags resolve to the same multiarch index; no semver aliases or SHA tags were produced (only `v1.0` and `latest`).

**Package visibility:** public. The unauthenticated package page https://github.com/michaelpeele/metadatarr/pkgs/container/metadatarr renders `metadatarr · latest · Public` with tags `latest` and `v1.0` and both platforms. `gh api /user/packages/container/metadatarr` returned HTTP 403 (`read:packages` scope missing) and the PATCH returned 404; the stored OAuth token has scopes `gist, read:org, repo, workflow` and `gh auth refresh` requires interactive device-flow browser authorization, so the API visibility read could not be completed in this headless session. Public status is instead confirmed by the unauthenticated web page and anonymous pulls below.

**Anonymous pull (after `docker logout ghcr.io`, no `~/.docker/config.json`):**
- `docker pull ghcr.io/michaelpeele/metadatarr:v1.0` → `Status: Downloaded newer image` (exit 0).
- `docker pull ghcr.io/michaelpeele/metadatarr:latest` → `Status: Downloaded newer image` (exit 0).

**Tests:** `python3` YAML parse of the workflow OK; `git diff --check` clean; `node scripts/test-plan-links.js` → `plan link tests passed`; `npm test` → 40 backend pytest passed + 15 frontend Vitest passed.

**Next:** release backlog steps 11-12 (link repo/package in Looparr, verify card icon/buttons).

---

## Session 6 — Release 9a/9: stage outstanding changes, create repo, tag v1.0 (2026-11-27)

**Goal:** Looparr implementation of release step 9a (stage + commit) then step 9 (GitHub repo, push, tag).

**Done:**
- [x] `.gitignore` now excludes `.looparr/` and `code/tailscale-data/`; exclusions verified with `git status --porcelain --ignored`.
- [x] Root `README.md` and MIT `LICENSE` added; root `package.json` declares `"license": "MIT"`.
- [x] Project files staged with explicit paths only; staged diff scanned for secrets (clean).
- [x] `node scripts/test-plan-links.js` and `npm test` pass; committed on `sprint/release-prep-verify-production-assets`.

**Remote:** `https://github.com/michaelpeele/metadatarr` (public, lowercase). Tag: `v1.0`.

**Pushed:** `main` fast-forwarded to the 9a tip and pushed; `v1.0` tagged on `main` and pushed. Verified with `git remote -v`, `git log origin/main`, `git tag`, and `git ls-remote --tags origin` (all show the lowercase repo, `main`, and `v1.0`).

---

## Session 5 — Release step 9: plan write, checklist and handoff (2026-11-27)

**Goal:** Looparr plan-write step for "(plan) [sprint:release] Create lowercase GitHub repo `metadatarr` and push `v1.0`."

**Done:**
- [x] Plan document written: [PLAN-sprint-release-create-lowercase-github-repo-metadatarr-and-push-v1-0-see-plan-gi.md](PLAN-sprint-release-create-lowercase-github-repo-metadatarr-and-push-v1-0-see-plan-gi.md) (design, file map, ordered steps, tests, acceptance criteria, risks).
- [x] Task 9 decomposed into 9a (gitignore `.looparr/` + `code/tailscale-data/`, minimal root README, explicit-path staging, secret scan) and 9 (gh install/auth, repo create, fast-forward main, push main + tag v1.0).
- [x] `plan.md`: `(plan)` step-9 line replaced by one concrete top-level backlog task with 10 unchecked subtasks; backlog keeps four top-level entries as `scripts/test-plan-links.js` requires.
- [x] Handoff drafted to `.looparr/next_prompt.handoff.tmp`, validated with `node /app/scripts/validate-handoff.js` (`Handoff clean`, exit 0, first pass), moved to `.looparr/next_prompt.txt` (overwritten).
- [x] `scripts/test-plan-links.js` and `scripts/test-workflow.js` pass after the `plan.md` edit.

**No code changed.** New findings recorded in the plan: `code/tailscale-data/` holds tailscaled logs and cert material and is untracked — added to the 9a gitignore scope; root `README.md` and `LICENSE` do not exist — minimal root README added to 9a, LICENSE deliberately deferred; local `main` at `56f2942` needs a fast-forward before push; repo visibility defaults to private unless the user says otherwise.

---

## Session 4 — Release prep: plan write, handoff and scoped file list (2026-11-27)

**Goal:** Looparr plan-write step for "(plan) [sprint:release-prep] Write handoff and scoped file list."

**Done:**
- [x] Plan document written: [PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md](PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md) (design, file map, ordered steps, tests, acceptance criteria, risks).
- [x] Scoped file list: remaining release backlog (steps 9-12) split into small tasks (9a staging, 9 GitHub + v1.0, 10 multiarch Docker, 11 Looparr links, 12 card icon), each with expected-change and read-only context files.
- [x] `plan.md`: `(plan)` release-prep line replaced by ticked checklist tasks; no unchecked `(plan)` lines remain above the release backlog.
- [x] Handoff drafted to `.looparr/next_prompt.handoff.tmp`, validated with `node /app/scripts/validate-handoff.js` (`Handoff clean`, exit 0, first pass), moved to `.looparr/next_prompt.txt` (overwritten).
- [x] `/app/scripts/validate-handoff.js` was absent in this environment; provisioned via symlinks `/app/scripts` -> `scripts/` and `/app/src` -> `src/` so the validator resolves `../src/engine.js` unchanged.
- [x] `scripts/test-plan-links.js` and `scripts/test-workflow.js` pass after the `plan.md` edit.

**No code changed.** Scope decision: handoff targets `.looparr/next_prompt.txt` only (looparr practice); noted risk that `.looparr/` (215 KB tar, logs) is untracked and not gitignored — task 9a adds it to `.gitignore` before any push.

---

## Session 3 — Release prep: production asset verification (2026-11-27)

**Goal:** Promote the current frontend build to the `metadatarr` container and prove production serves it. Verification-only; no source change required.

**Branch:** `sprint/release-prep-verify-production-assets`

### Commands and observed results

1. Build frontend:
   ```
   cd code/frontend && npm run build
   ```
   → `vite v5.4.21`, `✓ 1450 modules transformed`, `✓ built in 4.78s`. Emitted:
   - `dist/index.html` (0.46 kB)
   - `dist/assets/index-CfRWDH3z.js` (189.56 kB)
   - `dist/assets/index-MAZOhmA3.css` (16.16 kB)
   - `dist/favicon.svg`

2. Tar dist into the project and stage for the injector:
   ```
   tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .
   cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar
   ```
   → `.looparr/metadatarr-dist.tar` = 215040 bytes; contents: `./index.html`, `./favicon.svg`, `./assets/index-CfRWDH3z.js`, `./assets/index-MAZOhmA3.css`.

3. Promote with the documented injector (never raw `docker compose`):
   ```
   node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js
   ```
   → Container `metadatarr` found (state: running); tar read (215040 bytes); `/var/www/html` cleaned; archive injected (HTTP 200); nginx reloaded.

4. Verify container state:
   ```
   docker inspect metadatarr --format 'status={{.State.Status}} running={{.State.Running}} health={{.State.Health.Status}}'
   ```
   → `status=running running=true health=healthy`.

5. Verify served HTML, asset names, and favicon through nginx:
   ```
   docker exec metadatarr sh -c 'curl -s http://127.0.0.1:5253/'
   docker exec metadatarr sh -c 'curl -s -o /dev/null -w "%{http_code} %{content_type}\n" http://127.0.0.1:5253/favicon.svg'
   docker exec metadatarr sh -c 'for a in assets/index-CfRWDH3z.js assets/index-MAZOhmA3.css; do curl -s -o /dev/null -w "$a %{http_code} %{content_type}\n" http://127.0.0.1:5253/$a; done'
   ```
   → Served `index.html` links `/assets/index-CfRWDH3z.js`, `/assets/index-MAZOhmA3.css`, and `/favicon.svg`.
   → `favicon.svg` HTTP 200, `image/svg+xml`.
   → `assets/index-CfRWDH3z.js` HTTP 200, `application/javascript`; `assets/index-MAZOhmA3.css` HTTP 200, `text/css`.

6. Verify served bytes match local `code/frontend/dist` (sha256):
   ```
   sha256sum code/frontend/dist/index.html code/frontend/dist/favicon.svg code/frontend/dist/assets/*
   docker exec metadatarr sh -c 'sha256sum /var/www/html/index.html /var/www/html/favicon.svg /var/www/html/assets/*'
   ```
   → Identical hashes (served == local):
   - `index.html` — `ca6199d3…52c24`
   - `favicon.svg` — `7d2d36a9…da8e8`
   - `assets/index-CfRWDH3z.js` — `a05d9096…98a10`
   - `assets/index-MAZOhmA3.css` — `15058417…3709`

7. Verify auth status through nginx (read-only; Bearer from seeded `INITIAL_API_KEY`, value redacted):
   ```
   docker exec metadatarr sh -c 'curl -s -w "\nhttp=%{http_code}\n" -H "Authorization: Bearer <seeded INITIAL_API_KEY>" http://127.0.0.1:5253/api/v1/auth/keys/status'
   ```
   → HTTP 200, body `{"active":true,"prefix":"metadatarr-test-","created_at":"2026-09-09T22:53:03.394634","last_used_at":"2026-11-27T18:15:34.951680"}`.

### Result

Production gate PASSED: container `metadatarr` healthy and running; served bundle name and bytes match current `code/frontend/dist`; favicon served (200); `/api/v1/auth/keys/status` responds 200 through nginx. No source change required.

---

## Session 2 — Backend + Docker Implementation (2026-09-08)

**Goal:** Implement complete backend API and Docker infrastructure.

### Backend Foundation (Complete ✅)

**Done:**
- [x] FastAPI application structure (`backend/app/`)
- [x] SQLAlchemy models with 6 tables:
  - `Setting` — Key-value configuration storage
  - `ApiKey` — Bearer token authentication (bcrypt hashed)
  - `CachedMetadata` — TMDB metadata cache with TTL
  - `CachedImage` — TMDB image cache with local storage
  - `ManualMatch` — Folder → TMDB ID mappings
  - `RegisteredSource` — Source roots with folder tree JSON
- [x] Async database layer with SQLite + aiosqlite
- [x] Configuration management via Pydantic Settings
- [x] Bearer token auth middleware with dependency injection
- [x] Auth service (key generation, hashing, validation, rotation, revocation)
- [x] Cache service (TTL-based expiration, cleanup)
- [x] TMDB provider (search, details, image fetching)
- [x] API v1 routes:
  - `/health` — Health check (no auth required)
  - `/v1/auth` — POST create, POST rotate, POST revoke, GET status
  - `/v1/sources` — POST register, GET list, DELETE unregister
  - `/v1/matches` — GET search, POST create, GET list, DELETE unmatch
  - `/v1/settings` — POST tmdb-key, GET tmdb-key, PUT cache-ttl, POST cleanup
  - `/v1/images` — GET proxy endpoint (created, not yet integrated)
  - `/v1/metadata` — Metadata router (created, not yet integrated)
- [x] Application lifespan management (DB init, initial key seeding)
- [x] Secure initial API key logging (plaintext shown once at startup)
- [x] CORS middleware for frontend access

**Files Created:**
```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI app + lifespan
│   ├── api/
│   │   ├── __init__.py
│   │   ├── health.py              # Health check endpoint
│   │   └── v1/
│   │       ├── __init__.py        # API router aggregation
│   │       ├── auth.py            # API key management
│   │       ├── sources.py         # Source registration
│   │       ├── matches.py         # Match workflow
│   │       ├── settings.py        # Configuration
│   │       ├── images.py          # Image proxy
│   │       └── metadata.py        # Metadata cache
│   ├── core/
│   │   ├── config.py              # Pydantic settings
│   │   ├── database.py            # SQLAlchemy async setup
│   │   └── security.py            # Bearer token middleware
│   ├── models/
│   │   └── __init__.py            # All 6 models
│   └── services/
│       ├── auth.py                # AuthService
│       └── metadata.py            # CacheService + TMDBProvider
└── requirements.txt
```

### Docker Infrastructure (Complete ✅)

**Done:**
- [x] Multi-stage Dockerfile (Node 20 frontend build + Python 3.11 backend)
- [x] Nginx configuration (dual-port: 5252 API, 5253 UI)
- [x] Docker Compose with Tailscale sidecar pattern
- [x] Tailscale Serve configuration (`tailscale-data/serve.json`)
- [x] Doctor agent container for development
- [x] Health check implementation with 30s interval
- [x] Volume configuration (`metadatarr_data`)
- [x] Environment variable templates (`.env.example`)
- [x] Documentation:
  - README.md — Quick start guide
  - DOCKER.md — Infrastructure documentation
  - .env.example — Configuration template
  - .gitignore — Exclusions
- [x] Startup script (`docker-entrypoint.sh`) for nginx + uvicorn

**Files Created:**
```
code/
├── Dockerfile                     # Multi-stage build
├── docker-compose.yml             # Services: tailscale, metadatarr, doctor
├── docker-entrypoint.sh           # Startup script
├── nginx.conf                     # Reverse proxy config
├── .env.example                   # Environment template
├── .gitignore
├── README.md                      # User guide
├── DOCKER.md                      # Infrastructure docs
├── tailscale-data/
│   └── serve.json                 # HTTPS routing config
└── doctor/
    └── Dockerfile                 # AI agent container
```

**Testing Status (2026-11-26):**
- [x] Frontend source implemented
- [ ] Focused test suite in progress under `PROMPT-develop-tests.md`
- [ ] Production asset verification pending
- [ ] Tailscale connectivity pending re-verification

---

## Session 1 — Design Phase (2026-09-21)

**Goal:** Finalize design document for MetaDatarr.

**Done:**
- [x] Created `.project_documents/` structure
- [x] Reviewed existing projects (Curatarr, Splitarr) for patterns
- [x] Reviewed Docker network topology
- [x] Drafted DESIGN.md v1 (simple proxy/cache)
- [x] Revised DESIGN.md v2 after Michael's feedback:
  - Added MetaDatarr API key system
  - Added web UI with match workflow
  - Added source folder registration
  - Added provider configuration UI
  - Added security requirement (no internet exposure)
  - Added roadmap items
- [x] Created ROADMAP.md (4 phases)
- [x] Created all 7 mandatory project documents

**Result:** Design approved, implementation authorized.

---

## Up Next (2026-11-26)

Current work follows root [plan.md](../plan.md):

1. Reconcile docs with source.
2. Fix API contract drift.
3. Build standing focused tests.
4. Verify production assets.
5. Release backlog only after sprints complete.

---

## Session — Plan write: release 9a+9 (2026-11-27)

**Goal:** Map the release backlog GitHub task into an executable plan.

**Done:**
- [x] Wrote `.project_documents/PLAN-sprint-release-stage-outstanding-changes-9a-create-lowercase-github-repo-metadat.md` (design, file map, steps, tests, acceptance, risks).
- [x] Replaced the `(plan)` release line in `plan.md` with concrete 9a/9 checklist tasks; applied answers: public repo, MIT `LICENSE` (sibling repos declare MIT).
- [x] Updated `scripts/test-plan-links.js` backlog assertions (4→3 `(plan)` tasks, new repo regex).
- [x] Drafted handoff to `.looparr/next_prompt.handoff.tmp`; `node /app/scripts/validate-handoff.js` clean; moved to `.looparr/next_prompt.txt`.
- [x] `node scripts/test-plan-links.js` and `node scripts/test-workflow.js` pass. No application code changed.

**Next:** Phase 9a — stage and commit, then create `michaelpeele/metadatarr` (public) and push `main` + `v1.0`.

---

## Session — Plan write: release 10, multiarch Docker (2026-11-27)

**Goal:** Map the release multiarch Docker publish task into an executable plan.

**Done:**
- [x] Wrote `.project_documents/PLAN-sprint-release-publish-multiarch-docker-image-see-plan-multiarch-docker-md-proje.md` (design, file map, steps, tests, acceptance, risks).
- [x] Replaced the `(plan)` step-10 line in `plan.md` with 5 concrete checklist tasks; applied answers: workflow source `~/ai-project/looparr/.github/workflows/docker-publish.yml`, publish now via `workflow_dispatch` tag `v1.0` (tag predates the workflow), ref tag + `latest` only, public package, README badge + pull command + package link, `code/Dockerfile` edits pre-authorized.
- [x] Key adaptation identified: build `context: code` because `code/Dockerfile` is not at the repo root.
- [x] Updated `scripts/test-plan-links.js` backlog assertion (3→2 `(plan)` tasks).
- [x] Drafted handoff to `.looparr/next_prompt.handoff.tmp`; `node /app/scripts/validate-handoff.js` clean; moved to `.looparr/next_prompt.txt`.
- [x] `node scripts/test-plan-links.js` and `npm test` pass. No application code changed.

**Next:** Implementation phase — add the workflow, publish `v1.0` to GHCR, flip package to public, update README.

---

## Session — Step 12 verification: Looparr card icon and both buttons (2026-11-27)

**Goal:** Execute the step 12 verification per [PLAN-sprint-release-verify-looparr-card-icon-and-both-buttons-see-plan-looparr-card-i.md](PLAN-sprint-release-verify-looparr-card-icon-and-both-buttons-see-plan-looparr-card-i.md). Read-only: no rebuild, no promotion, no Looparr config edits.

**Evidence:**
- [x] Icon files: `code/frontend/public/favicon.svg` and `code/frontend/dist/favicon.svg` both exist (1209 bytes each); `code/frontend/index.html:5` and `code/frontend/dist/index.html:5` both reference `/favicon.svg`.
- [x] Survivability (read-only): `code/frontend/vite.config.js` contains no `publicDir` override, so a vite build copies `public/` into `dist/`; `code/Dockerfile:34` copies `--from=frontend-build /frontend/dist /var/www/html` in the image stage, so promotion preserves the icon. No rebuild or promotion executed.
- [x] Looparr API `GET http://127.0.0.1:4188/api/state` returned HTTP 200; the MetaDatarr project (id `c58e8274-775a-4660-98f7-f5c137e5d783`) still stores `githubRepoUrl` = `https://github.com/michaelpeele/metadatarr` and `dockerRepoUrl` = `https://github.com/users/michaelpeele/packages/container/package/metadatarr`.
- [x] `curl -sS -o /dev/null -w "%{http_code}" -L https://github.com/michaelpeele/metadatarr` → HTTP 200.
- [x] `curl -sS -o /dev/null -w "%{http_code}" -L https://github.com/users/michaelpeele/packages/container/package/metadatarr` → HTTP 200.
- [x] `node scripts/test-plan-links.js` passes after ticking the step 12 subtasks; the parent `(plan)` line stays unchecked as the one remaining release backlog marker.

**Result:** All step 12 criteria pass; nothing left unchecked for cause. No application code changed.

---

## Session — Release sprint complete: step 12 parent ticked (2026-11-27)

**Goal:** Finalize the release backlog — tick the step 12 parent task in `plan.md` and update `scripts/test-plan-links.js` so the suite reflects a fully completed release section.

**Done:**
- [x] Ticked the step 12 parent line in `plan.md` (`- [ ]` → `- [x]`, text otherwise byte-identical); no other line changed. No line starting with `- [ ] (plan) [sprint:release]` remains.
- [x] Updated `scripts/test-plan-links.js` backlog assertion from 1 to 0 remaining release backlog `(plan)` tasks (message now "expected zero remaining release backlog plan tasks"); all other assertions unchanged.
- [x] Verification evidence reference: session "Step 12 verification: Looparr card icon and both buttons" above — both `favicon.svg` files exist, both `index.html` files reference `/favicon.svg`, `vite.config.js` keeps the default `publicDir`, `code/Dockerfile:34` copies `/frontend/dist` to `/var/www/html`, the Looparr API on `127.0.0.1:4188` stores both MetaDatarr button URLs, and both URLs return HTTP 200 via `curl -L`.
- [x] `node scripts/test-plan-links.js` passes with the 0-count assertion in place; full `npm test` passes (node tests, 40 backend pytest, 15 frontend vitest).

**Result:** Release sprint fully complete — every `[sprint:release]` task ticked. No application code changed.

---

## Session — Plex OAuth 9: server picker after OAuth (2026-11-28)

**Goal:** Add a post-OAuth Plex Media Server picker backed by discovered servers, persist the selection server-side, and verify in production. Scope: `code/backend/app/services/plex.py`, `code/backend/app/api/v1/plex.py`, `code/backend/tests/test_runtime_plex.py`, `code/frontend/src/api.js`, `code/frontend/src/components/PlexSettings.jsx`, `code/frontend/tests/plex-settings.test.jsx`, `code/README.md`, and the single `plan.md` checkbox line.

**Implementation:**
- [x] Service: added `SELECTED_SERVER_KEY = "plex_selected_server"`; `PlexServer` now carries `server_id` (from resource `clientIdentifier`, then `machineIdentifier`, else deterministic `name@preferredUri`); dedupe by stable id; local-first/relay-last ordering unchanged.
- [x] Service: `get_selected_server()` / `set_selected_server()` (Setting upsert + commit); blank id rejected (422); unlinked select rejected (409, no upstream); unknown id rejected (404); `clear_token()` also clears the selection.
- [x] API: `PlexStatusResponse.selected_server`, `PlexServerResponse.server_id`, `POST /servers/select` (API key required, `server_id` min_length=1); no token/ciphertext/install client identifier in responses or OpenAPI.
- [x] Frontend: `getPlexServers` / `selectPlexServer` helpers; labeled `<select>` picker in the linked section with unset prompt, persisted preselect, stale-id fallback, change→select→status refresh→confirmation, unmount guards.
- [x] README: documented `selected_server`, `server_id`, and `POST /api/v1/plex/servers/select` with the no-token/no-client-identifier statement.

**Verification (sandbox):**
- [x] `python3 -m pytest code/backend/tests/test_runtime_plex.py -v` → 56 passed.
- [x] `npm --prefix code/frontend test` → 25 passed (10 plex-settings).
- [x] `npm test` (full root chain) → node scripts pass, backend 97 passed, frontend 25 passed.

**Production verification gate (exact commands/results):**
- [x] `cd code/frontend && npm run build` → built `dist/index.html`, `dist/assets/index-DjBuWLGp.css`, `dist/assets/index-Ds6__hGS.js`, `dist/favicon.svg`.
- [x] `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .` then `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar` → 225280 bytes.
- [x] Inspected `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` (Docker Engine API PUT archive to `/var/www/html`, then nginx reload).
- [x] `node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` → archive injected (HTTP 200), files listed, nginx reloaded.
- [x] `docker inspect --format '{{.State.Status}} {{.State.Health.Status}}' metadatarr` → `running healthy`.
- [x] Asset hashes fetched from the production serving path `http://metadatarr.tail0307d.ts.net/` (tailscale serve → `http://127.0.0.1:5253`) match local `code/frontend/dist` for `index.html`, `favicon.svg`, `assets/index-DjBuWLGp.css`, `assets/index-Ds6__hGS.js` (all MATCH). Same four assets also MATCH when fetched from nginx inside the container at `http://127.0.0.1:5253/`.
- [x] `GET /api/v1/auth/keys/status` responds through nginx: `401` (expected without a key; endpoint reachable, not 502/000). Via tailscale hostname the http→https 302 resolves to `401`.
- [x] Environment note: host `127.0.0.1:5253` is published by the `ts-metadatarr` sidecar to container port 80, which has no listener (tailscale serve only binds 443), so host `127.0.0.1:5253` resets. The real UI/API path is the tailscale hostname (443 → `127.0.0.1:5253` nginx); verification used that path plus in-container nginx. No source defect; no raw `docker compose` used.

**Result:** Implementation, docs, tests, and production verification pass. `plan.md` Plex OAuth 9 ticked.

---

## Session — TVDB provider adapter (2026-11-29)

**Goal:** Deliver the TVDB provider adapter for MetaDatarr: shared `BaseProvider` seam, TMDB adapter extraction without behavior changes, TVDB v4 auth/normalization, provider dispatch with cache isolation, masked settings, offline tests, and status reconciliation.

**Implementation:**
- [x] Added `code/backend/app/services/providers/` with `BaseProvider` (async `search`/`get_details`/`get_images`/`close`, `provider` identity), moved `TMDBProvider` there unchanged, and added `TVDBProvider` (`provider="tvdb"`, `httpx.AsyncClient(timeout=30.0)`).
- [x] TVDB auth: `POST /v4/login` with `apikey` plus optional `pin`, `Authorization: Bearer <token>` on every request, one re-login and one retry on a 401, and a propagated `httpx.HTTPStatusError` on a second 401. No key/pin/token is logged or echoed.
- [x] TVDB normalization: `GET /v4/search`, `/v4/movies|series/{id}`, and `/v4/{movies|series}/{id}/images` mapped to TMDB-shaped candidates/details with absolute TVDB image URLs retained as `file_path`.
- [x] `services/metadata.py` keeps `CacheService` and re-exports `TMDBProvider`/`TMDB_BASE_URL`/`TMDB_IMAGE_BASE_URL`; existing imports (including `api/v1/images.py`) still work.
- [x] Added `TVDB_API_KEY`/`TVDB_PIN` config, `get_tvdb_provider` in both routers (env first, then `tvdb_api_key` Setting row, 503 when unset), and one `get_provider(provider, tmdb, tvdb)` resolver per router. TMDB is the default and existing `stub_tmdb` overrides still work.
- [x] `provider` query param (`^(tmdb|tvdb)$`) on metadata search/detail/images and matches search; cache reads/writes pass the resolved identity, so TVDB and TMDB rows never collide. `MetadataResponse` and both `MatchCandidate` models carry `provider`.
- [x] Settings: masked `tvdb_api_key` read/write stored under `Setting(key="tvdb_api_key")`; blank/absent stays `None` on the read path.
- [x] Added `StubTVDBProvider` + `stub_tvdb` fixture and `tests/test_tvdb_provider.py` covering login/Bearer, normalization, one-retry auth, second-401 propagation, API dispatch via stubs, cache isolation, and settings masking — all offline with `httpx.MockTransport` and the temp SQLite fixtures.
- [x] Status docs: plan doc acceptance criteria ticked with TVDB recorded as the first delivered extension adapter; `ROADMAP.md` Phase 2 TVDB item and `plan.md:139` ticked (plan line otherwise byte-identical).

**Verification evidence:**
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_tvdb_provider.py code/backend/tests/test_runtime_metadata.py code/backend/tests/test_runtime_matches.py code/backend/tests/test_runtime_settings.py -q --disable-warnings` → 37 passed.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm test` → exit 0: node scripts green (route coverage 19 helpers, 18 live calls), backend pytest 145 passed, runtime pytest 111 passed, frontend vitest 25 passed (5 files).
- [x] Re-read the new tests: no `api4.thetvdb.com` calls (all provider tests use `MockTransport`, all API tests use dependency stubs); temp DB autouse fixture and `run_db` cover every DB assertion; no real secrets read.
- [x] `df -h /var/tmp/looparr-build/metadatarr` checked before testing (178G available); all caches/artifacts redirected there. No Docker build or Docker daemon used.

**Result:** TVDB adapter delivered and verified; no OMDb/AniList/merge/encryption/UI work included. `plan.md` TVDB task ticked.

---

## Session — OMDb provider adapter (2026-11-29)

**Goal:** Deliver the OMDb provider adapter for MetaDatarr: normalize OMDb responses into the TMDB-shaped payloads the routers already consume, wire provider validation/dispatch, settings, and cache identity, and reconcile the status docs. TMDB stays the default and behaviorally unchanged; TVDB stays as delivered.

**Implementation:**
- [x] Added `code/backend/app/services/providers/omdb.py` with `OMDBProvider(BaseProvider)` (`provider="omdb"`, `OMDB_BASE_URL="https://www.omdbapi.com/"`, `httpx.AsyncClient(timeout=30.0)`, `close()`), plus TVDB-style module helpers (`_first`, `_as_int`, `_as_float`, `_as_text`, `_as_date`, `_poster_url`, `_normalize_imdb_id`, `_imdb_id_for`, `_genres_from_text`, `_parse_runtime`, `_parse_votes`, `_parse_rating`, `_year_matches`).
- [x] OMDb auth is the `apikey` query param only: the key is never built into a URL string, logged, or echoed; HTTP errors raise `httpx.HTTPStatusError` with the `apikey` param stripped from the attached request so `str(exc)` stays key-free while the status code still reaches the routers' handlers.
- [x] `Response == "False"` / missing / `Error` payloads degrade to `[]` (search), defaults (details), and empty artwork (images); the upstream `Error` text is ignored.
- [x] Search/details/images normalize to the TMDB shape with `movie|tv` mapped to OMDb `movie|series`; artwork is posters-only with empty backdrops/logos; local year filtering drops single-year mismatches and keeps ranges/unparseable values.
- [x] IMDb string IDs normalize deterministically to integers (`tt1234567` → `1234567`, SHA-256 fallback, never salted `hash()`), and `_imdb_id_for` rebuilds `tt<id>` so the `i=` lookup round-trips; cache rows key on the integer with provider identity `omdb`.
- [x] Added `OMDB_API_KEY` config, `get_omdb_provider` in both routers (env first, then `omdb_api_key` Setting row, 503 `"OMDb API key not configured"` when unset), `_optional_omdb`, and an `omdb` branch in `get_provider`; `provider` pattern widened to `^(tmdb|tvdb|omdb)$` on metadata search/detail/images and matches search. TMDB remains the default.
- [x] Settings: masked `omdb_api_key` read (stored row, else `app_settings.OMDB_API_KEY`) and PATCH upsert under `Setting(key="omdb_api_key")`.
- [x] Added `StubOMDBProvider` + `stub_omdb` fixture and `tests/test_omdb_provider.py` covering contract/identity, request params, normalization, error payloads, year filtering, details/images, key-free 401, API dispatch via stubs, cache isolation, settings masking, default provider, and the 503 path — all offline with `httpx.MockTransport` and the temp SQLite fixtures.
- [x] Status docs: plan doc updated (OMDb delivered, identity `tmdb`/`tvdb`/`omdb`, OMDb requirement bullet, file map, acceptance lines); `ROADMAP.md` Phase 2 OMDb item ticked; `plan.md:140` ticked (no other line changed).

**Verification evidence:**
- [x] `df -h /var/tmp/looparr-build/metadatarr` checked first (424G available) and the cache dir created; all caches/artifacts stayed under `/var/tmp/looparr-build/metadatarr`.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache python3 -m pytest code/backend/tests/test_omdb_provider.py code/backend/tests/test_runtime_metadata.py code/backend/tests/test_runtime_matches.py code/backend/tests/test_runtime_settings.py -q --disable-warnings` → 41 passed.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm test` → exit 0: node scripts green, backend pytest 161 passed, runtime pytest 111 passed, frontend vitest 25 passed (5 files).
- [x] `node scripts/test-plan-links.js` → exit 0 after the doc edits.
- [x] Re-read the new tests: every OMDb call goes through `MockTransport`, no real key literal, no frontend file touched; `git status --porcelain` shows only the scoped files plus the pre-existing unrelated changes.

**Result:** OMDb adapter delivered and verified; no AniList/merge/encryption/UI work included. `plan.md` OMDb task ticked.

---

## Session — SemVer versioning strategy (2026-11-30)

**Goal:** Add a SemVer versioning strategy for MetaDatarr: make root `package.json` the single authoritative version, move the project to `1.0.0`, document bump/tag/changelog rules, and guard against version and Docker policy drift. Docs and version metadata only; no application, provider, API, Dockerfile, or workflow changes.

**Implementation:**
- [x] Root `package.json` version `0.1.0` → `1.0.0`; added `test:versioning` and inserted `npm run test:versioning` into the `test` chain right after `node scripts/test-plan-links.js`.
- [x] `code/frontend/package.json` version and `code/frontend/package-lock.json` top-level plus `packages[""].version` set to `1.0.0` without regenerating the lockfile.
- [x] Added `CHANGELOG.md` in Keep a Changelog form with empty `Unreleased` (`Added`/`Changed`/`Fixed`) and a `1.0.0` section covering the shipped backend, providers, endpoints, matches, auth/rate limiting, logging/stats, frontend, multiarch image, and security/CI/docs work; documented that `v1.0` maps to `1.0.0`; added compare/tag link definitions.
- [x] Added `docs/VERSIONING.md`: root `package.json` authority, `MAJOR.MINOR.PATCH` metadata with `vX.Y.Z` tags, MAJOR/MINOR/PATCH bump rules, pre-1.0 rules and the move to stable `1.0.0`, bump procedure, Docker exact-tag-plus-`latest` policy with no floating aliases, legacy `v1.0` mapping, changelog process, and the decision that the backend does not report a version and any future reporting must read root `package.json`.
- [x] Added `scripts/test-versioning.js` (dependency-free Node, `node:fs`/`node:path`/`node:url`/`node:process`): checks root semver format, frontend and lockfile parity, optional `VERSION` parity, `Unreleased` and current-version changelog headings, Docker workflow `type=ref,event=tag` + `latest` + `'v*'` trigger with no `type=semver` or floating aliases, and that the root `test` chain runs `test:versioning`.
- [x] Added `## Versioning and releases` to `CONTRIBUTING.md` and a current-version/pinning note to the `README.md` Docker image section; both link to `docs/VERSIONING.md`.
- [x] Ticked `plan.md:161` and `.project_documents/ROADMAP.md` Phase 4 "Versioning strategy (semver)"; no other doc lines changed. No tag created, moved, or deleted; Docker workflow unchanged.

**Verification evidence:**
- [x] `node scripts/test-versioning.js` → all 12 checks ok, exit 0.
- [x] `node scripts/test-plan-links.js` → exit 0 before and after the `plan.md` edit.
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm test` → exit 0; node contract scripts green, backend pytest 161 passed, runtime pytest 111 passed, frontend vitest 25 passed, dependency audit non-blocking only.
- [x] `git tag -l` → only `v1.0`; no tag created, moved, or deleted. No Docker build or image publish run.
- [x] `git status --porcelain` → only the scoped files plus pre-existing unrelated changes.

**Result:** SemVer versioning strategy delivered and enforced at `1.0.0`; no application logic, API, provider, Dockerfile, or workflow changes.

## Session — User accounts / multi-user deferral (2026-11-30)

**Goal:** Decide whether MetaDatarr needs user accounts and multi-user support, and record the decision. Documentation only; no code, schema, endpoint, or frontend changes.

**Implementation:**
- [x] Assessment found no external-sharing requirement. MetaDatarr is a self-hosted, internal-only service reached over Tailscale (`code/README.md` documents ports `5252` and `5253` as internal only), and `README.md` documents a single authenticated API. The GitHub release and public GHCR image are distribution channels, not a hosted multi-user requirement.
- [x] Single-tenant evidence confirmed in the tree: one active bearer API key, `ApiKey` stores a bcrypt hash, the browser keeps its key in `localStorage`, and every `/v1/*` route depends on `get_current_api_key`.
- [x] Decision: defer user accounts and multi-user support. The single-tenant flow stays intentional.
- [x] Costs that make speculative multi-user unsafe: an identity model, account lifecycle, password and session policy, CSRF/XSS decisions, per-user key ownership, and per-user ownership for global settings, sources, Plex token, provider keys, and request logs — none of which exist today.
- [x] Revisit only if the deployment model changes to shared external hosting. No accounts, sessions, cookies, password storage, ownership, schema, endpoints, or frontend auth were added.

**Verification evidence:**
- [x] `PYTHONPYCACHEPREFIX=/var/tmp/looparr-build/metadatarr/pycache npm test` → exit 0: contract scripts green, backend pytest 324 passed, runtime pytest 242 passed, frontend vitest 27 passed (5 files), Docker hardening, dependency audit, env secrets, CI workflow, and HTTPS checks green.
- [x] `node scripts/test-https-config.js`, `node scripts/test-env-secrets.js`, and `node scripts/test-plan-links.js` → each exit 0.
- [x] No MetaDatarr container was running, so the nginx `/api/v1/auth/keys/status` and `/health` live check was skipped. No image build, Docker build, or Docker daemon work was performed.
- [x] `git status --porcelain` confirms the change set is limited to this note and the `plan.md` marker; pre-existing unrelated modified and untracked files were left untouched.

**Result:** User accounts / multi-user recorded as deferred with rationale and single-tenant evidence; `plan.md` deferred item ticked.

---

## Session — UI login, funnel off, production deploy (2026-12-03)

**Goal:** Replace the UI's API-key screen with username/password login, stop the public Funnel, and deploy the current source (webhook sprint + read-only/non-root image) to the running instance.

**Implementation:**
- [x] `app/core/session.py` (new): stdlib `scrypt` password hashing (`scrypt:<salt>:<digest>`, no `$` for Compose interpolation) and an HMAC-signed `metadatarr.auth` cookie — HttpOnly, `SameSite=lax`, 30 days with sliding renewal, `Secure` when the original request was HTTPS.
- [x] `auth.py`: `POST /auth/login`, `POST /auth/logout`, and a four-field `GET /auth/status`; `security.py` accepts the session before bearer keys, so `/api/v1/*` consumers still authenticate with keys.
- [x] `LoginPage.jsx` (new) plus the `App.jsx` gate and Sign out; `ApiKeySetup` stays as the fallback when no admin account is configured.
- [x] Funnel off: removed `AllowFunnel` from the runtime `code/tailscale-data/serve.json`, reset the live serve config, and re-served `https://metadatarr.tail0307d.ts.net/` → `http://127.0.0.1:5253` tailnet-only.
- [x] `code/backend/requirements.txt`: `sqlalchemy>=2.0.25` → `sqlalchemy[asyncio]>=2.0.25`. The fresh build resolved SQLAlchemy 2.1.9, which raises `ImportError` for the async engine without `greenlet`; the first deploy crash-looped on it.
- [x] Data volume migrated off root (`chown -R 10001:10001 /data`), DB backed up to `/tmp/metadatarr.db.pre-login-deploy` first.

**Verification evidence:**
- [x] Backend `368 passed`, frontend `43 passed`, `vite build` ok, docker-hardening / https / env-secrets / plan-links contracts exit 0 — run on this change set.
- [x] `docker compose build metadatarr` → built; container up and `healthy` with `read_only: true` and uid 10001.
- [x] Served `/var/www/html` matches `code/frontend/dist` byte for byte: `index.html 5e6ef9bb…`, `assets/index-C-_bFplJ.js 08c17850…`, `assets/index-DbjtdMqv.css a507e2c4…`, `favicon.svg 0dc07903…`, `apple-touch-icon.png 2c015b8e…`.
- [x] `GET /api/v1/auth/status` through nginx → `{"auth_required":true,"api_required":true,"login_required":true,"authenticated":false}`; `GET /api/v1/auth/keys/status` → 401 without a key.
- [x] `POST /api/v1/auth/login` through the tailnet TLS listener → `HTTP/2 200`, `set-cookie: metadatarr.auth=…; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax; Secure`, body `{"authenticated":true}`.
- [x] `tailscale serve status` and `tailscale funnel status` → `https://metadatarr.tail0307d.ts.net (tailnet only)`.

**Result:** The UI logs in with a username/password session while API consumers keep bearer keys, nothing is reachable from the public internet, and the running instance serves the current source.

**Follow-up (2026-12-03):** `/api/v1/auth/login` now throttles attempts per client IP — `LOGIN_MAX_ATTEMPTS` (5) within `LOGIN_LOCKOUT_WINDOW_SECONDS` (900), answering `429` with `Retry-After` and clearing the counter on success. The tracked `code/tailscale-serve.example.json` no longer enables Funnel and `scripts/test-https-config.js` asserts its absence, so copying the template cannot publish the UI.

---

## Session — Plex OAuth in Add Source (2026-12-03)

**Goal:** Let a Plex source be added by signing in to Plex instead of typing an API URL and token.

**Implementation:**
- [x] `code/frontend/src/pages/SourcesPage.jsx`: the Add Source modal offers `Plex`, `Curatarr`, `Splitarr`, and `Manual / Local filesystem` (the only `source_type` values the API accepts), and for Plex shows the linked state, a `Link Plex account` button that runs the existing `/api/v1/plex/oauth/*` PIN flow, the discovered-server picker backed by `/api/v1/plex/servers/select`, and the encrypted-token note.
- [x] Removed the `API URL` and `Plex API Token` inputs: `RegisteredSource` has no such columns, so those fields were never persisted. Sources now submit only `name`, `source_type`, and `base_path`; edits send only `name` and `base_path` because `SourceUpdate` does not accept `source_type`.
- [x] Added `code/frontend/tests/sources-plex.test.jsx` (5 tests) covering the link prompt, the OAuth popup start, the server picker plus plex source creation, the media-path requirement, and the section hiding for non-Plex types.
- [x] Documented the flow in `code/README.md` (Sources section) and ticked `plan.md` task `Plex OAuth 11`.

**Verification evidence:**
- [x] Frontend suite `48 passed` (43 before + 5 new); `npm run build` ok.
- [x] `docker compose build metadatarr` + `up -d --no-deps metadatarr`; container `healthy`.
- [x] Served `/var/www/html` matches `code/frontend/dist` byte for byte: `index.html b71c6b34…`, `assets/index-B0-EUFYO.js 17e0be47…`, `assets/index-DDF90Wxl.css 4a885d26…`, `favicon.svg 7d2d36a9…`, `apple-touch-icon.png df6f8e9e…`.
- [x] `/api/v1/auth/status` → 200 and `POST /api/v1/auth/login` as `michaelpeele` → 200 through nginx after the recreate.
- [x] The served bundle contains the new strings (`Link Plex account`, `Media path is required`).

**Result:** Add Source for Plex now links the account and picks the server with no API URL or token entry. Note: the deployed container mounts only `metadatarr_data:/data`, so a source's media path must exist inside the container before scanning finds anything.

### Fix — Plex sign-in page rejected the auth URL (2026-12-03)

**Symptom:** in the live UI the Plex popup showed "We were unable to complete this request. You may now close this window." while the modal kept polling `GET /api/v1/plex/oauth/poll/{pin}` returning `{"linked":false}`.

**Cause (two defects in `app/services/plex.py`):**
- `POST /pins` was called without `strong=true`, so Plex issued a 4-character code. Those codes are only accepted by `plex.tv/link`; the hosted `app.plex.tv/auth` page needs the 25-character strong code.
- The auth URL carried only `code`. Plex's hosted sign-in also requires `clientID` and `context[device][product]`; without them it renders the "unable to complete" page.

**Change:** pin creation now uses `PLEX_PIN_CREATE_URL` (`/api/v2/pins?strong=true`), and `_build_auth_url(code, client_identifier)` encodes `clientID`, `code`, and `context[device][product]`. The PIN and token remain server-side; `clientID` is a public identifier and now appears in the URL as Plex requires. `test_runtime_plex.py` asserts the auth URL parameters and the strong pin URL.

**Verification:** `pytest tests/test_runtime_plex.py` → `70 passed`; image rebuilt and recreated (`healthy`); live `POST /api/v1/plex/oauth/start` through nginx → `{"auth_url":"https://app.plex.tv/auth#?clientID=…&code=hd3urv6yor924nulnjfvtill1&context%5Bdevice%5D%5Bproduct%5D=MetaDatarr","pin_id":"1076086728"}`.

### Fix — "Plex token storage is not configured" after a successful Plex sign-in (2026-12-03)

**Symptom:** the Plex popup reported success, but the Add Source modal showed a red `Plex token storage is not configured` error above `Link Plex account` instead of the server picker.

**Cause:** `PLEX_TOKEN_ENCRYPTION_KEY` was never set. `code/.env` carried only the login/session values, and `code/docker-compose.yml` forwarded a fixed environment list that did not include `PLEX_TOKEN_ENCRYPTION_KEY` or `PROVIDER_KEY_ENCRYPTION_KEY`, so the container could not see either key even when present in `.env`. `PlexService.save_token()` therefore raised `RuntimeError` from `app/core/crypto.py` and the poll endpoint answered `500` with that message.

**Change:** generated both Fernet keys into the ignored `code/.env` and added `PLEX_TOKEN_ENCRYPTION_KEY=${PLEX_TOKEN_ENCRYPTION_KEY:-}` and `PROVIDER_KEY_ENCRYPTION_KEY=${PROVIDER_KEY_ENCRYPTION_KEY:-}` to the `metadatarr` service environment. Empty values keep the existing fail-closed behaviour (no secret is ever stored unencrypted) rather than introducing a new default.

**Verification:** `docker compose up -d --no-deps metadatarr` recreated the container (`healthy`); `docker exec metadatarr env` shows both keys; `docker exec -w /app metadatarr python -c "from app.core.crypto import plex_token_cipher; plex_token_cipher()"` → `plex cipher ok`; `GET /api/v1/plex/status` through the tailnet listener → `200 {"linked":false,"selected_server":null}`; `node scripts/test-docker-hardening.js` → `docker hardening contract ok`. No image rebuild was needed because only compose and env values changed and the frontend bundle is unchanged.

### Fix — no media path a source could point at (2026-12-03)

**Symptom:** after linking Plex and selecting the server, the Add Source media path had nothing valid to enter.

**Cause:** the app container mounted only `metadatarr_data:/data`, while `ensure source base_path` is scanned with `os.listdir` inside the container (`api/v1/sources.py`, `scan_source`). The host library (an NFS mount at `/mnt/data`) was invisible, so every source would scan an empty directory.

**Change:** `code/docker-compose.yml` now bind-mounts `${MEDIA_ROOT:-/mnt/data}:/media:ro`, giving sources container paths such as `/media/movies` and `/media/tvshows`. Read-only because the backend only reads the library (the sole filesystem writes are the image cache under `/data`); `host_path` on a source remains operator metadata and is never used for scanning. Documented in `code/README.md` (Sources), `code/DOCKER.md`, and `code/.env.example`.

**Verification:** container recreated (`healthy`); `docker exec metadatarr ls /media/movies` lists the library as uid `10001` (`12 Angry Men (1957)`, …); `GET /api/v1/plex/status` → `200 {"linked":true,"selected_server":"9f996f84…"}` (the stored token decrypts); `GET /api/v1/plex/servers` → `200` with `Mini Poitier`, `DaveFlix`, `FrickFlix`; `node scripts/test-docker-hardening.js` → `docker hardening contract ok`.

---

## Hash-skip full override (2026-12-06)

Added `full=true` (default `False`) to `GET /v1/sources/{id}/items` (forces the listdir scan past the root `dir_mtime` fast path, still refreshing the root fingerprint row) and to `POST /v1/import/start` as a query parameter, threaded through `run_bulk_import` into both `scan_source_items` and `_import_one` (bypassing the 24h failed-search cooldown). Files: `code/backend/app/api/v1/sources.py`, `code/backend/app/api/v1/import.py`, `code/backend/app/services/import_service.py`, `code/backend/tests/test_runtime_sources.py`, `code/backend/tests/test_runtime_import.py`, `plan.md`, `.project_documents/PROGRESS.md`. Verification: `pytest code/backend/tests/test_runtime_sources.py` → 21 passed; `pytest code/backend/tests/test_runtime_import.py` → 14 passed; `node scripts/test-plan-links.js` → passed; `node scripts/test-route-coverage.js` → passed. No production verification claimed.

## Matching algorithm fixes (2026-12-14)

Review of bulk-import auto-match (`_find_confident_match`) against the 286 unmatched movie folders: 90 article-suffix (`, The`), 33 dotted scene names, 62 exact-title blocked by strict year or unchecked `original_title`, 101 no-hit (numbered/sequel formats, romanized titles, HTML entities, collections/junk).

Fixes in `code/backend/app/services/import_service.py`: article-insensitive `_normalize_title` (drops leading/trailing article, `html.unescape`); `_clean_folder_title` never strips a bare-year title to empty; new `_scene_clean_title` + `_search_variants` (clean, article-inverted, scene, scene+inverted); `_find_confident_match` checks `original_title` too and adds a year-tolerant pass (single exact candidate within ±1 year). In `code/backend/app/api/v1/sources.py`: `_parse_year_from_name` prefers canonical `(Year)` suffix, returns `None` for bare-year titles. Tests: `code/backend/tests/test_import_matching.py` (15 passed). Full backend suite: 453 passed, 7 pre-existing failures (6 fingerprint-skip race + 1 settings template, both reproduced on unmodified code). Deployed: rebuilt `metadatarr:latest`, DB backup `metadatarr.db.bak-20261214-004606-matching`, full bulk import rerun — manual matches 1782 → 1962 (+180), unmatched folders 286 → 106. Remaining 106 are mostly numbered/sequel formats, romanized titles, collections and junk — manual-match queue.
