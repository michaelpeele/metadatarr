# Metadata search endpoint — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for search endpoint (`GET /v1/search`).

## Goal
Capture the metadata search endpoint as an explicit, linked plan. This is a documentation-only change: no source or runtime code is modified. The endpoint exposes a TMDB-backed search for movies and TV shows. The plan item label `GET /v1/search` refers to this route, whose actual path is `GET /v1/metadata/search` because the metadata router is mounted under the `/metadata` prefix within `API_V1_STR = "/v1"`.

## Requirements
- Route: `GET /v1/metadata/search` (metadata router prefix `/metadata` under `API_V1_STR = "/v1"` in `code/backend/app/core/config.py`, mounted in `code/backend/app/api/v1/__init__.py` and `code/backend/app/main.py`).
- Query parameters: `q` (required, `min_length=1`), `media_type` (required, regex `^(movie|tv)$`), `year` (optional, `ge=1900`, `le=2100`), `page` (default 1, `ge=1`).
- Handler `search_media` in `code/backend/app/api/v1/metadata.py` calls `TMDBProvider.search(q, media_type, year)` via `get_tmdb_provider`.
- `TMDBProvider.search` in `code/backend/app/services/metadata.py` requests TMDB `/search/{media_type}` with `language=en-US` and `page=1`; the `page` argument is validated and echoed but is not forwarded upstream (upstream `page` is hardcoded to 1). When `year` is set it is sent as `year` for movies or `first_air_date_year` for TV.
- Response model `MediaSearchResult`: `candidates` (list of `MatchCandidate`), `total_results` (count of returned candidates), `page` (echoed request page).
- `MatchCandidate` fields: `tmdb_id`, `title`, `original_title`, `release_date`, `first_air_date`, `overview`, `poster_path`, `backdrop_path`, `vote_average`, `vote_count`, `media_type`, `genre_ids`.
- Error behavior: `httpx.HTTPStatusError` surfaces the upstream status code with detail `TMDB search failed`; a missing provider key raises 503 `TMDB API key not configured` (from `get_tmdb_provider`).
- The search handler does not consult `CacheService`; caching is not attributed to this endpoint.

## File map
- `code/backend/app/api/v1/metadata.py` — `search_media` handler, `MatchCandidate`, `MediaSearchResult`, `get_tmdb_provider`.
- `code/backend/app/services/metadata.py` — `TMDBProvider.search`.
- `code/backend/app/main.py` and `code/backend/app/core/config.py` — `API_V1_STR = "/v1"`.
- `code/backend/app/api/v1/__init__.py` — metadata router mounted at prefix `/metadata`.
- `code/backend/tests/test_runtime_metadata.py` — `test_metadata_search_miss_and_hit_with_stub` covers search behavior.

## Acceptance criteria
- [ ] Route is `GET /v1/metadata/search` (metadata router prefix `/metadata` under `API_V1_STR = "/v1"`), which is the endpoint referred to by the plan item label `GET /v1/search`.
- [ ] Query parameters are `q` (required, `min_length=1`), `media_type` (required, regex `^(movie|tv)$`), `year` (optional, `ge=1900`, `le=2100`), and `page` (default 1, `ge=1`).
- [ ] `search_media` calls `TMDBProvider.search(q, media_type, year)`.
- [ ] `TMDBProvider.search` requests TMDB `/search/{media_type}` with `language=en-US` and `page=1`, and does not forward the `page` argument upstream.
- [ ] Response model `MediaSearchResult` exposes `candidates` (list of `MatchCandidate`), `total_results` (count of returned candidates), and `page` (echoed request page).
- [ ] `MatchCandidate` exposes `tmdb_id`, `title`, `original_title`, `release_date`, `first_air_date`, `overview`, `poster_path`, `backdrop_path`, `vote_average`, `vote_count`, `media_type`, and `genre_ids`.
- [ ] `httpx.HTTPStatusError` surfaces the upstream status code with detail `TMDB search failed`, and a missing provider key raises 503 `TMDB API key not configured`.
- [ ] The search handler does not consult `CacheService`; caching is not attributed to this endpoint.