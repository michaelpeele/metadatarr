# Plan write — handoff and scoped file list (sprint:release-prep)

Task: "(plan) [sprint:release-prep] Write handoff and scoped file list."

## Design

Looparr plan-write step, executed in the MetaDatarr project directory. Deliverables:

1. `.project_documents/PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md` (this file) — the mapped plan.
2. `plan.md` — the `(plan)` release-prep line is replaced by concrete generated checklist tasks that carry out this plan.
3. `.looparr/next_prompt.txt` — overwritten with a concise analysis prompt for the next phase, scoped to the remaining work. Drafted first to `.looparr/next_prompt.handoff.tmp` and validated with `node /app/scripts/validate-handoff.js` (same `isMetaPromptHandoff` rules as the engine) before the move.

### Answers applied

- Handoff target: overwrite `.looparr/next_prompt.txt` only (looparr practice; no separate `.project_documents/` handoff file).
- Scope: remaining unchecked plan work = the release backlog (plan.md steps 9-12), decomposed into small tasks. Next phase starts with the first small task: commit outstanding working-tree changes, then create the GitHub repo and push `v1.0`.
- File list: both expected-to-change and read-only context files, grouped per backlog task.
- Handoff content: looparr practice — restate the next task, name the likely files, list risks, verification steps, and commit scope. Plain analysis prompt, no meta-instructions (the validator rejects phrasing such as "do not implement", "prompt only", "implementation prompt").

### Scoped file list — release backlog, small task sizing

Backlog order (after the release-prep sprint): (9) GitHub repo + `v1.0` push, (10) multiarch Docker image, (11) Looparr project links, (12) Looparr card icon and buttons. Source plans: `PLAN-github-remote.md`, `PLAN-multiarch-docker.md`, `PLAN-looparr-links.md`, `PLAN-looparr-card-icon.md`.

Small task 9a — stage outstanding working-tree changes (prerequisite for any push):
- Expected change: `.gitignore` (add `.looparr/`, `code/backend/venv/` already present), `code/README.md` (commit pending contract fix), `plan.md`, `.project_documents/*` (add), `package.json`, `src/`, `scripts/` if untracked.
- Context: `.project_documents/PROGRESS.md` (evidence), `git status`.
- Exclusions: `.looparr/` (contains a 215 KB tar + logs), `node_modules/`, `code/frontend/dist/`, `code/backend/venv/`, `data/`, `.env*` — none may reach a commit.

Small task 9 — GitHub repo `metadatarr` and push `v1.0` (PLAN-github-remote.md):
- Expected change: git metadata only — remote `origin` (`https://github.com/michaelpeele/metadatarr`), tag `v1.0` on `main`. No tracked file content changes expected.
- Context: `README.md`, `LICENSE` (add if absent), `package.json` (repo URL field).

Small task 10 — multiarch Docker publish (PLAN-multiarch-docker.md):
- Expected change: `.github/workflows/docker-publish.yml` (new), possibly `code/Dockerfile` tweaks, root `README.md` (image badge/usage).
- Context: `code/DOCKER.md`, `code/docker-compose.yml`, Looparr's own `.github/workflows/docker-publish.yml` as the workflow template, `PLAN-multiarch-docker.md`.

Small task 11 — Looparr project links (PLAN-looparr-links.md):
- Expected change: Looparr project configuration (`githubRepoUrl`, `dockerRepoUrl`) — lives in the Looparr instance's project config, outside this repository.
- Context: `PLAN-looparr-links.md` (Docker URL rule: `https://github.com/users/michaelpeele/packages/container/package/metadatarr`).

Small task 12 — Looparr card icon and buttons (PLAN-looparr-card-icon.md):
- Expected change: none expected (verification only); if the icon is not discovered, `code/frontend/index.html` favicon link is the likely fix.
- Context: `code/frontend/public/favicon.svg`, `code/frontend/index.html`, `PLAN-looparr-card-icon.md`.

## File map (this plan write step)

- Write: `.project_documents/PLAN-sprint-release-prep-write-handoff-and-scoped-file-list.md` — this document.
- Write: `.looparr/next_prompt.handoff.tmp` then move to `.looparr/next_prompt.txt` (overwrite).
- Edit: `plan.md` — replace the `(plan)` release-prep line with generated checklist tasks.
- Edit: `.project_documents/PROGRESS.md` — short session note for this plan-write step.
- Read only: `scripts/validate-handoff.js`, `src/engine.js`, backlog plan docs, `PROGRESS.md`.

## Ordered steps

1. Write this plan document.
2. Draft the analysis-prompt handoff to `.looparr/next_prompt.handoff.tmp` (create `.looparr/` if needed).
3. Provision the validator path if `/app/scripts/validate-handoff.js` is absent (the project copy lives at `scripts/validate-handoff.js` and resolves `../src/engine.js`; symlink `/app/scripts` and `/app/src` to the project dirs).
4. Run `node /app/scripts/validate-handoff.js .looparr/next_prompt.handoff.tmp`; if it reports phrasing, correct only that phrasing in the draft and rerun until clean.
5. Move the clean draft to `.looparr/next_prompt.txt`, overwriting it.
6. Replace the `(plan)` release-prep line in `plan.md` with the concrete checklist tasks, ticked as completed by this step.
7. Record a short session note in `.project_documents/PROGRESS.md`.

## Tests

- `node /app/scripts/validate-handoff.js .looparr/next_prompt.handoff.tmp` must print `Handoff clean` and exit 0 before the move.
- `node scripts/test-plan-links.js` (existing suite) still passes after `plan.md` edits — every linked `.project_documents/` target exists.
- `node scripts/test-workflow.js` still passes (plan/workflow invariants).
- Optional full regression: `npm test` unchanged by this step (no code touched); run if in doubt.

## Acceptance criteria

- [x] Plan document exists at the exact requested path with design, file map, ordered steps, tests, acceptance criteria, risks.
- [x] `plan.md` no longer has an unchecked `(plan)` line for the release-prep sprint; concrete `- [ ]` checklist tasks replaced it.
- [x] Handoff drafted to `.looparr/next_prompt.handoff.tmp`, validated clean, moved to `.looparr/next_prompt.txt`.
- [x] Handoff restates the next task, names likely files, lists risks, verification steps, and commit scope.
- [x] No code files changed.

## Risks

- Validator path: `/app/scripts/validate-handoff.js` does not exist in this environment; the documented fallback is the project's own `scripts/validate-handoff.js`. Provisioning `/app` via symlinks keeps the requested command working without touching project files.
- Poisoned-phrasing false positives: the handoff must avoid validator patterns ("do not implement", "prompt only", "implementation prompt"). Draft wording checked against `src/engine.js` patterns before validation.
- `.looparr/` is not gitignored here and holds `metadatarr-dist.tar` (215 KB) plus logs and state; committing or pushing it would leak junk into the release repo. Task 9a adds it to `.gitignore` before any push.
- Untracked release docs: most `.project_documents/` files are untracked; the v1.0 push must include them or the published repo will not match local state.
- `gh` CLI and GitHub credentials may be missing in later sessions; the note to install missing CLI tools applies to task 9.
- Handoff recovery: `.looparr/handoff_task.txt` stamps the previous task; leaving it stale is harmless here (next phase is seeded by `next_prompt.txt`), but it must not be edited.
