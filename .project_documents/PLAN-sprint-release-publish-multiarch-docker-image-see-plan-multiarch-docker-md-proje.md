# Plan write — release step 10: publish multiarch Docker image (sprint:release)

Task: "(plan) [sprint:release] Publish multiarch Docker image — see [PLAN-multiarch-docker.md](PLAN-multiarch-docker.md)."

This is the Looparr PLAN WRITE step. It produces this document, concrete checklist tasks in `plan.md`, and a validated analysis-prompt handoff in `.looparr/next_prompt.txt`. Implementation happens in the next phase.

## Design

Copy Looparr's multiarch publish workflow and adapt it for `metadatarr`, then publish the image now (not just add the workflow): the remaining backlog after this step is only linking/verification tasks (steps 11-12), and `v1.0` is already tagged and pushed to `origin` by step 9, so the image must exist for step 11 to link the package.

### Answers applied

1. **Workflow source:** `~/ai-project/looparr/.github/workflows/docker-publish.yml` (verified present). Port it; do not invent from the plan stub alone.
2. **Publish now:** yes. `v1.0` already exists on `origin`, so the workflow is added first, then the image is published for `v1.0` via `workflow_dispatch` with tag input `v1.0` (avoids force-retagging the pushed tag). The trigger is only on `v*` tags and manual dispatch, so without a dispatch the pushed `v1.0` never builds.
3. **`workflow_dispatch` tag:** input tag (required input, default `v1.0`), matching Looparr's `inputs.tag` → `type=raw,value=${{ inputs.tag || github.ref_name }}`. No commit-SHA tag.
4. **`v*` build tags:** exact `v*` tag + `latest` only. No semver aliases (`1.0`, `1`), no SHA tags — the Looparr workflow's `type=ref,event=tag` + raw `latest` already produces exactly this.
5. **Package visibility:** public. A `GITHUB_TOKEN`-pushed GHCR package lands private by default; flip it to public after the first successful push (`gh` API or package settings) and verify anonymous pull access.
6. **Root `README.md`:** add all three — workflow status badge, `docker pull ghcr.io/michaelpeele/metadatarr:v1.0` (or `:latest`) command, and package link `https://github.com/michaelpeele/metadatarr/pkgs/container/metadatarr`.
7. **`code/Dockerfile` changes:** allowed if needed. Bases (`node:20-alpine`, `python:3.11-slim`, nginx) are multiarch, so arm64 should build natively; only touch the Dockerfile if the arm64 build fails, and record what changed.

### Adaptations from the Looparr workflow

- Image: `ghcr.io/${{ github.repository }}` → `ghcr.io/michaelpeele/metadatarr` (repo is lowercase, so the expression is safe as-is).
- Labels: `org.opencontainers.image.title=MetaDatarr`, description "Centralized TMDB metadata cache for the *arr ecosystem", `source` pointing at `https://github.com/michaelpeele/metadatarr`.
- Dispatch input default: `v1.0` (Looparr uses `v1.1`).
- Keep: `permissions: contents: read, packages: write`, concurrency group, per-arch jobs on `ubuntu-latest` / `ubuntu-24.04-arm`, push-by-digest + artifact handoff, `merge` job with `docker buildx imagetools create`, and the final inspect step grepping for both `linux/amd64` and `linux/arm64`.
- Context: repo root must build the image — `code/Dockerfile` lives in `code/`, so set `context: code` (or `file: code/Dockerfile` with `context: code`) in all three build steps. This is the main structural difference from Looparr (whose Dockerfile is at root).
- Cache scopes: `type=gha,scope=linux-amd64` / `linux-arm64` as in Looparr.

## File map

- Write: `.project_documents/PLAN-sprint-release-publish-multiarch-docker-image-see-plan-multiarch-docker-md-proje.md` — this document (only).
- Edit: `plan.md` — replace the `(plan)` step-10 line with concrete `- [ ]` checklist tasks.
- Edit: `.project_documents/PROGRESS.md` — short session note for this plan-write step.
- Write then move: `.looparr/next_prompt.handoff.tmp` → `.looparr/next_prompt.txt` (overwrite).
- Read only: `PLAN-multiarch-docker.md`, `~/ai-project/looparr/.github/workflows/docker-publish.yml`, `code/Dockerfile`, root `README.md`, `code/README.md`, `git tag` / `git ls-remote --tags origin` output.

Implementation phase (next session) will create `.github/workflows/docker-publish.yml`, edit root `README.md`, and — only if the arm64 build fails — `code/Dockerfile`.

## Ordered steps (implementation phase)

