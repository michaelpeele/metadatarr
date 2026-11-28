# TV show / season / episode detail endpoints — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for TV show / season / episode detail endpoints.

## Goal
Capture the existing TV show / season / episode detail behavior as an explicit, linked plan. This is a documentation-only change: no source, test, or runtime code is modified. The plan item label names TV show / season / episode detail endpoints, but the actual surface is the single route `GET /v1/metadata/{tmdb_id}` with `media_type=tv` (the metadata router prefix `/metadata` under `API_V1_STR = "/v1"`). There are no dedicated season or episode routes; season and episode detail are served by the same handler using a show-level `tmdb_id`.

## Requirements
- Route-label reconciliation: the plan item label names TV show / season / episode detail endpoints, but the actual surface is the single route `GET /v1/metadata/{tmdb_id}` with `media_type=tv` (metadata router prefix `/metadata` under `API_V1_STR = "/v1"`).
- Query parameters: `media_type` (required, regex `^(movie|tv)$`) and `source_id` (optional); this item calls with `media_type=tv`.
- Manual-match override: when `source_id` is provided, `ManualMatch` is looked up by `source_id`, `media_type`, and `local_folder_path == "{media_type}/{tmdb_id}"`. On a hit, `tmdb_id` is overridden with the matched id and `matched_by_manual` is set true.
- Cache-first behavior: `CacheService.get_cached_metadata(media_type, tmdb_id)` returns a `MetadataResponse` immediately on a hit without calling TMDB.
- TMDB fetch on a miss: `TMDBProvider.get_details(tmdb_id, media_type)` and `TMDBProvider.get_images(tmdb_id, media_type)` are called, images are merged into `details["images"]`, and the result is persisted via `CacheService.set_cached_metadata(media_type, tmdb_id, "tmdb", details)`.
- 404 handling: an upstream `httpx.HTTPStatusError` with status 404 becomes HTTP 404 detail `Media not found`; any other upstream status becomes detail `TMDB request failed`.
- Season and episode detail: served by the same handler path using a show-level `tmdb_id` with `media_type=tv`; no dedicated season or episode routes exist. `test_season_and_episode_detail_caching` is the regression evidence.
- TV-relevant `MetadataResponse` fields: `first_air_date`, `number_of_seasons`, `number_of_episodes`, `episode_run_time`, `credits`, `images`, `matched_by_manual`, `matched_tmdb_id`, `source_name`.

## File map
- `code/backend/app/api/v1/metadata.py` — `get_media_metadata` handler for `GET /{tmdb_id}` and the `MetadataResponse` model.
- `code/backend/app/services/metadata.py` — `TMDBProvider.get_details` / `TMDBProvider.get_images`, and `CacheService` (`get_cached_metadata` / `set_cached_metadata`).
- `code/backend/tests/test_runtime_metadata.py` — `test_tv_detail_caching_uses_stub_once` (lines 66-86) and `test_season_and_episode_detail_caching` (lines 89-134) cover TV and season/episode detail caching behavior.
- `code/backend/app/core/config.py` — `API_V1_STR = "/v1"`.
- `code/backend/app/api/v1/__init__.py` — metadata router mounted at prefix `/metadata`.

## Acceptance criteria
- [ ] Route-label reconciliation: the actual surface is the single route `GET /v1/metadata/{tmdb_id}` with `media_type=tv` (metadata router prefix `/metadata` under `API_V1_STR = "/v1"`), which is the endpoint referred to by the plan item label for TV show / season / episode detail endpoints.
- [ ] Query parameters are `media_type` (required, regex `^(movie|tv)$`) and `source_id` (optional); the TV detail call uses `media_type=tv`.
- [ ] When `source_id` is provided, `ManualMatch` is looked up by `source_id`, `media_type`, and `local_folder_path == "{media_type}/{tmdb_id}"`; on a hit, `tmdb_id` is overridden with the matched id and `matched_by_manual` is set true.
- [ ] Cache-first: `CacheService.get_cached_metadata(media_type, tmdb_id)` returns a `MetadataResponse` immediately on a hit without calling TMDB.
- [ ] On a cache miss, `TMDBProvider.get_details(tmdb_id, media_type)` and `TMDBProvider.get_images(tmdb_id, media_type)` are called, images are merged into `details["images"]`, and the result is persisted via `CacheService.set_cached_metadata(media_type, tmdb_id, "tmdb", details)`.
- [ ] 404 handling: an upstream `httpx.HTTPStatusError` with status 404 becomes HTTP 404 detail `Media not found`, and any other upstream status becomes detail `TMDB request failed`.
- [ ] Season and episode detail is served by the same handler path using a show-level `tmdb_id` with `media_type=tv`; no dedicated season or episode routes exist, and `test_season_and_episode_detail_caching` is the regression evidence.
- [ ] Response model `MetadataResponse` exposes the TV-relevant fields `first_air_date`, `number_of_seasons`, `number_of_episodes`, `episode_run_time`, `credits`, `images`, `matched_by_manual`, `matched_tmdb_id`, and `source_name`.