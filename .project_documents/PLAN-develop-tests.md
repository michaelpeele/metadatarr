# Develop tests — implementation plan

Status: planned.
Plan item: Build standing test suite.
Directive: [PROMPT-develop-tests.md](PROMPT-develop-tests.md).

## Goal
Create a Looparr-style test harness for MetaDatarr with one focused script per concern and one root `npm test` chain.

## Current verified state
- `code/frontend/package.json` has only `dev`, `build`, `preview`.
- No root `package.json`, no `scripts/`, no backend tests, no frontend tests outside `node_modules`.
- Looparr uses `scripts/test-*.js` and chains them in `npm test`.

## File map
- `package.json` — root test runner scripts.
- `scripts/test-*.js` — focused Node tests.
- `code/backend/tests/test_*.py` — focused backend tests.

## Initial focused suites
1. `test-plan-links.js` — root plan pointers resolve.
2. `test-icon.js` — favicon exists and `index.html` points to it.
3. `test-api-prefix.js` — nginx `/api` rewrite.
4. `test-settings-contract.js` — frontend uses `PATCH`.
5. `test-key-flows.js` — Generate, Rotate, Revoke, validate, 401 clear.
6. `test-poster-grid.js` — filters, unmatch, error/retry.
7. `test-ui-descriptions.js` — MetaDatarr/TMDB labels.
8. `test-production-gate.js` — plan gate present.
9. Backend pytest: health, auth status, settings mask, source CRUD, match CRUD.

## Ordered steps
1. Add root `package.json`.
2. Add focused scripts.
3. Register each in `test` and `test:<concern>`.
4. Add backend pytest tests.
5. Run focused tests.
6. Run full `npm test`.

## Acceptance criteria
- [ ] `npm test` passes.
- [ ] Each focused test has a `test:<concern>` script.
- [ ] Tests do not write to production.
- [ ] README or directive documents how to add a new test.
