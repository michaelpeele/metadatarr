# Environment Variable / Secrets Handling Audit

Date: 2026-11-30  
Scope: MetaDatarr repository at `/home/michaelpeele/ai-projects/MetaDatarr`, branch `sprint/roadmap-reconciliation-https-support`.  
Mode: analysis only. No application behavior changed by this audit.

## Scope and method

Audited configuration, deployment, runtime injection, CI, backend secret flows, client storage, documentation, and tests. Inventory covered every environment name in `code/backend/app/core/config.py`, `code/docker-compose.yml`, `code/Dockerfile`, `code/start-stack.js`, `code/compose-up.js`, `.github/workflows/docker-publish.yml`, `scripts/test-docker-hardening.js`, `scripts/test-https-config.js`, `code/README.md`, `code/DOCKER.md`, `.project_documents/TECHNICAL.md`, `.project_documents/DESIGN.md`, `.project_documents/PROGRESS.md`, and backend/frontend tests. Static evidence was cross-checked against runtime assertions; no live secret value was printed or copied into this report.

## Current behavior

### Configuration model

`code/backend/app/core/config.py:2,72-79` defines `Settings` as a pydantic-settings `BaseSettings` with `env_file=".env"`, `case_sensitive=True`, `extra="ignore"`. Module-level `settings = Settings()` is instantiated at import (`:79`). Twenty-five names are defined:

| Category | Names | Default / behavior |
| --- | --- | --- |
| Identity | `PROJECT_NAME`, `API_V1_STR` | `MetaDatarr`, `/v1` (`:6-7`) |
| Storage | `DATABASE_URL`, `IMAGE_CACHE_DIR` | `sqlite+aiosqlite:////data/metadatarr.db`, `/data/image_cache` (`:12-13`) |
| Auth | `INITIAL_API_KEY` | `None`; seeds one key when set (`:16`) |
| CORS | `CORS_ALLOWED_ORIGINS` | configurable (`:19`) |
| Encryption keys | `PLEX_TOKEN_ENCRYPTION_KEY`, `PROVIDER_KEY_ENCRYPTION_KEY` | `None`; Fernet key source (`:22,25`) |
| Provider env keys | `TVDB_API_KEY`, `TVDB_PIN`, `OMDB_API_KEY`, `ANILIST_API_KEY` | `None`; env fallback for provider credentials (`:28-35`) |
| Providers | `DEFAULT_ENABLED_PROVIDERS` | `tmdb,tvdb,omdb,anilist` (`:36`) |
| Cache refresh | `CACHE_REFRESH_ENABLED`, `CACHE_REFRESH_THRESHOLD_MINUTES`, `CACHE_REFRESH_WINDOW_MINUTES`, `CACHE_REFRESH_LEAD_MINUTES`, `CACHE_REFRESH_INTERVAL_MINUTES`, `CACHE_REFRESH_MAX_ENTRIES`, `CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES` | bounded `Field` values (`:39-45`) |
| Request log | `REQUEST_LOG_ENABLED`, `REQUEST_LOG_RETENTION_DAYS`, `REQUEST_LOG_MAX_ROWS`, `REQUEST_LOG_SWEEP_INTERVAL_MINUTES`, `REQUEST_LOG_BATCH_SIZE` (`:48-52`) | enabled by default |
| Rate limit | `RATE_LIMIT_ENABLED`, `RATE_LIMIT_MAX_REQUESTS`, `RATE_LIMIT_WINDOW_SECONDS`, `RATE_LIMIT_EXEMPT_PATHS`, `RATE_LIMIT_TRUST_PROXY` (`:55-59`) | enabled by default |
| Per-key rate limit | `RATE_LIMIT_PER_KEY_ENABLED`, `RATE_LIMIT_PER_KEY_MAX_REQUESTS`, `RATE_LIMIT_PER_KEY_WINDOW_SECONDS` (`:62-64`) | defaults injected by compose/scripts |
| Validation | `CACHE_REFRESH_LEAD_MINUTES > CACHE_REFRESH_WINDOW_MINUTES` raises `ValueError` (`:66-70`) | startup fails fast |

