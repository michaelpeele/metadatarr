# MetaDatarr self-management plan

## Production verification gate (read first)

Production has shipped stale assets before. A source-changing task is not complete until all checks pass: Build from current source: `cd code/frontend && npm run build`; promote via documented injector, never raw `docker compose`; confirm container `metadatarr` healthy; Confirm served HTML, CSS, JS, and `favicon.svg` match local `code/frontend/dist`; Confirm `/api/v1/auth/keys/status` responds through nginx; Only then mark the task `[x]` and write handoff.

Standing workflow: [PROMPT-sandbox-first.md](.project_documents/PROMPT-sandbox-first.md). Standing tests: [PROMPT-develop-tests.md](.project_documents/PROMPT-develop-tests.md). Design decisions: [DESIGN.md](.project_documents/DESIGN.md) wins on conflict.

Previous completed plan archived: [PLAN-archive-completed-plan-pre-hash-skip.md](.project_documents/PLAN-archive-completed-plan-pre-hash-skip.md). Hash-skip context: [PLAN-hash-skip-overview.md](.project_documents/PLAN-hash-skip-overview.md).

Each task below is title-only. Detail lives in linked topic file. Executor reads linked file only, plus files it names.

## Sprint: hash-skip fast scans

- [x] [sprint:hash-skip] Write `last_scanned_at` on successful source scan — see [PLAN-hash-skip-last-scanned-at.md](.project_documents/PLAN-hash-skip-last-scanned-at.md).
  - [x] Test: scan stamps `last_scanned_at`, second scan updates it — see [PLAN-hash-skip-last-scanned-at.md](.project_documents/PLAN-hash-skip-last-scanned-at.md).
- [x] [sprint:hash-skip] Add `unchanged` key to bulk import status — see [PLAN-hash-skip-unchanged-counter.md](.project_documents/PLAN-hash-skip-unchanged-counter.md).
  - [x] Test: status returns `unchanged: 0` default for old stored rows — see [PLAN-hash-skip-unchanged-counter.md](.project_documents/PLAN-hash-skip-unchanged-counter.md).
- [x] [sprint:hash-skip] Add `ScanFingerprint` model — see [PLAN-hash-skip-scan-fingerprint-model.md](.project_documents/PLAN-hash-skip-scan-fingerprint-model.md).
  - [x] Test: fresh DB creates `scan_fingerprints` table — see [PLAN-hash-skip-scan-fingerprint-model.md](.project_documents/PLAN-hash-skip-scan-fingerprint-model.md).
- [x] [sprint:hash-skip] Add pure fingerprint helper module — see [PLAN-hash-skip-fingerprint-function.md](.project_documents/PLAN-hash-skip-fingerprint-function.md).
  - [x] Test: hash stable under ordering, changes on size/mtime/name change — see [PLAN-hash-skip-fingerprint-function.md](.project_documents/PLAN-hash-skip-fingerprint-function.md).
  - [x] Test: vanished entry returns `None`, never raises — see [PLAN-hash-skip-fingerprint-function.md](.project_documents/PLAN-hash-skip-fingerprint-function.md).
- [x] [sprint:hash-skip] Add fingerprint store + intact-guard helpers — see [PLAN-hash-skip-store-and-intact-guard.md](.project_documents/PLAN-hash-skip-store-and-intact-guard.md).
  - [x] Test: upsert same key keeps one row with updated values — see [PLAN-hash-skip-store-and-intact-guard.md](.project_documents/PLAN-hash-skip-store-and-intact-guard.md).
  - [x] Test: intact guard fails after match insert/delete — see [PLAN-hash-skip-store-and-intact-guard.md](.project_documents/PLAN-hash-skip-store-and-intact-guard.md).
- [x] [sprint:hash-skip] Store root fingerprint at end of successful scan — see [PLAN-hash-skip-store-and-intact-guard.md](.project_documents/PLAN-hash-skip-store-and-intact-guard.md).
  - [x] Test: successful scan stores root row; missing base path stores nothing — see [PLAN-hash-skip-store-and-intact-guard.md](.project_documents/PLAN-hash-skip-store-and-intact-guard.md).
- [x] [sprint:hash-skip] Add root `dir_mtime` fast path to items scan — see [PLAN-hash-skip-dir-mtime-fast-path.md](.project_documents/PLAN-hash-skip-dir-mtime-fast-path.md).
  - [x] Test: untouched dir second scan skips listdir — see [PLAN-hash-skip-dir-mtime-fast-path.md](.project_documents/PLAN-hash-skip-dir-mtime-fast-path.md).
  - [x] Test: new folder appears despite stored row; deleted match reflected — see [PLAN-hash-skip-dir-mtime-fast-path.md](.project_documents/PLAN-hash-skip-dir-mtime-fast-path.md).
- [x] [sprint:hash-skip] Pair bulk-import items with `source_id` — see [PLAN-hash-skip-failed-search-cooldown.md](.project_documents/PLAN-hash-skip-failed-search-cooldown.md).
  - [x] Thread `source_id` through `process` into `_import_one` — see [PLAN-hash-skip-failed-search-cooldown.md](.project_documents/PLAN-hash-skip-failed-search-cooldown.md).
- [x] [sprint:hash-skip] Add 24h failed-search cooldown — see [PLAN-hash-skip-failed-search-cooldown.md](.project_documents/PLAN-hash-skip-failed-search-cooldown.md).
  - [x] Test: fresh failed stamp skips search; aged stamp retries search — see [PLAN-hash-skip-failed-search-cooldown.md](.project_documents/PLAN-hash-skip-failed-search-cooldown.md).
  - [x] Test: matched items never consult cooldown — see [PLAN-hash-skip-failed-search-cooldown.md](.project_documents/PLAN-hash-skip-failed-search-cooldown.md).
