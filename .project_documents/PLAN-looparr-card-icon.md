# Looparr card icon — implementation plan

Status: backlog — step 12.
Plan item: Verify Looparr card icon and both buttons.

## Goal
Confirm Looparr discovers the MetaDatarr icon and shows both release buttons.

## Icon discovery facts
- Looparr scans `public/favicon.svg` first.
- MetaDatarr ships `code/frontend/public/favicon.svg`.
- `index.html` links `/favicon.svg`.

## Acceptance criteria
- [ ] MetaDatarr card shows film-frame note icon.
- [ ] GitHub button works.
- [ ] Docker button works.
- [ ] Card icon survives frontend rebuild and promotion.
