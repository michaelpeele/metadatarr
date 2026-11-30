# MetaDatarr

Centralized metadata cache service for the *arr ecosystem. It provides poster
images, title/year data, and manual match management through a web UI and a
versioned JSON API.

## Quick start

Run these commands from the repository root unless noted.

1. **Create the local environment file:**

   ```bash
   cp code/.env.example code/.env
   ```

2. **Generate the initial API key:**

   ```bash
   openssl rand -hex 32
   ```

   Put the generated value in `code/.env` as `INITIAL_API_KEY`. The backend
   seeds that value as the active bearer key on first boot, and the UI asks for
   it at login. The key is **not** generated for you and is **not** printed to
   logs or stdout; save it yourself. If no key is configured, no key is seeded
   and the API is unusable until one is created from an already-authenticated
   session.

   The tracked compose file and start scripts still read the deprecated alias
   `METADATARR_INITIAL_API_KEY` and inject it into the container as
   `INITIAL_API_KEY`. Set the alias to the same generated value until those
   deploy files are updated.

3. **Configure access:**

   In `code/.env`, set:

   - `TS_AUTHKEY` — a Tailscale auth key from
     [Tailscale Admin Console > Settings > Keys](https://login.tailscale.com/admin/settings/keys).
   - `TS_DATA_DIR` — an absolute host path for Tailscale state. The Docker
     daemon must be able to resolve this path.
   - `WEB_PORT` — host port for the sidecar's HTTP listener (default `5253`).
   - `CORS_ALLOWED_ORIGINS` — an explicit comma-separated allow-list, for
     example `https://metadatarr.tail0307d.ts.net,http://localhost:5253,http://127.0.0.1:5253`.
     Wildcards are rejected and an empty value fails closed.

4. **Start the stack:**

   The compose service names the application image `metadatarr:latest`. Pull
   and tag the published multiarch image first:

   ```bash
   docker pull ghcr.io/michaelpeele/metadatarr:v1.0
   docker tag ghcr.io/michaelpeele/metadatarr:v1.0 metadatarr:latest
   cd code
   docker compose up -d
   ```

   Building locally from `code/` is the alternative to pulling the published
   image; do not build on a machine that cannot spare the worker slot.

5. **Open the UI:**

   - Tailscale HTTPS: `https://metadatarr.tail0307d.ts.net`
   - Local HTTP on the Docker host: `http://localhost:${WEB_PORT}`

   Enter the saved key at the setup screen. The backend listens on `5252` and
   nginx serves the UI on `5253`; both are internal. Only the Tailscale sidecar
   publishes host ports (`${WEB_PORT:-5253}:80` and `5443:443`).

6. **Configure providers (optional):**

   TVDB, OMDb, and AniList credentials can be stored from the Settings page.
   TMDB currently uses `INITIAL_API_KEY` as its backend environment fallback.

See [Screenshots](../README.md#screenshots) for the setup and main UI pages.

## Architecture and request path

- Browser edge: `/api/v1` (the frontend uses this prefix).
- Backend: FastAPI with `API_V1_STR = "/v1"`, SQLite, and provider adapters.
- nginx: listens on `5252` for API traffic and `5253` for the UI. Its
  `location /api/` block proxies to `http://127.0.0.1:5252/` with the `/api/`
  prefix stripped, so `/api/v1/sources` becomes `/v1/sources` in FastAPI.
- Tailscale sidecar: HTTPS termination and reverse proxy to `127.0.0.1:5253`.
  The application container shares the sidecar's network namespace and has
  no published ports of its own.

`GET /health` is public and lives outside `/api/v1`; through nginx it is also
reachable as `GET /api/health`.

## HTTPS setup

Tailscale is the supported HTTPS terminator and reverse proxy. It terminates
TLS on `443` and proxies to nginx on `127.0.0.1:5253`. nginx stays HTTP-only on
`5252` and `5253`; no new host ports are published for the application.

1. Set `TS_DATA_DIR` in `code/.env` to an absolute host path.
2. Copy the tracked template to the runtime config after setting `TS_DATA_DIR`:

   ```bash
   cp code/tailscale-serve.example.json "${TS_DATA_DIR}/serve.json"
   ```

3. Start the stack and access `https://metadatarr.tail0307d.ts.net`.
4. Keep `CORS_ALLOWED_ORIGINS=https://metadatarr.tail0307d.ts.net,http://localhost:5253,http://127.0.0.1:5253` so the HTTPS origin is allowed. Local `http://localhost:5253` still works when published.

Tailscale manages certificates under `${TS_DATA_DIR}/certs`. Never commit those
certs or `code/tailscale-data/`; both are runtime-only state.

Verify HTTPS and the active serve config:

```bash
curl -k -i https://metadatarr.tail0307d.ts.net/api/v1/auth/keys/status
docker exec ts-metadatarr tailscale serve status
```

## API reference

Send `Authorization: Bearer <key>` on every `/api/v1/*` request. `GET /health`
is the only public route and is not under `/api/v1`.

The examples below use these shell variables. Replace the placeholder key;
never paste a real key into documentation or shell history.

```bash
API_BASE="https://metadatarr.tail0307d.ts.net/api/v1"
API_KEY="your-api-key"
AUTH=(-H "Authorization: Bearer $API_KEY")
```

### Endpoint summary

| Method | Path | Notes |
| --- | --- | --- |
| `GET` | `/health` | Public; outside `/api/v1` (also `/api/health` at the edge) |
| `POST` | `/auth/keys` | 201; creates a key, returns the full `key` once |
| `GET` | `/auth/keys/status` | Returns `active`, `prefix`, timestamps |
| `POST` | `/auth/keys/rotate` | Returns the full replacement `key` once |
| `DELETE` | `/auth/keys` | 204; revokes the active key |
| `POST` | `/sources` | 201; body: `name`, `source_type`, `base_path`, optional `host_path` |
| `GET` | `/sources` | Lists registered sources |
| `GET` | `/sources/{id}` | Source detail with `match_count` |
| `PATCH` | `/sources/{id}` | Body: any of `name`, `base_path`, `host_path`, `is_active` |
| `DELETE` | `/sources/{id}` | 204; also removes its matches |
| `GET` | `/sources/{id}/items` | `media_type=movie\|tv\|all`, `filter=all\|matched\|unmatched` |
| `GET` | `/metadata/search` | `q`, `media_type=movie\|tv`, optional `year`, `page`, `provider=tmdb\|tvdb\|omdb\|anilist\|all` |
| `GET` | `/metadata/{tmdb_id}` | `media_type=movie\|tv`, optional `source_id`, `provider=tmdb\|tvdb\|omdb\|anilist` |
| `GET` | `/metadata/{tmdb_id}/images` | `media_type=movie\|tv`, optional `provider` |
| `GET` | `/matches/search` | Same query shape as metadata search; `media_type` required |
| `GET` | `/matches` | Optional `source_id`, `media_type=movie\|tv` |
| `POST` | `/matches` | 201; `MatchCreate` body |
| `DELETE` | `/matches/{id}` | 204 |
| `POST` | `/matches/unmatch` | 204; query params only, no JSON body |
| `GET` | `/settings` | Provider keys are masked in the response |
| `PATCH` | `/settings` | Provider keys plus cache/refresh fields |
| `POST` | `/settings/cache/cleanup` | Returns `deleted_count` |
| `GET` | `/images/{size}/{image_path:path}` | `size` values below |
| `GET` | `/plex/status` | Returns `linked`, `selected_server` |
| `POST` | `/plex/oauth/start` | Returns `auth_url`, `pin_id` |
| `GET` | `/plex/oauth/poll/{pin_id}` | Returns `linked` |
| `GET` | `/plex/servers` | Returns discovered servers and connections |
| `POST` | `/plex/servers/select` | Body: `{"server_id": "..."}` |
| `POST` | `/plex/rescan` | Best-effort Plex library rescan |
| `POST` | `/import/start` | 202; starts bulk metadata import |
| `GET` | `/import/status` | Bulk import job state and counters |
| `POST` | `/cache-refresh/start` | 202; starts bounded cache refresh |
| `GET` | `/cache-refresh/status` | Cache refresh job state and counters |
| `GET` | `/request-log/stats` | Request-log volume and retention config |
| `POST` | `/request-log/purge` | Runs retention now; returns `deleted` |

### Authentication

```bash
curl -sS "${API_BASE}/auth/keys/status" "${AUTH[@]}"
curl -sS -X POST "${API_BASE}/auth/keys" "${AUTH[@]}"
curl -sS -X POST "${API_BASE}/auth/keys/rotate" "${AUTH[@]}"
curl -sS -X DELETE "${API_BASE}/auth/keys" "${AUTH[@]}"
```

`POST /auth/keys` and `POST /auth/keys/rotate` return the full key in the
`key` field once. `/auth/keys/status` returns only a prefix and timestamps.
`DELETE /auth/keys` returns 204 and revokes the active key.

### Sources

`source_type` must be one of `curatarr`, `splitarr`, `manual`, or `plex`.
`base_path` is the path the backend scans; `host_path` is optional metadata
for the operator. `local_folder_path` values used by matches must be relative
to `base_path`.

```bash
curl -sS -X POST "${API_BASE}/sources" "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d '{"name":"movies","source_type":"plex","base_path":"/media/movies"}'

curl -sS "${API_BASE}/sources" "${AUTH[@]}"
curl -sS "${API_BASE}/sources/1" "${AUTH[@]}"
curl -sS -X PATCH "${API_BASE}/sources/1" "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d '{"name":"movies-4k","is_active":true}'
curl -sS "${API_BASE}/sources/1/items?media_type=all&filter=unmatched" "${AUTH[@]}"
curl -sS -X DELETE "${API_BASE}/sources/1" "${AUTH[@]}"
```

### Search and metadata

```bash
curl -sS "${API_BASE}/metadata/search?q=The%20Matrix&media_type=movie&year=1999&page=1&provider=all" "${AUTH[@]}"
curl -sS "${API_BASE}/metadata/603?media_type=movie&provider=tmdb" "${AUTH[@]}"
curl -sS "${API_BASE}/metadata/603/images?media_type=movie&provider=tmdb" "${AUTH[@]}"
curl -sS "${API_BASE}/matches/search?q=The%20Matrix&media_type=movie&provider=all" "${AUTH[@]}"
```

`provider` accepts `tmdb`, `tvdb`, `omdb`, `anilist`, or `all` on search
routes. The detail and images routes accept a single provider (not `all`).
`source_id` on the detail route is optional and only adds manual-match
override metadata.

### Matches

`MatchCreate` requires `source_id`, `media_type` (`movie` or `tv`),
`local_title`, `local_folder_path`, and `tmdb_id`; `local_year` is optional.

```bash
curl -sS "${API_BASE}/matches?source_id=1&media_type=movie" "${AUTH[@]}"

curl -sS -X POST "${API_BASE}/matches" "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d '{
    "source_id": 1,
    "media_type": "movie",
    "local_title": "The Matrix",
    "local_year": 1999,
    "local_folder_path": "The Matrix (1999)",
    "tmdb_id": 603
  }'

curl -sS -X DELETE "${API_BASE}/matches/12" "${AUTH[@]}"

# Unmatch is a query-parameter endpoint; it does not take a JSON body.
curl -sS -X POST \
  "${API_BASE}/matches/unmatch?source_id=1&media_type=movie&local_folder_path=The%20Matrix%20%281999%29" \
  "${AUTH[@]}"
```

### Settings and cache cleanup

`PATCH /settings` accepts provider keys (`tmdb_api_key`, `tvdb_api_key`,
`omdb_api_key`, `anilist_api_key`), `enabled_providers`, `cache_ttl_days`,
`image_cache_enabled`, and the `cache_refresh_*` fields. Responses mask stored
provider keys.

```bash
curl -sS "${API_BASE}/settings" "${AUTH[@]}"
curl -sS -X PATCH "${API_BASE}/settings" "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d '{"cache_ttl_days":30,"image_cache_enabled":true,"cache_refresh_enabled":true}'
curl -sS -X POST "${API_BASE}/settings/cache/cleanup" "${AUTH[@]}"
```

The cleanup response is `{"deleted_count": <number>}`.

### Image proxy

Sizes are `w92`, `w154`, `w185`, `w342`, `w500`, `w780`, and `original`; the
current validator also accepts `w300`, `w1280`, and `h632`. The image path must
be a relative TMDB image filename.

```bash
curl -sS -o poster.jpg "${API_BASE}/images/w500/example-poster.jpg" "${AUTH[@]}"
```

### Plex

```bash
curl -sS "${API_BASE}/plex/status" "${AUTH[@]}"
curl -sS -X POST "${API_BASE}/plex/oauth/start" "${AUTH[@]}"
curl -sS "${API_BASE}/plex/oauth/poll/{pin_id}" "${AUTH[@]}"
curl -sS "${API_BASE}/plex/servers" "${AUTH[@]}"
curl -sS -X POST "${API_BASE}/plex/servers/select" "${AUTH[@]}" \
  -H 'Content-Type: application/json' \
  -d '{"server_id":"example-server-id"}'
curl -sS -X POST "${API_BASE}/plex/rescan" "${AUTH[@]}"
```

`POST /plex/oauth/start` returns `auth_url` and `pin_id`. The poll route takes
the real `pin_id` in the URL and returns only `linked`; Plex tokens are never
returned to the browser.

### Background jobs and request log

```bash
curl -sS -X POST "${API_BASE}/import/start" "${AUTH[@]}"
curl -sS "${API_BASE}/import/status" "${AUTH[@]}"

curl -sS -X POST "${API_BASE}/cache-refresh/start" "${AUTH[@]}"
curl -sS "${API_BASE}/cache-refresh/status" "${AUTH[@]}"

curl -sS "${API_BASE}/request-log/stats" "${AUTH[@]}"
curl -sS -X POST "${API_BASE}/request-log/purge" "${AUTH[@]}"
```

Both `start` routes return 202 when the job is accepted and 409 if one is
already running. The purge response is `{"deleted": <number>}`.

## Volumes

- **metadatarr_data** — named Docker volume mounted at `/data`; holds the
  SQLite database and image cache.
- **TS_DATA_DIR** — host directory bind-mounted into the Tailscale sidecar at
  `/var/lib/tailscale`; holds state, `serve.json`, and certificates.

## Ports

- `${WEB_PORT:-5253}:80` — sidecar HTTP, published on the Docker host.
- `5443:443` — sidecar HTTPS/Tailscale serve, published on the Docker host.
- `5252` — backend API behind nginx; internal only.
- `5253` — frontend nginx and Tailscale proxy target; internal only.

## Docker runtime hardening

The `metadatarr` container runs nginx and uvicorn as uid/gid `10001:10001`.
The image uses a read-only rootfs, so Python writes nothing to the image layer.
Only these paths are writable:

- `/data` — named `metadatarr_data` volume for the SQLite database and image cache.
- `/tmp` — `size=64m,mode=1777,uid=10001,gid=10001` tmpfs.
- `/var/cache/nginx` — `size=64m,mode=700,uid=10001,gid=10001` tmpfs for nginx temp files.

nginx writes access and error logs to stdout/stderr. Its pid and temp files stay in tmpfs.
The Tailscale sidecar and optional `doctor` profile keep their existing privileges.
In short: no app ports published; `5252` and `5253` stay inside the Tailscale network and only the sidecar publishes host ports.

For existing installs, migrate volume ownership before starting the hardened image:

```bash
docker run --rm -v metadatarr_data:/data alpine:3.20 sh -c 'chown -R 10001:10001 /data && chmod -R u+rwX /data'
```

## Environment variables and secrets

`code/.env.example` is a tracked, placeholder-only template covering every
`Settings` name plus deploy-only variables. Copy it to the local, ignored
`code/.env` and fill in real values there; never commit a populated `.env`,
put keys in image layers, or paste them into logs.

- `INITIAL_API_KEY` — canonical backend name for the key seeded on first boot.
- `METADATARR_INITIAL_API_KEY` — **deprecated** deploy alias of
  `INITIAL_API_KEY`; this is what the current compose file and start scripts
  read from `.env`. Set both to the same value.
- `DATABASE_URL` — backend default is `sqlite+aiosqlite:////data/metadatarr.db`;
  compose overrides it to `sqlite+aiosqlite:////data/db/metadatarr.db`.
- `TS_AUTHKEY`, `TS_CERT_DOMAIN`, `TS_DATA_DIR`, `TS_STATE_DIR`,
  `TS_EXTRA_ARGS`, `TS_SERVE_CONFIG`, `WEB_PORT`, `DOCKER_GID`,
  `CODEBASE_ROOT` — deploy-only names; see the template for the full list.
- Provider credentials use `TVDB_API_KEY`, `TVDB_PIN`, `OMDB_API_KEY`, and
  `ANILIST_API_KEY`; TMDB uses `INITIAL_API_KEY` as its environment fallback.
- Encryption keys use `PLEX_TOKEN_ENCRYPTION_KEY` and
  `PROVIDER_KEY_ENCRYPTION_KEY`; TMDB has no separate environment variable.

## Access without Tailscale

Tailscale is the supported edge. Publishing application ports directly would
remove HTTPS termination and the shared-network model; if you need a different
reverse proxy, terminate HTTPS yourself and point it at the internal nginx
listener on `5253` instead of adding app ports to the compose service. Keep
`CORS_ALLOWED_ORIGINS` limited to the origins you actually serve.

## Testing

Tests are split into three layers:

- `scripts/test-<concern>.js` — static/offline root checks for source contracts, assets, and workflows.
- `code/backend/tests/test_<concern>.py` — pytest suites for backend contracts and runtime behavior. Runtime suites use a temp SQLite DB and stub the TMDB provider.
- `code/frontend/tests/<concern>.test.jsx` — Vitest + jsdom suites that render real components and stub `fetch`/`localStorage`.

To add a focused test:

1. Create the file with the matching naming convention:
   - Root concern: `scripts/test-<concern>.js`
   - Backend concern: `code/backend/tests/test_<concern>.py`
   - Frontend concern: `code/frontend/tests/<concern>.test.jsx`
2. Add a `test:<concern>` script to the root `package.json` that runs only that file or layer.
3. Append `&& npm run test:<concern>` to the root `test` script after the relevant layer. Keep static checks first, backend runtime next, frontend DOM last.
4. Keep tests offline and isolated. Use temp directories, temp SQLite databases, and stubbed provider/fetch boundaries. Never read `.env` secrets or write to production paths.
5. Run the focused script first, then the full chain:

```bash
npm run test:<concern>
npm test
```

Useful layer commands:

```bash
python3 -m pytest code/backend/tests -v
python3 -m pytest code/backend/tests/test_runtime_*.py -v
npm --prefix code/frontend test
```

## Development

Enable the `doctor` profile to run an AI agent with Docker access:

```bash
COMPOSE_PROFILES=doctor docker compose up -d
```

Set `CODEBASE_ROOT` in `.env` to mount your local codebase.

## Security

- API authentication via bearer token (bcrypt-hashed)
- Only 1 active API key allowed at a time
- Rotate keys via `POST /api/v1/auth/keys/rotate`
- Revoke keys via `DELETE /api/v1/auth/keys`
- Per-key request quotas are in-memory fixed windows keyed by a SHA-256 digest of the active key. Configure `RATE_LIMIT_PER_KEY_ENABLED` (default `true`), `RATE_LIMIT_PER_KEY_MAX_REQUESTS` (default `300`), and `RATE_LIMIT_PER_KEY_WINDOW_SECONDS` (default `60`). Only one API key is active, so authenticated traffic shares one bucket until rotation or revocation clears it. Counters are per-process and reset on restart.
- Provider API keys saved in Settings (`tmdb_api_key`, `tvdb_api_key`, `omdb_api_key`, `anilist_api_key`) are encrypted at rest with Fernet. Set `PROVIDER_KEY_ENCRYPTION_KEY` in the backend environment to a Fernet key, for example generated with `python3 -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`. Writes fail if the key is missing or invalid; never remove or change it after keys are saved (rotation is not supported). Keys remain masked in `GET /settings` and decrypt transparently when providers are constructed.
- CORS uses an explicit allow-list via `CORS_ALLOWED_ORIGINS` (comma-separated origins) rather than the `*` wildcard, and credentials are supported for those origins. The default allows the Tailscale HTTPS origin (`https://metadatarr.tail0307d.ts.net`) and local development (`http://localhost:5253`, `http://127.0.0.1:5253`); the packaged same-origin UI served by nginx is unaffected. Setting the variable to an empty value fails closed and refuses to start.

## Request logging & retention

Each handled request writes one `request_log` row: method, path (no query
string), status code, latency, client host, and the API key id when available.
Raw API keys, `Authorization` headers, and query strings are never stored.
Logging is fail-open — a logging failure never turns a request into a 500.

Rows are pruned by age and count on startup and on an interval, using bounded
batched deletes. Configure with `REQUEST_LOG_ENABLED`,
`REQUEST_LOG_RETENTION_DAYS`, `REQUEST_LOG_MAX_ROWS`,
`REQUEST_LOG_SWEEP_INTERVAL_MINUTES`, and `REQUEST_LOG_BATCH_SIZE`.

## License

MIT
