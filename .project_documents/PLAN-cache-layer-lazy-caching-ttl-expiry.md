# Cache layer (lazy caching, TTL-based expiry) — implementation plan

Status: draft — implementation plan.
Plan item: Add explicit plan coverage for cache layer (lazy caching, TTL-based expiry).

## Goal
Capture the existing cache layer as an explicit, linked plan. This is a documentation-only change: no source or runtime code is modified. The cache layer provides lazy read-through metadata and image caching with TTL-based expiry.

## Requirements
- `CacheService` in `code/backend/app/services/metadata.py` performs lazy read-through caching: `get_cached_metadata` returns the cached JSON only when the row's `expires_at > now`; otherwise it returns `None`.
- TTL is resolved from the `cache_ttl_days` `Setting` via `get_ttl_days` / `set_ttl_days`; when the setting is absent the service falls back to `DEFAULT_TTL_DAYS = 30`.
- `set_cached_metadata` and `set_cached_image` upsert by natural key (`media_type`+`tmdb_id`+`provider` for metadata, `image_path` for images) and set `expires_at` to `utcnow + timedelta(days=ttl_days)`.
- Expiry cleanup: `cleanup_expired` deletes rows from both `CachedMetadata` and `CachedImage` where `expires_at <= now` and returns the total deleted count.
- Settings API: `GET`/`PATCH /v1/settings` exposes and sets `cache_ttl_days` (validated 1..365); `POST /v1/settings/cache/cleanup` returns `{deleted_count}`.
- `CachedMetadata` and `CachedImage` models each index `expires_at`; unique constraints prevent duplicate cache rows (`uq_cached_metadata` on `media_type`,`tmdb_id`,`provider`; unique `image_path` on `CachedImage`).
- Image cache storage path comes from `settings.IMAGE_CACHE_DIR`.
- `code/backend/app/api/v1/metadata.py` detail endpoint checks `get_cached_metadata` first, and on a miss fetches from the provider then calls `set_cached_metadata`.

## File map
- `code/backend/app/services/metadata.py` — `CacheService` (`get_ttl_days`, `set_ttl_days`, `get_cached_metadata`, `set_cached_metadata`, `get_cached_image_info`, `set_cached_image`, `cleanup_expired`, `DEFAULT_TTL_DAYS = 30`).
- `code/backend/app/models/__init__.py` — `CachedMetadata` (unique `media_type`,`tmdb_id`,`provider`; `expires_at` index) and `CachedImage` (unique `image_path`; `expires_at` index).
- `code/backend/app/core/config.py` — `IMAGE_CACHE_DIR` setting.
- `code/backend/app/api/v1/settings.py` — `GET`/`PATCH /settings` exposing/setting `cache_ttl_days` (1..365) and `POST /settings/cache/cleanup` returning `{deleted_count}`.
- `code/backend/app/api/v1/metadata.py` — cache-first detail endpoint calling `get_cached_metadata` then `set_cached_metadata`.
- `code/backend/tests/test_runtime_metadata.py` and `code/backend/tests/test_runtime_settings.py` — cache hit/miss and TTL expiry coverage.

## Acceptance criteria
- [ ] `services/metadata.py` defines `CacheService` with `DEFAULT_TTL_DAYS = 30` and lazy read-through `get_cached_metadata` that returns cached JSON only when `expires_at > now`.
- [ ] TTL is read/written through the `cache_ttl_days` `Setting` via `get_ttl_days` / `set_ttl_days`, defaulting to 30 days.
- [ ] `set_cached_metadata` and `set_cached_image` upsert by natural key and set `expires_at = utcnow + timedelta(days=ttl_days)`.
- [ ] `cleanup_expired` deletes rows where `expires_at <= now` across `CachedMetadata` and `CachedImage` and returns the deleted count.
- [ ] `GET`/`PATCH /v1/settings` expose and set `cache_ttl_days` (1..365); `POST /v1/settings/cache/cleanup` returns `{deleted_count}`.
- [ ] `models/__init__.py` indexes `expires_at` on both cache models and enforces the unique constraints preventing duplicate rows.
- [ ] Image cache storage path comes from `settings.IMAGE_CACHE_DIR`.
- [ ] `metadata.py` detail endpoint checks cache first, then stores the fetched result via `set_cached_metadata`.