- [x] [sprint:hash-skip] Add `full=true` to scan + import — see [PLAN-hash-skip-full-override.md](.project_documents/PLAN-hash-skip-full-override.md).
  - [x] Test: `full=true` bypasses fast path and refreshes root row — see [PLAN-hash-skip-full-override.md](.project_documents/PLAN-hash-skip-full-override.md).
  - [x] Test: `full=true` import bypasses cooldown — see [PLAN-hash-skip-full-override.md](.project_documents/PLAN-hash-skip-full-override.md).
- [x] [sprint:hash-skip] Wire per-item fingerprint skip into bulk import — see [PLAN-hash-skip-import-integration.md](.project_documents/PLAN-hash-skip-import-integration.md).
  - [x] Test: second import all `unchanged`, zero provider calls — see [PLAN-hash-skip-import-integration.md](.project_documents/PLAN-hash-skip-import-integration.md).
  - [x] Test: one changed file reprocesses only that item — see [PLAN-hash-skip-import-integration.md](.project_documents/PLAN-hash-skip-import-integration.md).
  - [x] Test: failed item stores no fingerprint; others store — see [PLAN-hash-skip-import-integration.md](.project_documents/PLAN-hash-skip-import-integration.md).
- [x] [sprint:hash-skip] Fill remaining hash-skip test gaps — see [PLAN-hash-skip-tests.md](.project_documents/PLAN-hash-skip-tests.md).
  - [x] Test: rename, empty folder, and `last_scanned_at` 404 cases — see [PLAN-hash-skip-tests.md](.project_documents/PLAN-hash-skip-tests.md).
- [x] [sprint:hash-skip] (validation: Backend) Run full backend + plan-link tests — see [PLAN-hash-skip-validation.md](.project_documents/PLAN-hash-skip-validation.md).
- [x] [sprint:hash-skip] Live smoke: import twice, then `full=true` import — see [PLAN-hash-skip-validation.md](.project_documents/PLAN-hash-skip-validation.md).
- [x] [sprint:hash-skip] Record evidence in PROGRESS and tick boxes — see [PLAN-hash-skip-validation.md](.project_documents/PLAN-hash-skip-validation.md).

## Sprint: MetaDatarr as provider for Splitarr + Curatarr

Server-side contract work only. Consumer-side provider tasks live in the Splitarr and Curatarr repos. Run after the hash-skip sprint. Contract: [PLAN-metadatarr-integration-overview.md](.project_documents/PLAN-metadatarr-integration-overview.md).

- [x] [sprint:metadatarr-integration] Require API key on `GET /v1/metadata/search` — see [PLAN-metadatarr-integration-search-auth.md](.project_documents/PLAN-metadatarr-integration-search-auth.md).
  - [x] Test: search without key/session returns 401, with key returns 200 — see [PLAN-metadatarr-integration-search-auth.md](.project_documents/PLAN-metadatarr-integration-search-auth.md).
- [x] [sprint:metadatarr-integration] Add `get_season` to TMDB provider — see [PLAN-metadatarr-integration-season-episodes.md](.project_documents/PLAN-metadatarr-integration-season-episodes.md).
- [x] [sprint:metadatarr-integration] Add `seasons=` episode lists to TV details with cache refill — see [PLAN-metadatarr-integration-season-episodes.md](.project_documents/PLAN-metadatarr-integration-season-episodes.md).
  - [x] Test: stale cache without season data refills once, repeat call hits cache — see [PLAN-metadatarr-integration-season-episodes.md](.project_documents/PLAN-metadatarr-integration-season-episodes.md).
- [x] [sprint:metadatarr-integration] Derive absolute `poster_url`/`backdrop_url` in details responses — see [PLAN-metadatarr-integration-poster-url.md](.project_documents/PLAN-metadatarr-integration-poster-url.md).
  - [x] Test: URLs derived on cache hit, `raw_json` unchanged — see [PLAN-metadatarr-integration-poster-url.md](.project_documents/PLAN-metadatarr-integration-poster-url.md).
- [x] [sprint:metadatarr-integration] (validation: Backend) Contract tests + sandbox smoke — see [PLAN-metadatarr-integration-tests.md](.project_documents/PLAN-metadatarr-integration-tests.md).

## Release backlog — steps 9-12 (after all sprints)

Alpha gate: do not start this section before sprints above are complete and production verified. All items below completed in archived plan: [PLAN-archive-completed-plan-pre-hash-skip.md](.project_documents/PLAN-archive-completed-plan-pre-hash-skip.md).

- [x] [sprint:release] Stage outstanding working-tree changes (9a) — see [PLAN-archive-completed-plan-pre-hash-skip.md](.project_documents/PLAN-archive-completed-plan-pre-hash-skip.md).
- [x] [sprint:release] Create public GitHub repo `michaelpeele/metadatarr` and push `main` and `v1.0` (9) — see [PLAN-github-remote.md](.project_documents/PLAN-github-remote.md).
- [x] [sprint:release] Publish multiarch Docker image — see [PLAN-multiarch-docker.md](.project_documents/PLAN-multiarch-docker.md).
- [x] [sprint:release] Link GitHub repo and Docker package in Looparr — see [PLAN-looparr-links.md](.project_documents/PLAN-looparr-links.md).
- [x] [sprint:release] Verify Looparr card icon and both buttons — see [PLAN-looparr-card-icon.md](.project_documents/PLAN-looparr-card-icon.md).
