# Looparr project links — implementation plan

Status: backlog — step 11.
Plan item: Link GitHub repo and Docker package in Looparr.

## Goal
Make GitHub and Docker buttons appear on the MetaDatarr project card in Looparr.

## Fields
- `githubRepoUrl` — normalized GitHub repo URL.
- `dockerRepoUrl` — normalized Docker package URL.

## Docker URL rule
For `ghcr.io/michaelpeele/metadatarr`, use `https://github.com/users/michaelpeele/packages/container/package/metadatarr`. Raw GHCR redirects to a malformed 404 URL.

## Acceptance criteria
- [x] Looparr project config has both URLs.
- [ ] GitHub button opens lowercase repo.
- [ ] Docker button opens container package page.
