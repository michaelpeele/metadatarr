# Frontend API smoke — implementation plan

Status: planned.
Plan item: Verify frontend against fixed API.

## Goal
Confirm current frontend source works against the alpha backend contract.

## Current verified state
- `PosterGrid.jsx` uses `getSourceItems`, `deleteMatch`, `unmatchByFolder`, filters, counts, and inline errors.
- `MatchesPage.jsx` has All/Matched/Unmatched filter.
- `SettingsPage.jsx` has Generate, Rotate, Revoke, and MetaDatarr/TMDB labels.
- `ApiKeySetup.jsx` validates keys before accepting them.

## Scope
- Verify auth status call.
- Verify 401 clears key and returns to setup.
- Verify source item load with filters.
- Verify match and unmatch calls.
- Verify settings save method after contract fix.

## Out of scope
- Visual redesign.
- New UI features.

## Tests
- `scripts/test-key-flows.js`
- `scripts/test-poster-grid.js`
- `scripts/test-ui-descriptions.js`
- Frontend build: `cd code/frontend && npm run build`.

## Acceptance criteria
- [ ] Frontend build succeeds.
- [ ] Every source API helper maps to an implemented backend route.
- [ ] UI labels identify MetaDatarr or TMDB.
- [ ] No stale alert-based empty-state behavior remains.
