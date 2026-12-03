# Plan write — link GitHub repo and Docker package in Looparr (sprint:release)

Task: `(plan) [sprint:release] Link GitHub repo and Docker package in Looparr — see [PLAN-looparr-links.md](.project_documents/PLAN-looparr-links.md).`

## Design

- Scope: step 11 only. Persist the two Looparr project links through the Looparr API. Leave rendered button checks for step 12.
- No direct `~/ai-projects/looparr/data/config.json` edit. Looparr may hold config in memory and overwrite a file edit while running.
- Use GET before PATCH. Locate the MetaDatarr project record, capture its project ID, and record current `githubRepoUrl` and `dockerRepoUrl` values.
- Inspect already-linked Looparr projects through the same API. Mirror their stored form. User answer `Do the same thing the other linked repos do` overrides the literal URL form in the source plan when conventions differ.
- GitHub value: `https://github.com/michaelpeele/metadatarr`, lowercase, no `.git` suffix.
- Docker value: apply the linked-repo convention for `ghcr.io/michaelpeele/metadatarr`. Store raw `ghcr.io/michaelpeele/metadatarr` if peers store raw GHCR. Store the package page `https://github.com/users/michaelpeele/packages/container/package/metadatarr` if peers store page URLs or if no linked peer exists.
- PATCH only `githubRepoUrl` and `dockerRepoUrl`. Do not change other project fields.
- GET after PATCH and confirm both values persisted exactly. No browser or UI verification belongs to this step.
- Repository source stays unchanged. Looparr config lives outside this repository.

## File map

- Write: `.project_documents/PLAN-sprint-release-link-github-repo-and-docker-package-in-looparr-see-plan-looparr-l.md` — this mapped plan.
- Edit: `plan.md` — replace the original unchecked `(plan)` step 11 line with a checked parent line plus concrete unchecked top-level `- [ ]` tasks. Keep exactly one generated task starting `- [ ] (plan) [sprint:release]` so `scripts/test-plan-links.js` still sees two backlog tasks with step 12.
- Write then move: `.looparr/next_prompt.handoff.tmp` → `.looparr/next_prompt.txt` — validated analysis handoff for the next phase.
- Read only: `.project_documents/PLAN-looparr-links.md`, `.project_documents/PLAN-looparr-card-icon.md`, `.project_documents/PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md`.
- Read only: `scripts/validate-handoff.js`, `/app/scripts/validate-handoff.js`, `src/engine.js`, `scripts/test-plan-links.js`.
- External target: Looparr API project endpoints, expected `GET /api/projects/<id>` and `PATCH /api/projects/<id>` with `githubRepoUrl` and `dockerRepoUrl`.
- No edits: `scripts/test-plan-links.js`, `src/**`, `code/**`, `.looparr/next_prompt.txt` before the validated move.

## Ordered steps

1. Write this mapped plan document at the exact requested path.
2. Replace the original step 11 `(plan)` line in `plan.md` with a checked parent line that links this document and its source plan, followed by concrete `- [ ]` subtasks. Preserve the backlog marker on one generated subtask.
3. Draft the concise analysis handoff to `.looparr/next_prompt.handoff.tmp`. Restate the API task, name likely files and the external Looparr config, list risks, verification steps, and commit scope. Avoid validator-poison phrasing listed in `src/engine.js`.
4. Run `node "/app/scripts/validate-handoff.js" .looparr/next_prompt.handoff.tmp`. Correct only reported phrasing in the draft and rerun until clean.
5. Move the clean draft to `.looparr/next_prompt.txt`, overwriting the current question-and-answer text.
6. Next phase: GET Looparr projects, identify the MetaDatarr record and linked-repo convention, then PATCH only the two link fields through the API.
7. Next phase: GET the same project and confirm persisted values. Leave button verification for step 12.
8. Run `node scripts/test-plan-links.js`. Optionally run `npm test`; no code changed in this step.

## Tests

- `node "/app/scripts/validate-handoff.js" .looparr/next_prompt.handoff.tmp` must print `Handoff clean` and exit 0 before the move.
- `node scripts/test-plan-links.js` must pass after the `plan.md` edit. The exact backlog assertion expects two lines starting `- [ ] (plan) [sprint:release]`; step 12 supplies one, so step 11 must supply one.
- `npm test` is unchanged by this plan-write step; run only as an optional regression check.
- No code-file test is required for the config PATCH. Verification is API read-back only.

## Recorded stored forms and evidence

Inspected via `GET http://localhost:4188/api/state` before patching:

- MetaDatarr (`c58e8274-775a-4660-98f7-f5c137e5d783`): `githubRepoUrl` = `""`, `dockerRepoUrl` = `""`.
- Peer `looparr`: `githubRepoUrl` = `https://github.com/michaelpeele/looparr`, `dockerRepoUrl` = `https://github.com/users/michaelpeele/packages/container/package/looparr`.
- Peer `Curatarr`: `dockerRepoUrl` = `https://github.com/users/michaelpeele/packages?repo_name=curatarr` (alternate form; not copied).
- Peer `splitarr`: both fields empty.

Decision: store the peer-canonical package-page form, not raw GHCR. Looparr's `normalizedDockerRepoUrl` (`~/ai-projects/looparr/src/config.js`) rewrites raw `ghcr.io/<owner>/<image>` to the same package-page form, confirming the canonical stored value.

PATCH sent only the two fields to `PATCH /api/projects/c58e8274-775a-4660-98f7-f5c137e5d783`:
`{"githubRepoUrl":"https://github.com/michaelpeele/metadatarr","dockerRepoUrl":"https://github.com/users/michaelpeele/packages/container/package/metadatarr"}`.

GET after PATCH confirmed the MetaDatarr record persisted exactly:
`githubRepoUrl` = `https://github.com/michaelpeele/metadatarr`, `dockerRepoUrl` = `https://github.com/users/michaelpeele/packages/container/package/metadatarr`.

## Acceptance criteria

- [x] Looparr config has both `githubRepoUrl` and `dockerRepoUrl` set on the MetaDatarr project through the API.
- [x] `githubRepoUrl` equals `https://github.com/michaelpeele/metadatarr`.
- [x] `dockerRepoUrl` matches the stored form used by other linked repos for `ghcr.io/michaelpeele/metadatarr`, with the documented package-page URL as fallback.
- [x] GET after PATCH confirms both values persisted; no direct config file edit occurred.
- [ ] Rendered GitHub and Docker button checks remain in step 12.
- [ ] `plan.md` no longer contains the original unchecked `(plan)` step 11 line; concrete generated subtasks exist.
- [ ] Handoff was validated clean before overwrite of `.looparr/next_prompt.txt`.
- [ ] No repository source code changed.

## Risks

- Direct config edit can be overwritten by a running Looparr instance; API use avoids this.
- Wrong project ID or missing API auth can update the wrong record or fail the PATCH; GET before and after reduces this risk.
- Docker value convention differs between the source plan's full package page and the user's raw GHCR candidate; inspecting linked peers first prevents a malformed 404 redirect.
- Replacing step 11 with ordinary subtasks drops the exact `(plan)` backlog count from two to one and fails `scripts/test-plan-links.js`; keeping one generated marker avoids a code change.
- Handoff validator rejects meta-phrasing; draft wording must avoid its exact patterns.
- Step 11 has no button verification; any rendering regression is deferred to step 12 by user decision.
- `.looparr/` holds logs, state, and a 215 KB tar; do not stage or commit it. No commit is requested for this plan-write step.