1. Create `.github/workflows/docker-publish.yml` from the Looparr workflow with the adaptations above (title/description labels, dispatch default `v1.0`, `context: code`).
2. Validate workflow YAML parses (`node -e "js-yaml load"` or `python3 -c yaml.safe_load`) and run `node scripts/test-plan-links.js` + `npm test` unchanged.
3. Commit the workflow on a sprint branch; fast-forward/push to `main` (or push directly to `main` if working on it, consistent with step 9's flow).
4. Trigger the publish: `gh workflow run docker-publish.yml -f tag=v1.0` (install/authenticate `gh` if needed, per step 9's precedent).
5. Watch the run (`gh run watch`); on failure, diagnose (arm64 is the likely failure point), apply fixes (Dockerfile changes allowed per answer 7), re-run until green.
6. Verify the manifest: `docker buildx imagetools inspect ghcr.io/michaelpeele/metadatarr:v1.0` lists `linux/amd64` and `linux/arm64`; also check `latest` and the run's inspect step.
7. Make the GHCR package public (`gh api` package visibility update or Settings → Packages → change visibility) and confirm an anonymous `docker pull` works.
8. Update root `README.md`: status badge for the workflow, pull command, package link.
9. Commit README changes; record evidence in `.project_documents/PROGRESS.md`.

## Generated checklist tasks for plan.md

The `(plan)` line is replaced by:

- `[ ]` [sprint:release] Add `.github/workflows/docker-publish.yml` ported from `~/ai-project/looparr` — `ghcr.io/michaelpeele/metadatarr`, `linux/amd64` (ubuntu-latest) + `linux/arm64` (ubuntu-24.04-arm), triggers `v*` + `workflow_dispatch` (input tag, default `v1.0`), tags = ref tag + `latest` only, MetaDatarr labels, `context: code`, digest merge job with imagetools inspect.
- `[ ]` [sprint:release] Commit and push the workflow, then publish `v1.0` via `gh workflow run docker-publish.yml -f tag=v1.0`; watch to green (Dockerfile changes allowed if arm64 fails).
- `[ ]` [sprint:release] Verify `docker buildx imagetools inspect ghcr.io/michaelpeele/metadatarr:v1.0` lists both platforms and `latest` exists.
- `[ ]` [sprint:release] Make the GHCR package public and confirm anonymous pull.
- `[ ]` [sprint:release] Add workflow badge, pull command, and package link to root `README.md`; commit and record evidence in PROGRESS.md.

## Tests

- YAML parse check on the new workflow before committing.
- `node scripts/test-plan-links.js` after `plan.md` edits (link integrity; the new plan doc must be linked from `plan.md`).
- `npm test` before each commit (unchanged suite; workflow/README edits should not affect it).
- `gh run watch` to green is the publish gate; the workflow's own imagetools inspect step greps both platforms.
- `docker buildx imagetools inspect` from the local machine as an independent confirmation.

## Acceptance criteria

- [ ] `.github/workflows/docker-publish.yml` exists, YAML-valid, triggers on `v*` and `workflow_dispatch`, builds both platforms on native runners.
- [ ] `ghcr.io/michaelpeele/metadatarr:v1.0` and `:latest` exist; the manifest list contains `linux/amd64` and `linux/arm64`.
- [ ] No semver-alias or SHA tags beyond the exact ref tag and `latest`.
- [ ] GHCR package is public; anonymous pull verified.
- [ ] Root `README.md` shows the badge, pull command, and package link.
- [ ] Evidence recorded in `.project_documents/PROGRESS.md`.

## Risks

- **Context path mismatch:** the Dockerfile is at `code/Dockerfile`, not repo root; every build step must use `context: code` or the workflow fails on the first run. Highest-likelihood failure; called out in the checklist.
- **arm64 build failure:** npm ci / pip installs on arm may surface arch-specific deps; Dockerfile edits are pre-authorized (answer 7) but must be recorded.
- **Existing `v1.0` tag does not trigger the workflow:** tags pushed before the workflow existed never fire it; hence the explicit `workflow_dispatch` with `tag=v1.0` rather than re-tagging (force-pushing an existing release tag is avoided).
- **Package visibility:** GITHUB_TOKEN pushes create private packages by default; the public flip is a manual post-publish step and must be verified anonymously, not assumed.
- **`latest` on dispatch:** the Looparr tag logic marks `latest` on dispatch too; a manual run repoints `latest` — acceptable, but dispatch runs should use real release tags.
- **`gh` auth:** may need install/login again in the new session; fallback is the GitHub web UI for dispatch and visibility.
- **Validator phrasing false positives:** handoff avoids meta-prompt phrasing patterns.

## Handoff

The next phase is a single implementation sprint: port the workflow, publish `v1.0`, flip package visibility, update README. The validated prompt is in `.looparr/next_prompt.txt`.
