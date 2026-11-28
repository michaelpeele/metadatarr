# Movie detail endpoint — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for movie detail endpoint (`GET /v1/movies/{id}`).

## Goal
Capture the existing movie detail endpoint as an explicit, linked plan. This is a documentation-only change: no source or runtime code is modified. The endpoint returns detailed TMDB-backed metadata for a movie, with cache-first behavior and manual-match override. The plan item label `GET /v1/movies/{id}` refers to this route, whose actual path is `GET /v1/metadata/{tmdb_id}` because the metadata router is mounted under the `/metadata` prefix within `API_V1_STR = "/v1"`.

## Requirements
- Route: `GET /v1/metadata/{tmdb_id}` (metadata router prefix `/metadata` under `API_V1_STR = "/v1"` in `code/backend/app/core/config.py`, mounted in `code/backend/app/api/v1/__init__.py` and `code/backend/app/main.py`).
- Query parameters: `media_type` (required, regex `^(movie|tv)$`) and `source_id` (optional). For this movie detail item the call uses `media_type=movie`.
- Manual-match override: when `source_id` is provided, `get_media_metadata` looks up `ManualMatch` by `source_id`, `media_type`, and `local_folder_path == "{media_type}/{tmdb_id}"`. On a hit, `tmdb_id` is overridden with the matched id and `matched_by_manual` is set true.
- Cache-first behavior: `get_media_metadata` calls `CacheService.get_cached_metadata(media_type, tmdb_id)`, and on a hit returns a `MetadataResponse` immediately without calling TMDB.
- TMDB fetch on a miss: `get_media_metadata` calls `TMDBProvider.get_details(tmdb_id, media_type)` and `TMDBProvider.get_images(tmdb_id, media_type)`, merges the images into `details["images"]`, then persists the result via `CacheService.set_cached_metadata(media_type, tmdb_id, "tmdb", details)`.
- 404 handling: an upstream `httpx.HTTPStatusError` with status 404 becomes HTTP 404 detail `Media not found`; any other upstream status becomes detail `TMDB request failed`.
- Response model `MetadataResponse` fields include `tmdb_id`, `title`, dates (`release_date`, `first_air_date`), `genres`, `images`, `credits`, `matched_by_manual`, `matched_tmdb_id`, `source_name`.

## File map
- `code/backend/app/api/v1/metadata.py` — `get_media_metadata` handler and `MetadataResponse`.
- `code/backend/app/services/metadata.py` — `TMDBProvider.get_details` / `TMDBProvider.get_images`, and `CacheService` (`get_cached_metadata` / `set_cached_metadata`).
- `code/backend/app/api/v1/__init__.py` — metadata router mounted at prefix `/metadata`.
- `code/backend/app/main.py` — `API_V1_STR` prefix application to the API router.
- `code/backend/app/core/config.py` — `API_V1_STR = "/v1"`.
- `code/backend/tests/test_runtime_metadata.py` — `test_movie_detail_caching_uses_stub_once` covers movie detail caching behavior.

## Acceptance criteria
- [ ] Route is `GET /v1/metadata/{tmdb_id}` (metadata router prefix `/metadata` under `API_V1_STR = "/v1"`, mounted in `code/backend/app/api/v1/__init__.py` and `code/backend/app/main.py`), which is the endpoint referred to by the plan item label `GET /v1/movies/{id}`.
- [ ] Query parameters are `media_type` (required, regex `^(movie|tv)$`) and `source_id` (optional); the movie detail call uses `media_type=movie`.
- [ ] When `source_id` is provided, `ManualMatch` is looked up by `source_id`, `media_type`, and `local_folder_path == "{media_type}/{tmdb_id}"`; on a hit, `tmdb_id` is overridden with the matched id and `matched_by_manual` is set true.
- [ ] Cache-first: `CacheService.get_cached_metadata(media_type, tmdb_id)` returns a `MetadataResponse` immediately on a hit without calling TMDB.
- [ ] On a cache miss, `TMDBProvider.get_details(tmdb_id, media_type)` and `TMDBProvider.get_images(tmdb_id, media_type)` are called, images are merged into `details["images"]`, and the result is persisted via `CacheService.set_cached_metadata(media_type, tmdb_id, "tmdb", details)`.
- [ ] 404 handling: an upstream `httpx.HTTPStatusError` with status 404 becomes HTTP 404 detail `Media not found`, and any other upstream status becomes detail `TMDB request failed`.
- [ ] Response model `MetadataResponse` exposes `tmdb_id`, `title`, dates, `genres`, `images`, `credits`, `matched_by_manual`, `matched_tmdb_id`, and `source_name`.