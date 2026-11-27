# Production verification — implementation plan

Status: planned.
Plan item: Verify production assets.
Directive: [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md).

## Goal
Promote current frontend assets and prove production serves them.

## Current verified state
- Container name from session notes: `metadatarr`.
- Frontend build copies to `/var/www/html` inside container.
- Documented promotion path: `npm run build`, tar `dist`, run `/self-config/omniroute-data/patches/inject-metadatarr-dist.js`, verify with `docker exec metadatarr curl -s http://127.0.0.1:5253/`.
- No raw `docker compose` for production promotion.

## Ordered steps
1. Run `cd code/frontend && npm run build`.
2. Inspect `/self-config/omniroute-data/patches/inject-metadatarr-dist.js` before use.
3. Promote with the injector.
4. Confirm container healthy and running.
5. Confirm served `index.html` links `/favicon.svg`.
6. Confirm served asset names match local `code/frontend/dist`.
7. Confirm `/favicon.svg` served.
8. Confirm `/api/v1/auth/keys/status` reachable through nginx.
9. Record exact commands and results.

## Acceptance criteria
- [ ] Production serves the new bundle name from current build.
- [ ] Production serves the favicon.
- [ ] API path responds through nginx.
- [ ] Task stays unchecked until evidence recorded.
