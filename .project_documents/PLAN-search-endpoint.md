# Metadata search endpoint — implementation plan

Status: delivered — single-provider search plus multi-provider fan-out.
Plan item: Add explicit plan coverage for search endpoint (`GET /v1/search`).

## Goal
Document the metadata and match search endpoints. The plan item label `GET /v1/search` refers to the metadata route, whose actual path is `GET /v1/metadata/search` because the metadata router is mounted under the `/metadata` prefix within `API_V1_STR = "/v1"`.

## Requirements
- Routes: `GET /v1/metadata/search` and `GET /v1/matches/search` (router prefixes `/metadata` and `/matches` under `API_V1_STR = "/v1"`, mounted in `code/backend/app/api/v1/__init__.py` and `code/backend/app/main.py`).
- Query parameters: `q` (required, `min_length=1`), `media_type` (required, regex `^(movie|tv)$`), `year` (optional, `ge=1900`, `le=2100`), `page` (metadata only, default 1, `ge=1`), and `provider` (default `tmdb`, regex `^(tmdb|tvdb|omdb|anilist|all)$`).
- Single-provider mode uses the existing handler path. Missing provider keys still raise 503, and `httpx.HTTPStatusError` still surfaces the upstream status code with detail `<PROVIDER> search failed`.
- `TMDBProvider.search` in `code/backend/app/services/providers/tmdb.py` requests TMDB `/search/{media_type}` with `language=en-US` and `page=1`. The endpoint's `page` argument is validated and echoed but is not forwarded upstream. When `year` is set, it is sent as `year` for movies or `first_air_date_year` for TV.
- `provider=all` loads enabled providers from the `provider_enabled` Setting row via `load_enabled_providers` in `code/backend/app/services/providers/registry.py`. Parsing follows fixed order `tmdb,tvdb,omdb,anilist`; a missing or empty stored value falls back to the config default so settings never disable every provider.
- `search_all_providers` in `code/backend/app/services/search.py` calls `search` exactly once per enabled provider with `asyncio.gather(..., return_exceptions=True)`. Each provider exception is isolated; one failed provider does not fail the fan-out.
- Fan-out results are normalized to the existing TMDB-shaped `MatchCandidate` fields, deduped on `(provider, id)`, and returned in fixed provider order followed by each provider's original result order. An empty enabled set returns an empty candidate list.
- Response models remain `MediaSearchResult` for metadata search (`candidates`, `total_results`, `page`) and `SearchMatchesResponse` for match search (`candidates`, `total_results`).
- Neither search handler consults `CacheService`; caching is not attributed to these endpoints.

## File map
- `code/backend/app/api/v1/metadata.py` — `search_media` handler, `MatchCandidate`, `MediaSearchResult`, provider dependencies.
- `code/backend/app/api/v1/matches.py` — `search_match_candidates` handler, `MatchCandidate`, `SearchMatchesResponse`.
- `code/backend/app/services/providers/registry.py` — enabled-provider parsing and database loading.
- `code/backend/app/services/providers/*.py` — provider adapters (`tmdb`, `tvdb`, `omdb`, `anilist`).
- `code/backend/app/services/search.py` — fan-out, normalization, exception isolation, dedupe, and ordering.
- `code/backend/app/api/v1/settings.py` — `enabled_providers` read and `provider_enabled` persistence.
- `code/backend/tests/test_runtime_metadata.py` and `code/backend/tests/test_runtime_matches.py` — single-provider and `provider=all` behavior.

## Acceptance criteria
- [x] Routes are `GET /v1/metadata/search` and `GET /v1/matches/search`.
- [x] Query parameters are `q`, `media_type`, `year`, `page` where applicable, and `provider` with default `tmdb` and `all` support.
- [x] Single-provider mode calls the selected provider once and preserves 503 and `HTTPStatusError` behavior.
- [x] `provider=all` resolves enabled providers from the `provider_enabled` Setting row with the config default fallback.
- [x] Fan-out calls each enabled provider once, isolates provider exceptions, normalizes candidates, dedupes on `(provider, id)`, and preserves fixed provider order.
- [x] An empty enabled set returns an empty candidate list rather than an error.
- [x] Response models remain `MediaSearchResult` and `SearchMatchesResponse`.
- [x] The search handlers do not consult `CacheService`; caching is not attributed to these endpoints.
