# MetaDatarr

[![Docker Publish](https://github.com/michaelpeele/metadatarr/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/michaelpeele/metadatarr/actions/workflows/docker-publish.yml)

MetaDatarr is a centralized metadata cache service for the *arr ecosystem. It
caches and serves TMDB poster images, title/year data, and manual match
management behind a single authenticated API, with a web UI for registering
source folders and curating matches.

## Quickstart

See [code/README.md](code/README.md) for the full setup guide and API reference.

## Docker image

Multiarch image (`linux/amd64`, `linux/arm64`) published to GHCR:

```
docker pull ghcr.io/michaelpeele/metadatarr:v1.0
docker tag ghcr.io/michaelpeele/metadatarr:v1.0 metadatarr:latest
```

Package: [ghcr.io/michaelpeele/metadatarr](https://github.com/michaelpeele/metadatarr/pkgs/container/metadatarr)

Current version: `1.0.0`. The project follows
[SemVer](docs/VERSIONING.md) with root `package.json` as the authoritative
version source. Pin a `vX.Y.Z` image tag for reproducible deployments; `latest`
tracks the newest release. The historical `v1.0` tag maps to `1.0.0`.

You can also build locally from `code/` instead of pulling the published image.

## Setup

1. Copy the tracked template to a local, ignored environment file:

   ```
   cp code/.env.example code/.env
   ```

2. Generate an initial bearer key and put it in `code/.env`:

   ```
   openssl rand -hex 32
   ```

   Use that value for `INITIAL_API_KEY`. The current compose file reads the
   deprecated alias `METADATARR_INITIAL_API_KEY`, so set the alias to the same
   value. If no key is configured, no key is seeded and the API is unusable.
   MetaDatarr does **not** print the seeded key to its logs; save it yourself.

3. Also set `TS_AUTHKEY`, an absolute `TS_DATA_DIR`, `WEB_PORT`, and an explicit
   `CORS_ALLOWED_ORIGINS` allow-list in `code/.env`. See
   [code/README.md](code/README.md) for the full variable list and Tailscale
   serve configuration.

4. Start the stack from `code/`:

   ```
   docker compose up -d
   ```

5. Open the Tailscale HTTPS hostname configured in
   `code/tailscale-serve.example.json`, or `http://localhost:${WEB_PORT}` on the
   Docker host, and enter the key at the setup screen. The backend (`5252`) and
   frontend (`5253`) are internal; only the Tailscale sidecar publishes host
   ports.

## Screenshots

![Setup screen](docs/images/setup.png)

![Sources page](docs/images/sources.png)

![Matches page](docs/images/matches.png)

![Settings page](docs/images/settings.png)

## API overview

All `/api/v1/*` requests use `Authorization: Bearer <key>`. The public health
check is `/health` (reachable through nginx as `/api/health`) and sits outside
`/api/v1`.

Main route groups:

- `/api/v1/auth` — seed status, create, rotate, and revoke API keys
- `/api/v1/sources` — register, list, inspect, update, delete, and browse source items
- `/api/v1/metadata` and `/api/v1/matches` — search providers, fetch details/images, and manage manual matches
- `/api/v1/settings` and `/api/v1/images` — provider keys, cache settings, and cached image proxy
- `/api/v1/plex` — account linking, server discovery/selection, and rescans
- `/api/v1/import`, `/api/v1/cache-refresh`, `/api/v1/request-log` — background jobs and retention

Every method, query parameter, and request body is documented in
[code/README.md](code/README.md).

## Dependency audit

Run the dependency audit gate from the repository root:

```
npm audit --prefix code/frontend --audit-level=high
pip-audit -r code/backend/requirements.txt
pip-audit -r code/backend/requirements-dev.txt
npm run test:dependency-audit
```

`npm run test:dependency-audit` runs all three scanners and is part of `npm test`.
High or critical advisories block unless reviewed as dev-only and excluded from the
shipped image. Low and medium advisories are non-blocking unless reachable in the
shipped image. Missing tools, offline scanners, or unreadable results fail the gate.

Accepted dev-only exceptions: `GHSA-68fv-2mgg-jv7q` (source-map-js),
`GHSA-587h-7wmj-h5pm` (vite), `GHSA-5gmw-xhrv-c9v3` and
`GHSA-85c8-ppgw-ccpr` (tinypool), `GHSA-5xrq-8626-4rwp` (vitest). Reviewed
low/medium non-blocking advisories: `GHSA-67mh-4wv8-2f99`,
`GHSA-rj75-hqrm-r3gf`, `GHSA-4w7w-66w2-5vf9`, `GHSA-v6wh-96g9-6wx3`,
`GHSA-698v-4r3x-3vcv`, `GHSA-r825-w8mm-5pxw`, `GHSA-9jrq-w75r-8gcw`,
`GHSA-rq7h-c2jc-7f22`, `GHSA-fx2h-pf6j-xcff`. See [SECURITY.md](SECURITY.md).

## Security

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for issue, pull request, setup, style, test, and security reporting guidance.

## License

MIT — see [LICENSE](LICENSE).
