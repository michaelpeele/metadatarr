# Multiarch Docker publish — implementation plan

Status: backlog — step 10.
Plan item: Publish multiarch Docker image.

## Goal
Copy Looparr's multiarch workflow for `metadatarr`.

## Design
- Workflow: `.github/workflows/docker-publish.yml`.
- Image: `ghcr.io/michaelpeele/metadatarr`.
- Platforms: `linux/amd64`, `linux/arm64`.
- Builders: `ubuntu-latest` for amd64, `ubuntu-24.04-arm` for arm64.
- Triggers: `v*` tags and manual `workflow_dispatch`.
- Tag `latest` on `v*` builds.
- Final check: `docker buildx imagetools inspect`.

## Acceptance criteria
- [ ] Manifest lists both platforms.
- [ ] GHCR package exists.
- [ ] Package linked from GitHub repo.
