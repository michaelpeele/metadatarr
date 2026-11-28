# Request logging for stats — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for request logging for stats.

## Goal
Add explicit, linked plan coverage for request logging for stats (sprint:roadmap-reconciliation). This is a documentation-only change: create this plan document and connect it to the roadmap item in `plan.md`. No middleware, models, endpoints, or any runtime code is added in this step. The current code has NO request/access logging middleware yet: `code/backend/app/main.py` imports `logging` only for API-key seeding in `seed_initial_api_key` and the `lifespan` startup message. The plan describes the gap and the intended design; it must not claim the feature is implemented.

## Requirements
- A request/access logging middleware (e.g. `RequestLogMiddleware`) inserted in `code/backend/app/main.py` alongside the existing `CORSMiddleware` via `app.add_middleware(...)`, capturing method, path, status code, latency, and client identifier per request.
- A persisted `RequestLog` model registered in `code/backend/app/models/__init__.py` (fields such as id, method, path, status_code, latency_ms, api_key_id, created_at) so stats can be aggregated.
- A stats read path consistent with the existing cache-stats style in `code/backend/app/api/v1/settings.py` (e.g. a `GET` stats endpoint returning counts), reusing `CacheService` aggregation patterns from `code/backend/app/services/metadata.py`.
- Note the dependency on the still-unchecked `Add request log retention / rotation` roadmap item for long-term storage.

## File map
- `code/backend/app/main.py` — middleware insertion point (`app.add_middleware(...)` next to `CORSMiddleware`).
- `code/backend/app/models/__init__.py` — `RequestLog` model registration.
- `code/backend/app/services/metadata.py` — stats aggregation patterns (`CacheService`).
- `code/backend/app/api/v1/settings.py` — endpoint style for the stats read path.
- `code/backend/tests/` — pytest patterns for future coverage.

## Acceptance criteria
- [ ] A request/access logging middleware records each request (method, path, status code, latency, client identifier).
- [ ] A `RequestLog` row is persisted for each request via the model registered in `code/backend/app/models/__init__.py`.
- [ ] A stats endpoint aggregates counts from `RequestLog` rows, consistent with the existing cache-stats style.
- [ ] Retention/rotation is deferred to its own roadmap item (no retention logic in this item).

## Risks
- Scope: documentation only — no runtime code is added in this step.
- Accuracy: the feature is not yet implemented; the plan must describe the gap and the intended design, not claim completion.
- Link integrity: create this doc before linking it from `plan.md` so `scripts/test-plan-links.js` resolves the target.
- Naming drift: keep the uppercase `PLAN-*.md` naming convention.
- Working-tree hygiene: stage only the two intended paths.