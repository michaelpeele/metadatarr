# docker-compose.yml with arr_network — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for docker-compose.yml with arr_network.

## Goal
Capture the current `code/docker-compose.yml` as the source of truth and the intended `arr_network` external dual-network design as an explicit, linked plan (sprint:roadmap-reconciliation). This is a documentation-only change: no source, compose, config, dependency, build output, image, or container state is modified.

## Requirements
- `code/docker-compose.yml` declares top-level `version: '3.8'`. Under Compose v2 this key is obsolete and emits a warning only; it is unchanged.
- Service `tailscale` runs image `tailscale/tailscale:latest`, sets `container_name: ts-metadatarr`, `hostname: metadatarr`, mounts `${TS_DATA_DIR:-...}/tailscale-data` and `/dev/net/tun`, adds capabilities `net_admin` and `sys_module`, and publishes `"${WEB_PORT:-5253}:80"` and `"5443:443"`.
- Service `metadatarr` builds from `build: .` with `Dockerfile`, sets `image: metadatarr:latest` and `container_name: metadatarr`, uses `network_mode: "service:tailscale"` so it shares the tailscale network namespace, and `depends_on: tailscale`.
- `metadatarr` environment is `DATABASE_URL` (`sqlite+aiosqlite:////data/db/metadatarr.db`), `IMAGE_CACHE_DIR` (`/data/image_cache`), `INITIAL_API_KEY` (`${METADATARR_INITIAL_API_KEY:-}`), and `LOG_LEVEL` (`info`); it mounts the named volume `metadatarr_data:/data`, and its healthcheck targets `curl -f http://127.0.0.1:5252/health` (consistent with the shared tailscale namespace), and carries the watchtower label `com.centurylinklabs.watchtower.enable=true`.
- The intended `arr_network` consumer path is `http://metadatarr:5252` per `.project_documents/TECHNICAL.md`; consumers such as Curatarr/Splitarr reach the API over that external network.
- Service `doctor` is a profile service enabled only with `COMPOSE_PROFILES=doctor`; it builds from `./doctor`, mounts `/var/run/docker.sock` and `${CODEBASE_ROOT:-./}:/codebase:rw`, and is configured via `COMPOSE_FILE` and `DOCKER_GID`.
- Top-level `volumes: metadatarr_data` (named `metadatarr_data`) is declared for persistent data.
- Primary gap: `.project_documents/DESIGN.md` §9.1 and §12 and `.project_documents/TECHNICAL.md` describe an external `arr_network` + `tailscale` dual-network setup with no host ports, but the real `code/docker-compose.yml` defines neither a top-level `networks:` block nor any `arr_network` reference; it instead uses `network_mode: "service:tailscale"`. This gap is recorded here explicitly and no `arr_network` block is fabricated.
- Naming drift: `arr_network` is the canonical name (DESIGN.md wins on conflict); `code/README.md` uses `metadatarr_network` in its optional network-isolation snippet.

## File map
- `code/docker-compose.yml` — `version: '3.8'`, `tailscale`, `metadatarr` (`network_mode: "service:tailscale"`), `doctor` profile service, and top-level `metadatarr_data` volume; no `networks:` block and no `arr_network`.
- `code/DOCKER.md` — single-container nginx + uvicorn reference, Tailscale sidecar ports, and no-published-ports architecture notes.
- `.project_documents/DESIGN.md` — §9.1 Internal-Only Binding and §12 Docker Deployment describe the external `arr_network` + `tailscale` dual-network design with no host ports.
- `.project_documents/TECHNICAL.md` — Docker / `docker-compose.yml` section describing `arr_network` + `tailscale` networks and the `http://metadatarr:5252` consumer path.
- `.project_documents/ROADMAP.md` — Docker section line `docker-compose.yml with arr_network`.
- `.project_documents/PENDING_TESTS.md` — line `Container starts and connects to arr_network` (moved to `sprint:release-prep`; container behavior out of scope for `sprint:tests`).
- `code/README.md` — optional network-isolation snippet using `metadatarr_network` (naming drift).

## Acceptance criteria
- [ ] `code/docker-compose.yml` declares `version: '3.8'`, services `tailscale`, `metadatarr`, and profile service `doctor`, plus top-level volume `metadatarr_data`.
- [ ] `tailscale` publishes `"${WEB_PORT:-5253}:80"` and `"5443:443"`; `metadatarr` uses `network_mode: "service:tailscale"` with a `127.0.0.1:5252` healthcheck.
- [ ] The gap is documented: DESIGN §9.1/§12 and TECHNICAL describe an external `arr_network` + `tailscale` dual-network setup, but `code/docker-compose.yml` defines no top-level `networks:` block and no `arr_network`; no `arr_network` block is fabricated.
- [ ] `code/README.md` `metadatarr_network` drift is noted with `arr_network` recorded as canonical.
- [ ] Scope stays on `arr_network` documentation; the separate "no ports published to host (internal only)" roadmap item is not claimed complete despite the tailscale sidecar's published ports.