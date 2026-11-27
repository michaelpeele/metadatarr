# Plan write — release step 9a+9: stage changes, create `metadatarr`, push `v1.0`

Task: "(plan) [sprint:release] Stage outstanding changes (9a), create lowercase GitHub repo `metadatarr`, push `main` and `v1.0` (9)."

Looparr PLAN WRITE step. Produces this document, concrete checklist tasks in `plan.md`, and a validated analysis-prompt handoff in `.looparr/next_prompt.txt`. Implementation runs in the next phase as two small chunks: 9a (stage + commit) then 9 (remote + tag).

## Design

### Answers applied

- Repo visibility: **public** — `gh repo create michaelpeele/metadatarr --public` (or the manual equivalent when creating on github.com).
- LICENSE: sibling repos `AskLibre` and `looparr` declare `"license": "MIT"` in `package.json` and ship no `LICENSE` file. Decision: add a root `LICENSE` with the standard MIT text, copyright `Michael Peele`, year 2026, and set `"license": "MIT"` in root `package.json` for consistency.
- Branch topology: local `main` exists; sprint branch `sprint/release-prep-verify-production-assets` is ahead. 9a commits on the sprint branch, then `main` is fast-forwarded to its tip, `main` is pushed, `v1.0` is tagged on `main`, and the tag is pushed.
- Tooling: install `gh` via the documented package manager if absent; authenticate with `gh auth login` / verify `gh auth status`. Fallback: create the repo manually on github.com and add an HTTPS remote with a fine-grained PAT (never commit the token).

### Task 9a — stage outstanding working-tree changes

1. Edit `.gitignore` first: add `.looparr/` and `code/tailscale-data/`.
2. Verify exclusions with `git status --porcelain --ignored`: `node_modules/`, `code/frontend/dist/`, `code/backend/venv/`, `data/`, `.env*`, `__pycache__/`, `*.log`, `screenshots/`, `.playwright-mcp/` stay excluded.
3. Add minimal root `README.md` (one-liner overview, quickstart pointing at `code/README.md`).
4. Add root `LICENSE` (MIT, Michael Peele, 2026); set `"license": "MIT"` in root `package.json`.
5. Stage explicit paths only (never `git add .`): `.gitignore`, `README.md`, `LICENSE`, `package.json`, `plan.md`, `.project_documents/*`, `code/**` project files (app, frontend source, tests, Docker files, `.dockerignore`), `src/`, `scripts/`, `public/`.
6. Secret scan: `git diff --cached` plus `grep -rIiE '(api[_-]?key|secret|password|token)\s*[:=]'` over staged files; confirm no `.looparr/` or tailscale content and no `.env` values.
7. Run `node scripts/test-plan-links.js` and `npm test`; commit on `sprint/release-prep-verify-production-assets`.

### Task 9 — GitHub repo and `v1.0`

1. Install/authenticate `gh` if needed (fallback: manual repo + PAT remote).
2. `gh repo create michaelpeele/metadatarr --public --source . --remote origin` (or create on github.com, then `git remote add origin https://github.com/michaelpeele/metadatarr`).
3. Fast-forward local `main` to the sprint branch tip; push `main`.
4. Tag `v1.0` on `main`; push the tag.
5. Verify: `git remote -v`, `git log origin/main`, `git tag`, `git ls-remote --tags origin`.
6. Record remote URL and tag in `.project_documents/PROGRESS.md` and the handoff.

## File map

- Write: `.project_documents/PLAN-sprint-release-stage-outstanding-changes-9a-create-lowercase-github-repo-metadat.md` — this document (only).
- Edit: `plan.md` — replace the `(plan)` release line with concrete `- [ ]` tasks for 9a and 9; update the repo-visibility and license sub-bullets.
- Edit: `scripts/test-plan-links.js` — backlog `(plan)` count 4→3 and repo-mention regex updated for the replaced line (plan-integrity test, not application code).
- Write then move: `.looparr/next_prompt.handoff.tmp` → `.looparr/next_prompt.txt` (overwrite).
- Edit: `.project_documents/PROGRESS.md` — short session note.
- Implementation phase (next): `.gitignore`, root `README.md` (new), root `LICENSE` (new), `package.json`, `plan.md`, `.project_documents/*`, `code/**` project files, `src/`, `scripts/`, `public/`, plus git metadata (remote, tag). No application code changes.

## Ordered steps (this plan-write phase)

1. Write this plan document at the exact requested path.
2. Replace the `(plan) [sprint:release]` line in `plan.md` with the concrete checklist tasks; align sub-bullets with the public-repo and MIT-license answers.
3. Run `node scripts/test-plan-links.js` — all `.project_documents/` links in `plan.md` must resolve.
4. Draft the handoff to `.looparr/next_prompt.handoff.tmp`.
5. Validate: `node /app/scripts/validate-handoff.js .looparr/next_prompt.handoff.tmp`; fix only reported phrasing and rerun until clean.
6. Move the clean draft: `mv .looparr/next_prompt.handoff.tmp .looparr/next_prompt.txt`.
7. Append a short session note to `.project_documents/PROGRESS.md`.

## Tests

- `node scripts/test-plan-links.js` after editing `plan.md`.
- `node /app/scripts/validate-handoff.js .looparr/next_prompt.handoff.tmp` prints `Handoff clean`, exit 0, before the move.
- `npm test` is unchanged by this phase (no code touched); the implementation phase runs it before the 9a commit.

## Acceptance criteria (implementation phase)

- [ ] `.gitignore` lists `.looparr/` and `code/tailscale-data/`; `git status --porcelain --ignored` shows none of the exclusion list staged.
- [ ] Root `README.md` and MIT `LICENSE` exist; root `package.json` declares `"license": "MIT"`.
- [ ] `git diff --cached` contains no secrets, tokens, passwords, API keys, or credentials; no `.looparr/` or tailscale content.
- [ ] `git remote -v` shows `origin → https://github.com/michaelpeele/metadatarr` (lowercase, public).
- [ ] `git log origin/main` includes all local commits; `git tag` shows `v1.0` and `git ls-remote --tags origin` shows it pushed.
- [ ] `node scripts/test-plan-links.js` and `npm test` pass before the commit.

## Risks

- `.looparr/` is untracked and un-ignored: staging it would publish a 215 KB tar plus engine logs and resume state. Mitigated by the `.gitignore`-first rule and explicit-path staging.
- `code/tailscale-data/` contains tailscaled logs and cert material; committing it would leak host network state. Added to `.gitignore` in 9a.
- Most of `code/` and `.project_documents/` is untracked; pushing without 9a would publish a repo that diverges from local state.
- `gh` may be missing or unauthenticated; install + login is in scope, with a manual-repo fallback.
- Public visibility is irreversible in practice once pushed; the user chose public, so the handoff restates it explicitly.
- Handoff validator false positives: the handoff avoids the `isMetaPromptHandoff` patterns (no "do not implement", "prompt only", "detailed implementation prompt" phrasing).