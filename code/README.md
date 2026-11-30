# MetaDatarr

Centralized metadata cache service for the *arr ecosystem. Provides poster images, title/year data, and manual match management via TMDB.

## Quick Start

1. **Create environment file:**
   ```bash
   cp .env.example .env
   ```

2. **Configure Tailscale access:**
   Edit `.env` and add your Tailscale auth key:
   ```bash
   TS_AUTHKEY=tskey-auth-your-key-here
   ```
   Generate from [Tailscale Admin Console > Settings > Keys](https://login.tailscale.com/admin/settings/keys)

3. **Start the service:**
   ```bash
   docker compose up -d --build
   ```

4. **Access the UI:**
   - Via Tailscale: `https://metadatarr.tail0307d.ts.net`
   - Via local port (if published): `http://localhost:5253`

5. **Get your API key:**
   The first time you run MetaDatarr, an API key is automatically generated and logged to the console. View it with:
   ```bash
   docker logs metadatarr 2>&1 | grep "Initial API key"
   ```

6. **Configure TMDB API key:**
   - Visit the UI and navigate to Settings
   - Add your [TMDB API key](https://www.themoviedb.org/settings/api) (v3 auth)
   - Without this key, poster images will not be available

## Architecture

- **Backend (port 5252):** FastAPI + SQLite + TMDB provider
- **Frontend (port 5253):** React + Vite + Tailwind CSS
- **Tailscale sidecar:** HTTPS termination via port 443
- **Network mode:** Shares network stack with Tailscale container

## HTTPS Setup

Tailscale is the supported HTTPS terminator and reverse proxy. It terminates TLS on `443` and proxies to nginx on `127.0.0.1:5253`. nginx stays HTTP-only on `5252` and `5253`; no new host ports are published.

1. Set `TS_DATA_DIR` in `.env` to an absolute host path (default: `code/tailscale-data`).
2. Copy the repo-tracked template to the runtime config after setting `TS_DATA_DIR`:
   ```bash
   cp code/tailscale-serve.example.json "${TS_DATA_DIR}/serve.json"
   ```
3. Start the stack and access `https://metadatarr.tail0307d.ts.net`.
4. Keep `CORS_ALLOWED_ORIGINS=https://metadatarr.tail0307d.ts.net,http://localhost:5253,http://127.0.0.1:5253` so the HTTPS origin is allowed. Local `http://localhost:5253` still works when published.

Tailscale manages certificates under `${TS_DATA_DIR}/certs`. Never commit those certs or `code/tailscale-data/`; both are runtime-only state.

Verify HTTPS and the active serve config:

```bash
curl -k -i https://metadatarr.tail0307d.ts.net/api/v1/auth/keys/status
docker exec ts-metadatarr tailscale serve status
```

## API Usage

All API requests require the `Authorization: Bearer <api_key>` header.

### Register a Source
`source_type` must be one of `curatarr`, `splitarr`, or `manual`.
```bash
curl -X POST https://metadatarr.tail0307d.ts.net/api/v1/sources \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "movies",
    "source_type": "manual",
    "base_path": "/media/movies"
  }'
```

### Search TMDB
`media_type` is required (`movie` or `tv`); `year` is optional.
```bash
curl -X GET "https://metadatarr.tail0307d.ts.net/api/v1/matches/search?q=The%20Matrix&media_type=movie&year=1999" \
  -H "Authorization: Bearer your-api-key"
```

### Create Manual Match
`local_year` is optional; `local_folder_path` is relative to the source `base_path`.
```bash
curl -X POST https://metadatarr.tail0307d.ts.net/api/v1/matches \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{
    "source_id": 1,
    "media_type": "movie",
    "local_title": "The Matrix",
    "local_year": 1999,
    "local_folder_path": "The Matrix (1999)",
    "tmdb_id": 603
  }'
```

### Plex Link Status
Reports whether a Plex account is linked and which discovered server is selected. The response contains only `linked` and `selected_server`; no token or client identifier is ever returned.
```bash
curl -X GET https://metadatarr.tail0307d.ts.net/api/v1/plex/status \
  -H "Authorization: Bearer your-api-key"
```
```json
{"linked": true, "selected_server": "3f2a1c9e-..."}
```

`selected_server` is `null` when no server has been chosen yet.

### Plex Servers
Lists the Plex Media Servers discovered for the linked account, local-first and relay-last. Each server exposes a stable `server_id` (taken from the Plex resource `clientIdentifier` or `machineIdentifier`), a display `name`, and its `connections`. No token or install client identifier is returned.
```bash
curl -X GET https://metadatarr.tail0307d.ts.net/api/v1/plex/servers \
  -H "Authorization: Bearer your-api-key"
```
```json
{"servers": [{"server_id": "3f2a1c9e-...", "name": "Main", "connections": [{"uri": "http://10.0.0.5:32400", "local": true, "relay": false}]}]}
```

### Select Plex Server
Persists the chosen server for the linked account so the selection survives reloads. The `server_id` must match a currently discovered server; unknown ids are rejected and an unlinked account returns `409`. No token or install client identifier is returned.
```bash
curl -X POST https://metadatarr.tail0307d.ts.net/api/v1/plex/servers/select \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -d '{"server_id": "3f2a1c9e-..."}'
```
```json
{"selected_server": "3f2a1c9e-..."}
```

## Volumes

- **metadatarr_data:** SQLite database + image cache (persisted)
- **tailscale-data:** Tailscale state + serve.json config

## Ports

- `5252` — Backend API (internal)
- `5253` — Frontend UI (mapped to host `WEB_PORT`)
- `80/443` — Tailscale HTTP/HTTPS (mapped to host)

## Environment variables and secrets

`code/.env.example` is a tracked, placeholder-only template covering every
`Settings` name plus deploy-only variables. Copy it to the local, ignored
`code/.env` and fill in real values there; never commit a populated `.env`,
put keys in image layers, or paste them into logs.

- `INITIAL_API_KEY` — canonical name for the key seeded on first boot.
- `METADATARR_INITIAL_API_KEY` — **deprecated** deploy alias of `INITIAL_API_KEY`;
  supported by `docker-compose.yml` and the start scripts for existing installs.
- `DATABASE_URL` — defaults to `sqlite+aiosqlite:////data/metadatarr.db`.
- `TS_AUTHKEY`, `TS_CERT_DOMAIN`, `TS_DATA_DIR`, `WEB_PORT`, `DOCKER_GID`,
  `CODEBASE_ROOT` — deploy-only names; see the template for the full list.
- Provider credentials use `TVDB_API_KEY`, `TVDB_PIN`, `OMDB_API_KEY`, and
  `ANILIST_API_KEY`; TMDB uses `INITIAL_API_KEY` as its environment fallback.
- Encryption keys use `PLEX_TOKEN_ENCRYPTION_KEY` and
  `PROVIDER_KEY_ENCRYPTION_KEY`; TMDB has no separate environment variable.

## Access Without Tailscale

If you want to access MetaDatarr without Tailscale (e.g., local network access or port publishing), the following changes to `docker-compose.yml` would be required:

1. **Add Tailscale service removal:**
   - Remove the `tailscale` service definition entirely
   - Remove the `doctor` service (optional, but it depends on tailscale)

2. **Modify metadatarr service:**
   - Remove `network_mode: "service:tailscale"` 
   - Add explicit port mappings:
     ```yaml
     ports:
       - "5252:5252"  # Backend API
       - "5253:5253"  # Frontend UI
     ```
   - Or map to custom ports:
     ```yaml
     ports:
       - "8080:5252"  # API on host port 8080
       - "8081:5253"  # UI on host port 8081
     ```

3. **Add network configuration (optional):**
   - If you want network isolation, add:
     ```yaml
     networks:
       - metadatarr_network
     ```
   - And define at bottom:
     ```yaml
     networks:
       metadatarr_network:
         driver: bridge
     ```

4. **Remove or comment out volumes related to Tailscale:**
   - Remove `./tailscale-data:/var/lib/tailscale` from metadatarr service

5. **Update .env file:**
   - Remove or comment out `TS_AUTHKEY` (no longer needed)
   - Keep `INITIAL_API_KEY` if using it (`METADATARR_INITIAL_API_KEY` is a deprecated alias)

6. **Alternative: Use Traefik/Caddy for HTTPS**
   - If you need HTTPS without Tailscale, add a reverse proxy:
     ```yaml
     proxy:
       image: traefik:v2.10
       ports:
         - "80:80"
         - "443:443"
       volumes:
         - /var/run/docker.sock:/var/run/docker.sock
       labels:
         - "traefik.http.routers.metadatarr.rule=Host(\`metadatarr.example.com\`)"
         - "traefik.http.routers.metadatarr.entrypoints=websecure"
         - "traefik.http.routers.metadatarr.tls=true"
     ```

**Note:** Without Tailscale's encryption, consider:
- Running on a trusted local network
- Using a separate reverse proxy with HTTPS
- Implementing basic auth or additional security measures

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
- Rotate keys via `POST /v1/auth/keys/rotate`
- Revoke keys via `DELETE /v1/auth/keys`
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
