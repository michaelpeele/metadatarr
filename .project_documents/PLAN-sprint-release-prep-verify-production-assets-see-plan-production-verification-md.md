# Production asset verification — fully mapped implementation plan

Status: planned. This PLAN WRITE step creates mapping only; no implementation performed.
Plan item: `(plan) [sprint:release-prep] Verify production assets — see [PLAN-production-verification.md](PLAN-production-verification.md).`
Input: [PLAN-production-verification.md](PLAN-production-verification.md), `plan.md`, [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md), [PROMPT-develop-tests.md](PROMPT-develop-tests.md), [DESIGN.md](DESIGN.md).

## Goal

Promote the current frontend assets to the `metadatarr` container and prove production serves them. This is a verification-only release-prep task: no source change is expected. On any verification failure, repair source, rebuild, re-inject, and re-verify (no rollback step required).

## Current verified state

- Container name: `metadatarr`; served from `/var/www/html` inside the container.
- Real injector on this host: `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` (the plan's `/self-config/...` path does not exist here or in the container).
- Injector reads a fixed tar at `TAR_PATH = '/tmp/metadatarr-dist.tar'` and targets container `metadatarr` at `/var/www/html`, then reloads nginx.
- User directive: move the tar out of `/tmp` into the project folder so it is not outside the workspace.
- Frontend sprint already promoted final assets; a fresh `npm run build` from unchanged source is expected to reproduce the same content hash.
- Frontend build output lives in `code/frontend/dist` (`index.html`, `favicon.svg`, `assets/`).
- Looparr precedent: production evidence is recorded inline in the plan completion note and in `.project_documents/PROGRESS.md`, not in a new plan document.
- Handoff validator: `scripts/validate-handoff.js` (project-local; `/app/scripts/validate-handoff.js` is absent here) rejects meta-prompt phrasing via `src/engine.js` `isMetaPromptHandoff`.

## Decisions

1. Use the real injector path `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js`; do not reference the nonexistent `/self-config/...` path.
2. Stage the dist tar inside the project at `.looparr/metadatarr-dist.tar` (project-local, not `/tmp`). Because the injector hardcodes `TAR_PATH='/tmp/metadatarr-dist.tar'`, the implementation step copies the project tar to `/tmp/metadatarr-dist.tar` immediately before running the injector (staging copy only; the durable artifact stays in the project).
3. Reword acceptance from "new bundle name from current build" to "served bundle name matches current `code/frontend/dist`" — no source change is expected.
4. On verification failure: repair source, rebuild, re-inject, re-verify. No explicit rollback step.
5. Record production evidence in `.project_documents/PROGRESS.md` (new dated session entry) and echo a concise summary in the handoff; do not create a separate evidence plan document.
6. Apply the full production gate from `plan.md` and [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md): build, documented-injector promotion, container health, served asset match, favicon, auth status through nginx.
7. Use project validator `node scripts/validate-handoff.js <draft>`; avoid meta-prompt phrasing in the handoff.

## Design

### Promotion flow

1. Build: `cd code/frontend && npm run build`.
2. Tar the dist into the project: `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .`.
3. Stage for the injector: `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar`.
4. Inspect the injector, then run: `node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js`.
5. Verify container health, served `index.html`/`assets`/`favicon.svg` against `code/frontend/dist`, and `/api/v1/auth/keys/status` through nginx.

### Evidence contract

- Record exact commands and observed results in a new dated section of `.project_documents/PROGRESS.md`.
- Evidence must include: build asset filenames, container state, served asset names vs local `dist`, favicon HTTP result, and auth-status HTTP result through nginx.

## File map

- Create `.project_documents/PLAN-sprint-release-prep-verify-production-assets-see-plan-production-verification-md.md` — this plan.
- Edit `plan.md` — replace the original `(plan)` release-prep task line with generated checklist tasks; preserve the production verification gate markers.
- Create `.looparr/metadatarr-dist.tar` — project-local dist tar (generated during implementation, not committed).
- Read only: `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` — injector (hardcoded `TAR_PATH`, container `metadatarr`, target `/var/www/html`).
- Read only: `code/frontend/dist/` — build output to match against served assets.
- Edit `.project_documents/PROGRESS.md` — append dated production evidence entry.
- Edit `.looparr/next_prompt.txt` — validated handoff after the production gate passes.

## Ordered steps

1. Create or switch to the task branch per [PROMPT-sandbox-first.md](PROMPT-sandbox-first.md).
2. Run `cd code/frontend && npm run build`.
3. Tar dist into the project: `tar -cf .looparr/metadatarr-dist.tar -C code/frontend/dist .`.
4. Stage the tar for the injector: `cp .looparr/metadatarr-dist.tar /tmp/metadatarr-dist.tar`.
5. Inspect `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js` before use.
6. Promote: `node /home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js`.
7. Confirm container `metadatarr` is healthy and running on promoted content.
8. Confirm served `index.html` links the expected asset names and `/favicon.svg`.
9. Confirm served asset names match local `code/frontend/dist`.
10. Confirm `/favicon.svg` is served.
11. Confirm `/api/v1/auth/keys/status` responds through nginx.
12. Record exact commands and results in `.project_documents/PROGRESS.md`.
13. On any failure in steps 7-11: repair source, rebuild (step 2), re-tar (step 3), re-stage (step 4), re-inject (step 6), re-verify.
14. Only then mark source-changing tasks `[x]` and write the validated handoff to `.looparr/next_prompt.txt`.

## Tests

- `cd code/frontend && npm run build` — frontend bundle from current source.
- `node scripts/test-production-gate.js` — production gate markers and no raw compose.
- `node scripts/test-plan-links.js` — plan links resolve and prefixes valid.
- `npm test` — full standing suite (regression guard; no source change expected).
- Live production checks from steps 7-11 against the `metadatarr` container.
- Production evidence recorded in `.project_documents/PROGRESS.md`.

## Acceptance criteria

- [ ] Production promotion uses `/home/michaelpeele/pi-ai-workspace/omniroute-data/patches/inject-metadatarr-dist.js`, never raw `docker compose`.
- [ ] Dist tar is staged inside the project (`.looparr/metadatarr-dist.tar`), not only in `/tmp`.
- [ ] Container `metadatarr` is healthy and running on promoted content.
- [ ] Served bundle name matches current `code/frontend/dist`.
- [ ] Production serves the favicon.
- [ ] `/api/v1/auth/keys/status` responds through nginx.
- [ ] Exact production commands and results are recorded in `.project_documents/PROGRESS.md`.
- [ ] Task stays unchecked until evidence is recorded.
- [ ] Handoff is validated and written only after the production gate passes.

## Risks

- Injector hardcodes `TAR_PATH='/tmp/metadatarr-dist.tar'`; the project-local tar must be copied to `/tmp` before each run, or the injector reads a stale tar.
- A fresh build from unchanged source may reproduce the same hash; acceptance is reworded to "served matches local `dist`" to avoid a false failure.
- Revoking or rotating keys during auth checks can invalidate a seeded key; use a read-only status check.
- nginx may cache; the injector reloads nginx, but a second reload or short wait may be needed.
- `/app/scripts/validate-handoff.js` is absent; use the project validator and avoid meta-prompt phrasing.
- Source-changing tasks must not be marked `[x]` until the production gate passes.