### Secret inventory and storage

- API keys: generated plaintext on create, bcrypt hash plus 16-character prefix stored in DB (`code/backend/app/services/auth.py:24-28,45-59,72-78`). No decryption path exists; verification is bcrypt compare (`:11,31-33`).
- Plex token: Fernet ciphertext in `Setting.value` (`code/backend/app/services/plex.py:24,105-118`), decrypted on read (`:120-130`), saved from Plex payload (`:246,251`).
- Provider keys: Fernet ciphertext in `Setting.value` (`code/backend/app/api/v1/settings.py:27-32,187-241`), decrypted for use (`:145-165`); legacy plaintext values are returned unchanged by `code/backend/app/core/crypto.py:46-62`.
- Cipher keys come from env UTF-8 bytes (`code/backend/app/core/crypto.py:7,16,21-35`). Unset key raises `RuntimeError("<ENV> is not configured")`; invalid key raises `RuntimeError("<ENV> is invalid")` (`:12-18`). Those messages name the variable, never the value (`:14,18,61`).
- Environment-only provider credentials are read directly by `code/backend/app/api/v1/settings.py:152,158,164`, `api/v1/metadata.py:87,94,104,108,122`, `api/v1/matches.py:104,111,121,125,139`. `INITIAL_API_KEY` is reused as the TMDB key (`api/v1/metadata.py:87`, `api/v1/matches.py:104`).
- Missing encryption keys fail closed: Plex storage returns HTTP 500 `"Plex token storage is not configured"` (`services/plex.py:250-256,261-267,396-402`); rescan is skipped (`services/plex.py:436-443`). Provider fallback decrypt paths are unhandled and surface as 500 (`api/v1/settings.py:193`, `api/v1/metadata.py:101,115,129`, `api/v1/matches.py:118,132,146`).
- Unset `INITIAL_API_KEY` seeds no key and emits no banner (`main.py:17-18`); TMDB then returns 503 in optional wrappers (`api/v1/metadata.py:87-90,135-145`, `api/v1/matches.py:104-107,149-159`).

### Deployment and injection

- `code/docker-compose.yml:11` passes `TS_AUTHKEY=${TS_AUTHKEY:-}`; `:42` maps `INITIAL_API_KEY=${METADATARR_INITIAL_API_KEY:-}`; `:18,24-25,74,77` interpolate `TS_DATA_DIR`, `WEB_PORT`, `DOCKER_GID`, `CODEBASE_ROOT`. `:40-46` set DB/cache/rate-limit values; `:43` `LOG_LEVEL=info` is literal though no `LOG_LEVEL` exists in `Settings`.
- `code/start-stack.js:11,14-28` parses arbitrary `KEY=VALUE` from `.env`; `:55,95-98,118` sends raw values in the Docker API `Env` array; `:177` injects `TS_AUTHKEY`; `:212` maps `METADATARR_INITIAL_API_KEY` to `INITIAL_API_KEY`; `:178-180,210-216` set literal TS/DB/cache/rate-limit values.
- `code/compose-up.js:17-23` spawns compose with the entire host `process.env` plus a `DOCKER_HOST` override; child stdout/stderr inherit to the agent log (`:18,31,37`).
- `code/Dockerfile:17-21,38,44,53,63,66` uses only `METADATARR_UID`/`METADATARR_GID` build args (default `10001`) and Python runtime flags. No secret value is baked into an image layer. `code/docker-entrypoint.sh:1-19` emits a generic banner only and writes no secret.
- `code/nginx.conf:13-15` defines `log_format main` including `$request`, with `access_log` to stdout (`:17`) and `error_log` to stderr (`:2`). Proxy blocks (`:38-47,63-72`) neither set nor strip `Authorization`.
- CI `.github/workflows/docker-publish.yml:37,95,153` uses `secrets.GITHUB_TOKEN` solely for `docker/login-action`; `packages:write` is scoped at `:16`. No token is passed as build arg or echoed in `run` blocks (`:53-65,70-71,111-123,128-129,174-190`). Tag gating uses `github.ref`/`inputs.tag` (`:19,46-47,104-105,162-163`).

