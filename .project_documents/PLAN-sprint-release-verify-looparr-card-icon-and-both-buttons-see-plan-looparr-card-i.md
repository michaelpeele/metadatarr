# Plan write — verify Looparr card icon and both buttons (sprint:release)

Task: `(plan) [sprint:release] Verify Looparr card icon and both buttons — see [PLAN-looparr-card-icon.md](.project_documents/PLAN-looparr-card-icon.md).`

## Design

- Scope: step 12 verification only. No code changes, no frontend rebuild, no promotion run.
- Verification mode per user answers: file-location checks, no browser screenshots. Evidence = recorded file paths plus curl HTTP status codes.
- Icon: verify `code/frontend/public/favicon.svg` exists, `code/frontend/dist/favicon.svg` exists, and both `index.html` files reference `/favicon.svg`. Icon identity is accepted by file presence and visual note ("it looks good"); no hash comparison needed.
- Survivability verified read-only, not by running a build: `vite` default `publicDir` copies `public/` into `dist/` on build (confirmed in `code/frontend/vite.config.js` — no override), and `code/Dockerfile` line 34 copies `/frontend/dist` to `/var/www/html` in the image stage, so rebuild and promotion preserve the icon by construction.
- Buttons: verification is curl of the generated (stored) URLs, not UI clicks:
  - GitHub: `https://github.com/michaelpeele/metadatarr` (lowercase, stored in step 11).
  - Docker: `https://github.com/users/michaelpeele/packages/container/package/metadatarr` (package-page form stored in step 11).
  - Both must return HTTP 200 (following redirects).
- Before curl, GET the Looparr API (`http://127.0.0.1:4188/api/state`) and confirm the MetaDatarr project still holds the two stored URLs, so the curl verifies exactly what Looparr renders.
- If a criterion fails: report the failure and leave it unchecked. User states the setup already works, so this step is confirm-and-record; fixes are out of scope for the verification phase.

## File map

- Write: `.project_documents/PLAN-sprint-release-verify-looparr-card-icon-and-both-buttons-see-plan-looparr-card-i.md` — this mapped plan.
- Edit: `plan.md` — replace the original unchecked step 12 `(plan)` line with a checked parent line plus concrete `- [ ]` subtasks; one subtask keeps the `- [ ] (plan) [sprint:release]` prefix so `scripts/test-plan-links.js` still finds exactly one backlog plan task.
- Write then move: `.looparr/next_prompt.handoff.tmp` → `.looparr/next_prompt.txt` — validated handoff for the next (execution) phase.
- Read only: `.project_documents/PLAN-looparr-card-icon.md`, `code/frontend/vite.config.js`, `code/frontend/index.html`, `code/frontend/dist/index.html`, `code/Dockerfile`.
- External read-only: Looparr API `GET http://127.0.0.1:4188/api/state`; GitHub repo and Docker package-page URLs via curl.
- No edits: `src/**`, `code/**`, `scripts/**`, `.project_documents/PLAN-looparr-card-icon.md`.

## Ordered steps

1. Write this mapped plan document at the exact requested path.
2. Replace the original step 12 `(plan)` line in `plan.md` with a checked parent line linking this document and `PLAN-looparr-card-icon.md`, followed by concrete unchecked subtasks (icon file checks, vite/Dockerfile survivability checks, Looparr API stored-value check, curl of both URLs, evidence recording). Keep exactly one generated subtask starting `- [ ] (plan) [sprint:release]`.
3. Draft the concise analysis handoff to `.looparr/next_prompt.handoff.tmp`.
4. Run `node "/app/scripts/validate-handoff.js" .looparr/next_prompt.handoff.tmp`; correct only reported phrasing and rerun until clean.
5. Move the clean draft to `.looparr/next_prompt.txt`, overwriting it.
6. Next phase (execution): verify icon file locations, vite publicDir copy and Dockerfile dist copy; GET Looparr state and confirm both stored URLs; curl both URLs and record HTTP statuses; record evidence in PROGRESS.md; tick plan.md subtasks; leave unchecked and report anything that fails.
7. Run `node scripts/test-plan-links.js` after the `plan.md` edit.

## Tests

- `node "/app/scripts/validate-handoff.js" .looparr/next_prompt.handoff.tmp` must print `Handoff clean` before the move.
- `node scripts/test-plan-links.js` must pass after the `plan.md` edit: exactly one `- [ ] (plan) [sprint:release]` line in the backlog section, and the backlog must still mention `card icon`.
- Icon checks are file-existence and reference checks (`ls`/`grep`); no build run.
- Button checks are `curl -sS -o /dev/null -w "%{http_code}" -L` on both URLs; expected 200.

## Acceptance criteria

- [ ] `code/frontend/public/favicon.svg` and `code/frontend/dist/favicon.svg` exist; both `index.html` files reference `/favicon.svg` (locations recorded).
- [ ] Survivability verified read-only: vite default `publicDir` behavior (no override in `vite.config.js`) plus `code/Dockerfile` copying `dist` to `/var/www/html`; no rebuild or promotion executed.
- [ ] Looparr API still stores `githubRepoUrl` = `https://github.com/michaelpeele/metadatarr` and `dockerRepoUrl` = `https://github.com/users/michaelpeele/packages/container/package/metadatarr` for the MetaDatarr project.
- [ ] curl of the GitHub URL returns HTTP 200 (following redirects).
- [ ] curl of the Docker package-page URL returns HTTP 200 (following redirects).
- [ ] Evidence recorded; any failed criterion is reported and left unchecked, not fixed in this step.
- [ ] `plan.md` no longer contains the original unchecked step 12 `(plan)` line; one generated `- [ ] (plan) [sprint:release]` subtask remains.
- [ ] Handoff validated clean before `.looparr/next_prompt.txt` is overwritten.
- [ ] No repository source code changed.

## Risks

- Vite's `publicDir` default is the survivability argument; if a future config change overrides it, the read-only check would miss a real regression — mitigated by grepping the actual config.
- GitHub package pages may 403/redirect for unauthenticated curl (private or rate-limited); record the status and follow-redirects result rather than forcing a browser check.
- Looparr may rewrite or drop stored URLs on restart; the GET-before-curl check catches drift between step 11 storage and current state.
- Replacing the last backlog `(plan)` line without a generated marker drops the expected count to zero and fails `scripts/test-plan-links.js`; keep one.
- Handoff validator rejects meta/phishing-style phrasing; draft must avoid those patterns.
- Port 4188 Looparr instance may be down during execution; in that case record the connection failure and leave the stored-value criterion unchecked rather than editing Looparr config directly.
