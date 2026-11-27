# Plan write — release step 9: GitHub repo `metadatarr` and push `v1.0` (sprint:release)

Task: "(plan) [sprint:release] Create lowercase GitHub repo `metadatarr` and push `v1.0` — see [PLAN-github-remote.md](PLAN-github-remote.md)."

This is the Looparr PLAN WRITE step. It produces this document, concrete checklist tasks in `plan.md`, and a validated analysis-prompt handoff in `.looparr/next_prompt.txt`. Implementation happens in the next phase, in small verified chunks (9a, 9).

## Design

Decomposition follows the clarifying answers: task 9 splits into a prerequisite staging task (9a) and the remote task (9). Both run on the current branch before any push, then `main` is fast-forwarded and pushed.

### Answers applied

- Tooling: install `gh` via the documented package manager if absent, then `gh auth login` / check `gh auth status`. Fallback if `gh` cannot authenticate: create the repo manually on github.com and use an HTTPS remote with a fine-grained PAT (never commit the token).
- Repo: `https://github.com/michaelpeele/metadatarr`, lowercase, owned by `michaelpeele`, private-by-default unless the user says otherwise (decision left explicit in the handoff; `gh repo create --private` unless told otherwise).
- Branch topology: local `main` exists (at `56f2942`) and the sprint branch `sprint/release-prep-verify-production-assets` is ahead. After 9a commits, fast-forward `main` to the sprint branch tip, push `main`, tag `v1.0` on `main`, push the tag.
- Missing root docs: there is no root `README.md` or `LICENSE`. Add a minimal root `README.md` (project one-liner, quickstart pointing at `code/README.md`, license placeholder) in 9a so the GitHub page is not blank. LICENSE is deferred — no license file is invented without the user's choice.
- Staging scope (9a): everything currently untracked or modified except exclusions below — `.gitignore` (after adding `.looparr/` and `code/tailscale-data/`), `plan.md`, `code/README.md`, all `.project_documents/*`, `code/**` project files (app, frontend source, tests, Docker files, `.gitignore`, `.dockerignore`), `src/`, `scripts/`, `public/` (holds `favicon.svg` used by Looparr icon discovery, step 12).
- Exclusions (verify with `git status --porcelain --ignored` after the edit): `.looparr/` (215 KB tar + logs + state), `code/tailscale-data/` (runtime state incl. tailscaled logs and certs — treat as sensitive), `node_modules/`, `code/frontend/dist/`, `code/backend/venv/`, `data/`, `.env*`, `__pycache__/`, `*.log`, `screenshots/`, `.playwright-mcp/`. Root `public/` is kept (it is the icon Looparr discovers).
- Secret scan before each commit: `git diff --cached` plus `grep -rIiE '(api[_-]?key|secret|password|token)\s*[:=]'` over staged files; also scan `code/tailscale-data/` is *not* staged and no `.env` content leaked into example configs. TMDB key settings must remain masked/placeholder.
- `.gitignore` edit comes first, before any `git add .`-style staging (prefer explicit paths over `git add .`).

## File map

- Write: `.project_documents/PLAN-sprint-release-create-lowercase-github-repo-metadatarr-and-push-v1-0-see-plan-gi.md` — this document (only).
- Edit: `plan.md` — replace the `(plan)` release step-9 line with concrete `- [ ]` checklist tasks.
- Edit: `.project_documents/PROGRESS.md` — short session note for this plan-write step.
- Write then move: `.looparr/next_prompt.handoff.tmp` → `.looparr/next_prompt.txt` (overwrite).
- Read only: `PLAN-github-remote.md`, `PLAN-multiarch-docker.md`, `PLAN-looparr-links.md`, `PLAN-looparr-card-icon.md`, `PROGRESS.md`, `.gitignore`, `package.json`, `git status`/`git branch` output.

No code files change in this step. Later phases (9a/9) change `.gitignore`, `plan.md`, root `README.md` (new), `code/README.md` commit, and git metadata only.

## Ordered steps (this plan-write phase)

1. Write this plan document at the exact requested path.
2. Replace the `(plan) [sprint:release]` step-9 line in `plan.md` with the concrete checklist tasks (below).
3. Run `node scripts/test-plan-links.js` — all `.project_documents/` links in `plan.md` must resolve.
4. Draft the handoff to `.looparr/next_prompt.handoff.tmp` (create `.looparr/` if needed — it exists).
5. Validate: `node /app/scripts/validate-handoff.js .looparr/next_prompt.handoff.tmp` (exists in this environment; fallback is the project's own `scripts/validate-handoff.js`). Fix only reported phrasing and rerun until clean.
6. Move the clean draft: `mv .looparr/next_prompt.handoff.tmp .looparr/next_prompt.txt` (overwrite).
7. Append a short session note to `.project_documents/PROGRESS.md`.

## Generated checklist tasks for plan.md

The `(plan)` line is replaced by:

- `[ ]` [sprint:release] Stage outstanding working-tree changes (9a) — add `.looparr/` and `code/tailscale-data/` to `.gitignore`; verify exclusion list; add minimal root `README.md`; stage project files; scan staged diff for secrets; commit on the sprint branch.
- `[ ]` [sprint:release] Create GitHub repo `metadatarr` and push `v1.0` (9) — install/authenticate `gh` if needed; `gh repo create michaelpeele/metadatarr`; fast-forward `main`; push `main`; tag `v1.0`; push tag; verify `git remote -v`, `git log origin/main`, `git tag`.

Full checklist text is written into `plan.md` directly.

## Tests

- `node scripts/test-plan-links.js` after editing `plan.md` (link integrity).
- `node scripts/test-workflow.js` (workflow invariants; untouched but cheap).
- `node /app/scripts/validate-handoff.js .looparr/next_prompt.handoff.tmp` must print `Handoff clean` and exit 0 before the move.
- `npm test` unchanged by this phase (no code touched); the next phase runs it before committing (9a) and after any README addition.

## Acceptance criteria (for the implementation phase, restated)

- [ ] `.gitignore` lists `.looparr/` and `code/tailscale-data/`; `git status --porcelain --ignored` shows none of the exclusion list staged.
- [ ] `git diff --cached` contains no secrets, tokens, passwords, API keys, or credentials; no `.looparr/` or tailscale content.
- [ ] `git remote -v` shows `origin → https://github.com/michaelpeele/metadatarr` (lowercase).
- [ ] `git log origin/main` includes all local commits; `git tag` shows `v1.0` and `git ls-remote --tags origin` shows it pushed.
- [ ] `node scripts/test-plan-links.js` and `npm test` pass before each commit.

## Risks

- `.looparr/` is untracked and un-ignored: staging it would publish a 215 KB tar plus engine logs and resume state. Mitigated by the `.gitignore` edit-first rule and explicit-path staging.
- `code/tailscale-data/` contains tailscaled logs and cert material; committing it would leak host network state. Added to `.gitignore` in 9a.
- Untracked docs and code: most of the repo (all of `code/backend/app`, frontend source, tests, `.project_documents/`) is still untracked; a push without 9a would publish an empty-ish repo that diverges from local state.
- `gh` auth may be absent; install + `gh auth login` is in scope, with manual-repo fallback.
- Pushing `v1.0` is effectively public-facing state; repo visibility (private vs public) must match the user's intent — default private, flag in handoff.
- Root `README.md` absent: the GitHub landing page would be blank; a minimal README is added in 9a rather than inventing a LICENSE.
- Validator phrasing false positives: handoff avoids the `isMetaPromptHandoff` patterns (no "do not implement", "prompt only", "implementation prompt" phrasing).