### Client handling

`code/frontend/src/api.js:11,16,21` stores `metadatarr_api_key` in `localStorage`; `:26-28,36,43-44` sends it as `Authorization`; `:78-85,129-132` serializes source and settings keys into request bodies. `ApiKeySetup.jsx:22,34`, `App.jsx:23-24`, `SettingsPage.jsx:137-139,157-159,173` store/clear the key; `SettingsPage.jsx:291-296` renders a newly generated or rotated key and copies it to clipboard; `:96-101,329-330` handle `tmdb_api_key`; `SourcesPage.jsx:179,194-196,287-289` handle source `api_key`. `PlexSettings.jsx:294-295` deliberately does not return the Plex token to the browser. No `sessionStorage`, `import.meta.env`, or `process.env` appears in scoped frontend code. Frontend tests use fixtures only.

### Secret-bearing responses

- `POST /v1/auth/keys` and `POST /v1/auth/keys/rotate` return the full key by design (`code/backend/app/api/v1/auth.py:23-35,64-76`). `GET /v1/auth/keys/status` returns a 16-character prefix (`:37-52`).
- `GET /v1/settings` masks provider keys to first4/last4 (`api/v1/settings.py:94-98,167-171`); `PATCH` returns the same masked view (`:178-193,282`). Keys shorter than eight characters are returned unchanged (`:96-97`).
- `POST /v1/plex/oauth/start` returns the PIN `auth_url`/`pin_id` (`api/v1/plex.py:81-89`) by design. `GET /v1/plex/servers` returns server URIs unmasked (`:104-128`); tests assert the token field itself is absent, but URI contents are not sanitized.
- Outbound headers carry secrets: TMDB `Authorization: Bearer` (`services/providers/tmdb.py:19-23,35-69`), TVDB `apikey`/`pin` login body and bearer token (`services/providers/tvdb.py:170-205`), OMDb `apikey` query parameter (`services/providers/omdb.py:256-261,280-284,295-299`), AniList optional bearer (`services/providers/anilist.py:206-217`), Plex `X-Plex-Token` (`services/plex.py:275-281,495-500`). `omdb.py:160-179` strips `apikey` from its safe request but `exc.response.request` still holds the original URL.

### Ignore and template status

Root `.gitignore:7-8` ignores `.env` and `.env.*`; `code/.gitignore:34-35` ignores `.env` and `.env.local`. `git check-ignore -v` confirms `code/.env` → `code/.gitignore:34`, `code/.env.example` → `.gitignore:8`, `code/.env.local` → `code/.gitignore:35`. `git ls-files` contains no `.env` path, and `.env.example` has no git history. `code/.env.example` (1445 B) contains placeholders only, but only covers `TS_AUTHKEY`, `WEB_PORT`, `TS_CERT_DOMAIN`, `TS_DATA_DIR`, `METADATARR_INITIAL_API_KEY`, `CODEBASE_ROOT`, `DOCKER_GID`, `CORS_ALLOWED_ORIGINS`, `REQUEST_LOG_*`. `code/.dockerignore` excludes `.env`, `.env.example`, `.git`, `*.md`, and dev scripts. Local `code/.env` (394 B, untracked) holds `TS_AUTHKEY`, `WEB_PORT`, `METADATARR_INITIAL_API_KEY`, `TS_DATA_DIR`; its values were not read into this audit.

## Findings by severity

### HIGH — Initial API key printed and logged in plaintext

`code/backend/app/main.py:27` logs `f"Initial API key generated: {plaintext_key}"`; `:43-46` prints `f"MetaDatarr Initial API Key: {initial_key}"` to stdout. Any log shipper, terminal capture, CI job, or container log reader receives a working credential. Confirmed by direct read of `main.py:15-46`.

