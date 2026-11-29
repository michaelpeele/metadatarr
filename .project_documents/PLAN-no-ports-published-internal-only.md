# No ports published to host (metadatarr, internal only) — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for no ports published to host (internal only).

## Goal
Record, as an explicit linked plan (sprint:roadmap-reconciliation), that the `metadatarr` service itself publishes no host ports and is reachable only internally (over `arr_network` for API consumers and over Tailscale for the UI). This is a documentation-only change: no source, compose, config, dependency, build output, image, or container state is modified. Scope is strictly the `metadatarr` service — this plan does not claim that the whole stack publishes no host ports.

## Requirements
- Current state (`code/docker-compose.yml`): service `metadatarr` (lines 29-53) has no `ports:` block. It uses `network_mode: "service:tailscale"` (line 36), shares the tailscale network namespace, and its healthcheck runs `curl -f http://127.0.0.1:5252/health` (line 47), which is consistent with that shared namespace.
- Current consumers reach the API at `http://metadatarr:5252` per `.project_documents/TECHNICAL.md` line 81 (Curatarr/Splitarr on `arr_network`); UI access is over Tailscale, with a host port as an opt-in end-user edit, not a default.
- Service-scoped tension recorded explicitly: the separate `tailscale` sidecar *does* publish host ports `"${WEB_PORT:-5253}:80"` and `"5443:443"` (`code/docker-compose.yml` lines 23-26). Therefore "no ports published to host" is true only of `metadatarr`; the stack as a whole has sidecar-hosted mappings. Acceptance criteria below are scoped accordingly and never claim whole-stack compliance.
- `.project_documents/DESIGN.md` §9.1 Internal-Only Binding (lines 569-595) states UI access is via Tailscale "without exposing host ports" (lines 574-575) and provides an optional `5253:5253` exposure only for end users who do not use Tailscale (lines 586-592). DESIGN.md is authoritative on conflict, so internal-only is the intended default for `metadatarr`.
- `.project_documents/DESIGN.md` §12 reinforces this: "Port exposure: None published to host by default. Access UI over Tailscale." (line 719); the multi-stage Dockerfile section (lines 726-734) describes nginx on 5253 proxying to an internal FastAPI port; and the Key Decisions table row (line 787) records "No ports published to host" for internal network access via Tailscale.
- `.project_documents/TECHNICAL.md` Docker section line 77 states "No `ports:` by default — internal/ tailscale only.", matching the compose reality for `metadatarr`.
- Documentation drift noted explicitly: `code/DOCKER.md` line 153 already claims "No published ports: All access via Tailscale network", while line 82 offers `http://localhost:5253` when `WEB_PORT` is mapped and line 90 documents `WEB_PORT` as a local HTTP port mapping (default 5253). The mapping is on the `tailscale` sidecar, not on `metadatarr`; this drift is recorded here and no runtime or doc correction outside this plan is made.
- Roadmap source: `.project_documents/ROADMAP.md` line 39 ("No ports published to host (internal only)") is the item this plan covers.
- No runtime change: `code/docker-compose.yml` and `code/DOCKER.md` are cited as evidence only and are left unchanged.

## File map
- `code/docker-compose.yml` — `metadatarr` service lines 29-53: no `ports:`, `network_mode: "service:tailscale"` (36), `127.0.0.1:5252` healthcheck (47); `tailscale` sidecar `ports:` lines 23-26.
- `code/DOCKER.md` — line 82 local `http://localhost:5253`, line 90 `WEB_PORT`, line 153 "No published ports" (drift).
- `.project_documents/DESIGN.md` — §9.1 Internal-Only Binding (569-595), §12 port exposure/Dockerfile (719, 726-734), Key Decisions security row (787).
- `.project_documents/TECHNICAL.md` — Docker section lines 77-83: "No `ports:` by default" and consumer path `http://metadatarr:5252` (81).
- `.project_documents/ROADMAP.md` — Docker section line 39: "No ports published to host (internal only)".

## Acceptance criteria
- [ ] This plan is linked from `plan.md` and records the `metadatarr` service as publishing no host ports (internal only), with no runtime change.
- [ ] The current `metadatarr` state is captured: no `ports:` block in `code/docker-compose.yml`, `network_mode: "service:tailscale"` (line 36), `127.0.0.1:5252` healthcheck (line 47), and consumer path `http://metadatarr:5252` (`.project_documents/TECHNICAL.md` line 81).
- [ ] The tailscale sidecar's published `"${WEB_PORT:-5253}:80"` and `"5443:443"` (lines 23-26) are recorded as a service-scoped tension, and DESIGN.md §9.1/§12 plus the security row are named as authoritative for the internal-only default.
- [ ] The `code/DOCKER.md` drift (line 153 vs. lines 82 and 90) is noted explicitly, with the mapping attributed to the sidecar rather than to `metadatarr`.
- [ ] Scope remains on `metadatarr` only; no claim is made that the whole stack publishes no host ports.
