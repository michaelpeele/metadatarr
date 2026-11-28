# Image proxy endpoint — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for image proxy endpoint (`GET /v1/images/{provider}/{path}`).

## Goal
Capture the existing image proxy endpoint as an explicit, linked plan. This is a documentation-only change: no source or runtime code is modified. The endpoint proxies and caches TMDB images through the backend. The plan item label `GET /v1/images/{provider}/{path}` does not match the implementation: the label describes a `{provider}` path segment, but the implemented route is `GET /v1/images/{size}/{image_path:path}` with the provider hardcoded to `tmdb`. There is no provider parameter; the provider is fixed to `tmdb` in both the cache lookup and the cache write.

## Requirements
- Route: `GET /v1/images/{size}/{image_path:path}` (images router prefix `/images` under `API_V1_STR = "/v1"` in `code/backend/app/core/config.py`, mounted in `code/backend/app/api/v1/__init__.py` and `code/backend/app/main.py`).
- Provider: hardcoded to `tmdb` in the handler; no provider path parameter exists.
- Auth: the `get_image` handler depends on `get_current_api_key`.
- Size allowlist `VALID_SIZES`: `w92`, `w154`, `w185`, `w342`, `w500`, `w780`, `original`, `w300`, `w1280`, `h632`. An invalid size raises HTTP 400 with a detail listing the valid sizes.
- Cache-first: `CacheService.get_cached_image_info(image_path)` (provider defaults to `tmdb`, filters `expires_at > utcnow`). On a hit where the file exists, returns `FileResponse` with `Cache-Control: public, max-age=86400` and `X-Cache: HIT`.
- Miss path: downloads from `TMDB_IMAGE_BASE_URL/{size}{image_path}` (`TMDB_IMAGE_BASE_URL` is `https://image.tmdb.org/t/p`), writes to `IMAGE_CACHE_DIR/{size}/{first_char}/{sanitized}` (leading `/` stripped from the image path, `/` replaced with `_`), persists a `CachedImage` row via `CacheService.set_cached_image` (reusing an existing row for the same `image_path` + `provider`), and returns the bytes with `Cache-Control: public, max-age=86400` and `X-Cache: MISS`.
- Error mapping: an upstream 404 becomes HTTP 404 with detail `Image not found`; any other upstream `httpx.HTTPStatusError` becomes HTTP 502 with detail `Failed to fetch image from TMDB`.

## File map
- `code/backend/app/api/v1/images.py` — `get_image` handler, `VALID_SIZES`, `download_image`.
- `code/backend/app/services/metadata.py` — `TMDB_IMAGE_BASE_URL`, `CacheService.get_cached_image_info` / `CacheService.set_cached_image`, and `CachedImage` model.
- `code/backend/app/core/config.py` — `API_V1_STR = "/v1"` and `IMAGE_CACHE_DIR`.
- `code/backend/app/api/v1/__init__.py` — images router mounted at prefix `/images`.
- `code/backend/app/main.py` — `API_V1_STR` prefix applied to the API router.
- `code/backend/tests/test_runtime_metadata.py` — `test_image_proxy_serves_cached_content_type` and `test_image_proxy_rejects_invalid_size` cover image proxy behavior.

## Acceptance criteria
- [ ] Route is `GET /v1/images/{size}/{image_path:path}` (images router prefix `/images` under `API_V1_STR = "/v1"`, mounted in `code/backend/app/api/v1/__init__.py` and `code/backend/app/main.py`); the provider is hardcoded to `tmdb` with no provider path parameter, so the plan item label `GET /v1/images/{provider}/{path}` does not match the implemented route.
- [ ] The handler depends on `get_current_api_key`.
- [ ] `VALID_SIZES` is `w92`, `w154`, `w185`, `w342`, `w500`, `w780`, `original`, `w300`, `w1280`, `h632`; an invalid size raises HTTP 400 with a detail listing the valid sizes.
- [ ] Cache-first: `CacheService.get_cached_image_info(image_path)` is consulted first, and a hit where the file exists returns `FileResponse` with `Cache-Control: public, max-age=86400` and `X-Cache: HIT`.
- [ ] On a miss, the image is downloaded from `TMDB_IMAGE_BASE_URL/{size}{image_path}`, written to `IMAGE_CACHE_DIR/{size}/{first_char}/{sanitized}` (leading `/` stripped, `/` replaced with `_`), and a `CachedImage` row is persisted via `CacheService.set_cached_image` (reusing an existing row for the same `image_path` + `provider`); the response carries `Cache-Control: public, max-age=86400` and `X-Cache: MISS`.
- [ ] An upstream 404 becomes HTTP 404 detail `Image not found`, and any other upstream `httpx.HTTPStatusError` becomes HTTP 502 detail `Failed to fetch image from TMDB`.