Remediation: log and print fixed messages only; keep `seed_initial_api_key()` return value for control flow. Add a static assertion that `INITIAL_API_KEY` never reaches `logger.info` or `print`, and a runtime test that captured stdout/stderr contains no seeded key.

### HIGH — `.env.example` untracked and incomplete

`.gitignore:8` ignores `.env.example`, so new clones receive no template. The existing template omits both encryption keys, all provider keys, `INITIAL_API_KEY`, `DATABASE_URL`, `IMAGE_CACHE_DIR`, `DEFAULT_ENABLED_PROVIDERS`, all `CACHE_REFRESH_*`, all `RATE_LIMIT_*`, `PROJECT_NAME`, and `API_V1_STR`. Operators must discover names from source.

Remediation: add `!.env.example` after `.env.*`; commit a placeholder-only template covering all 25 `Settings` names plus deploy-only names; add a test asserting template completeness and placeholder values.

### MEDIUM — Docker create error body logged verbatim

`code/start-stack.js:144` calls `console.error(res.body)` when container creation fails. The request body includes the full `Env` array built at `:55,95-98,118`, so a Docker API error response can echo `TS_AUTHKEY` or the initial API key into agent logs.

Remediation: log status plus a fixed message; keep the raw body for control flow only. Add a static regression assertion.

### MEDIUM — Compose inherits the full host environment

`code/compose-up.js:17-23` spreads all of `process.env` into the compose child. Unrelated host secrets become visible to compose interpolation and can be passed into containers through `docker-compose.yml:11,42`.

Remediation: use an explicit allowlist of interpolation variables plus `PATH`, `HOME`, `DOCKER_HOST`. Add a static assertion that `process.env` is not spread.

### MEDIUM — Nginx access logs include query strings

`code/nginx.conf:13-15` logs `$request`, which includes the URI and query string. OMDb uses `apikey` as a query parameter (`services/providers/omdb.py:256-261,280-284,295-299`); any server-side URL that carries a token in its query would be written to stdout logs (`:17`).

Remediation: use `$uri` in `log_format main`, or add a dedicated redacted format. Keep HTTPS directives from the dirty worktree intact. Add a static assertion that `$request` is absent from the log format.

### MEDIUM — Environment name drift across source, deploy, and docs

Canonical `INITIAL_API_KEY` (`config.py:16`) is exposed to operators as `METADATARR_INITIAL_API_KEY` in `docker-compose.yml:42`, `start-stack.js:212`, `README.md:213`, `DOCKER.md:141`. `LOG_LEVEL` is set in `docker-compose.yml:43` and `start-stack.js:213` but absent from `Settings`; pydantic `extra="ignore"` silently drops it. Design/technical docs use names with no implementation: `METADATARR_KEY` (`TECHNICAL.md:32,66`, `DESIGN.md:643,733`), `TMDB_API_KEY` (`:33,67`, `:644,734`), `PORT`/`UI_PORT` (`:34-35`, `:645-646`), `IMAGE_CACHE_ENABLED` (`:44`, `:656`), `LOG_LEVEL` (`:45`, `:648`), `CACHE_TTL_*` (`:37-43`, `:649-655`). `DATABASE_URL` default drifts from `sqlite+aiosqlite:////data/metadatarr.db`. Eight real config names are undocumented: `PROJECT_NAME`, `DEFAULT_ENABLED_PROVIDERS`, `CACHE_REFRESH_THRESHOLD_MINUTES`, `CACHE_REFRESH_WINDOW_MINUTES`, `CACHE_REFRESH_LEAD_MINUTES`, `CACHE_REFRESH_INTERVAL_MINUTES`, `CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES`, `RATE_LIMIT_EXEMPT_PATHS`. Write-time variable `TS_STATE_DIR` and `TS_EXTRA_ARGS` also appear only in compose.

Remediation: mark `METADATARR_INITIAL_API_KEY` as a deprecated alias in docs and template; replace stale doc names; document the canonical default; add a static test that every `Settings` name appears in `.env.example` and that docs contain no retired names.

### LOW — Short provider keys bypass masking

`code/backend/app/api/v1/settings.py:96-97` returns keys shorter than eight characters unchanged; `test_runtime_settings.py` asserts this behavior. A short key set through `PATCH` is echoed verbatim.

Remediation: mask every non-empty value regardless of length, and update the masking test.

### LOW — Plex server URIs returned unmasked

`api/v1/plex.py:104-128` returns connection URIs as received from Plex. Tests (`test_runtime_plex.py` many cases) assert that the distinct token field is not returned, but do not prove that an upstream URI cannot embed a token.

Remediation: strip userinfo and token-like query parameters from returned URIs, or document the accepted risk with an explicit test.

### INFO — Accepted designs and non-leak findings

- Browser `localStorage` holds the API key (`frontend/src/api.js:11-21`). Cleared on revoke (`SettingsPage.jsx:173`); no embedded secrets in frontend assets. Risk is XSS-scoped and should be documented, not treated as a server leak.
- Generated/rotated keys are shown once and copied to clipboard (`SettingsPage.jsx:291-296`). Intentional operator workflow.
- Provider env keys remain plaintext in process memory (`services/providers/*.py`) and Plex PIN appears in an auth URL (`api/v1/plex.py:81-89`). Both are transient and intentional.
- No live secret is tracked. Fixtures use obvious fakes: `conftest.py:19,28`, `test_runtime_request_log.py:11`, `test_runtime_plex.py:159,169,183,197,205,221,229,244,286,433,462,481,524,1039`, `test_provider_key_encryption.py:48,84,248`, provider tests, and frontend fixtures.
- Masking and no-leak assertions exist: `test_provider_key_encryption.py:45-80`, `test_runtime_settings.py:28-48,299-303`, `test_tvdb_provider.py:391-412`, `test_omdb_provider.py:446-467`, `test_anilist_provider.py:517-538`, `test_runtime_auth.py:230-235`, `test_backend_contract.py:30`, `test_runtime_plex.py` token-response cases, `test_runtime_request_log.py:123-161`, `test_runtime_cache_refresh.py:263-273`, `frontend/tests/settings.test.jsx:72-86`.
- CI, Dockerfile, entrypoint, and static test scripts contain no literal secret values. `nginx.conf` does not log `Authorization`; error logs do not include headers or bodies.

## Remediation sequence

1. Remove plaintext startup key logging/printing (HIGH).
2. Track a complete placeholder-only `.env.example` (HIGH).
3. Sanitize create-error logging and scope compose environment (MEDIUM).
4. Redact nginx query strings from access logs (MEDIUM).
5. Reconcile names and defaults in template, scripts, and docs; add a static drift test (MEDIUM).
6. Tighten short-key masking and Plex URI output (LOW), document accepted client-side risks (INFO).
7. Add regression tests, run the full suite, then queue the image build through the build API and complete the production asset gate.

## Verification performed

- Ignore rules re-checked after remediation: `!.env.example` follows `.env.*`; plain `git check-ignore code/.env.example` reports no ignore match (the verbose negation rule is expected), and the template is stageable and placeholder-only.
- `.dockerignore` exclusion, Dockerfile/entrypoint/CI evidence, and static test scripts reviewed without finding a literal secret value.
- Backend, client, docs, and tests inventoried: 33 actual config fields (the earlier count of 25 understated them), 21 drifted/deploy-only names, 13 env-reading attributes, 7 secret-bearing responses, 3 leak sinks, and zero live secrets. The template and regression tests now enumerate every field directly from `config.py`.
- Full `npm test` was run after remediation; it includes backend pytest, frontend Vitest, docker-hardening, HTTPS, and the new env-secrets contract. Result: passed (exit code 0): 242 backend tests and 27 frontend tests passed; all static contracts passed.
- No live secret was printed by the audit, and no Docker command was run locally. The image build queue at the documented build API address was attempted but unavailable (`curl` connection refused on port 3000), so no build id could be recorded; production asset gate checks in the root test chain still passed.
