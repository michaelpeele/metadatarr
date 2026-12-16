import json
import logging
import os
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from sqlalchemy import delete, exists, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    CachedMetadata, CachedImage, CachedMetadataAccess, CachedSearch, ManualMatch,
    RegisteredSource, Setting,
)
from app.services.auth import AuthService
from app.services.providers import (
    TMDBProvider,
    TMDB_BASE_URL,
    TMDB_IMAGE_BASE_URL,
)

logger = logging.getLogger(__name__)

# Re-exported for existing imports (api/v1/images.py, tests, external callers).
__all__ = [
    "TMDBProvider",
    "TMDB_BASE_URL",
    "TMDB_IMAGE_BASE_URL",
    "CacheService",
]


class CacheService:
    DEFAULT_TTL_DAYS = 30
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def get_ttl_days(self) -> int:
        """Get configured cache TTL from settings."""
        result = await self.db.execute(
            select(Setting).where(Setting.key == "cache_ttl_days")
        )
        setting = result.scalar_one_or_none()
        if setting:
            try:
                return int(setting.value)
            except ValueError:
                pass
        return self.DEFAULT_TTL_DAYS
    
    async def set_ttl_days(self, days: int) -> None:
        """Set cache TTL in settings."""
        result = await self.db.execute(
            select(Setting).where(Setting.key == "cache_ttl_days")
        )
        setting = result.scalar_one_or_none()
        if setting:
            setting.value = str(days)
            setting.updated_at = datetime.utcnow()
        else:
            setting = Setting(key="cache_ttl_days", value=str(days))
            self.db.add(setting)
        await self.db.commit()
    
    def _calculate_expiry(self, ttl_days: int) -> datetime:
        return datetime.utcnow() + timedelta(days=ttl_days)

    async def _bump_setting_counter(self, key: str, amount: int = 1) -> None:
        """Atomically increment a numeric settings counter (concurrent-safe)."""
        await self.db.execute(
            text(
                "INSERT INTO settings (key, value, updated_at) "
                "VALUES (:key, :value, CURRENT_TIMESTAMP) "
                "ON CONFLICT(key) DO UPDATE SET "
                "value = CAST(CAST(value AS INTEGER) + :amount AS TEXT), "
                "updated_at = CURRENT_TIMESTAMP"
            ),
            {"key": key, "value": str(amount), "amount": amount},
        )

    async def get_cached_search(
        self, provider: str, query: str, media_type: str,
        year: Optional[int] = None, page: int = 1,
    ) -> Optional[Dict[str, Any]]:
        result = await self.db.execute(
            select(CachedSearch).where(
                CachedSearch.provider == provider,
                CachedSearch.query == query,
                CachedSearch.search_type == media_type,
                CachedSearch.page == page,
                CachedSearch.year == (year or 0),
                CachedSearch.expires_at > datetime.utcnow(),
            )
        )
        cached = result.scalar_one_or_none()
        if cached:
            cached.hit_count = (cached.hit_count or 0) + 1
            await self._bump_setting_counter("cache_hit_count")
            await self.db.commit()
            return {
                "candidates": json.loads(cached.results_json),
                "total_results": cached.total_results or 0,
            }
        await self._bump_setting_counter("cache_miss_count")
        await self.db.commit()
        return None

    async def set_cached_search(
        self, provider: str, query: str, media_type: str,
        year: Optional[int], page: int, candidates: list, total_results: int,
        ttl_days: Optional[int] = None,
    ) -> CachedSearch:
        if ttl_days is None:
            ttl_days = await self.get_ttl_days()
        expires_at = self._calculate_expiry(ttl_days)
        result = await self.db.execute(
            select(CachedSearch).where(
                CachedSearch.provider == provider,
                CachedSearch.query == query,
                CachedSearch.search_type == media_type,
                CachedSearch.page == page,
                CachedSearch.year == (year or 0),
            )
        )
        cached = result.scalar_one_or_none()
        if cached:
            cached.results_json = json.dumps(candidates)
            cached.total_results = total_results
            cached.fetched_at = datetime.utcnow()
            cached.expires_at = expires_at
        else:
            cached = CachedSearch(
                provider=provider,
                query=query,
                search_type=media_type,
                page=page,
                year=year or 0,
                results_json=json.dumps(candidates),
                total_results=total_results,
                expires_at=expires_at,
            )
            self.db.add(cached)
        await self.db.commit()
        await self.db.refresh(cached)
        return cached
    
    async def get_cached_metadata(
        self, media_type: str, tmdb_id: int, provider: str = "tmdb"
    ) -> Optional[Dict[str, Any]]:
        """Get cached metadata if not expired."""
        result = await self.db.execute(
            select(CachedMetadata).where(
                CachedMetadata.media_type == media_type,
                CachedMetadata.tmdb_id == tmdb_id,
                CachedMetadata.provider == provider,
                CachedMetadata.expires_at > datetime.utcnow()
            )
        )
        cached = result.scalar_one_or_none()
        if cached:
            cached.hit_count = (cached.hit_count or 0) + 1
            await self._bump_setting_counter("cache_hit_count")
            await self.db.commit()
            return json.loads(cached.raw_json)
        await self._bump_setting_counter("cache_miss_count")
        await self.db.commit()
        return None
    
    async def set_cached_metadata(
        self, media_type: str, tmdb_id: int, provider: str, data: Dict[str, Any], ttl_days: Optional[int] = None
    ) -> CachedMetadata:
        """Cache metadata with TTL."""
        if ttl_days is None:
            ttl_days = await self.get_ttl_days()
        
        expires_at = self._calculate_expiry(ttl_days)
        raw_json = json.dumps(data)
        
        result = await self.db.execute(
            select(CachedMetadata).where(
                CachedMetadata.media_type == media_type,
                CachedMetadata.tmdb_id == tmdb_id,
                CachedMetadata.provider == provider
            )
        )
        cached = result.scalar_one_or_none()
        
        if cached:
            cached.raw_json = raw_json
            cached.fetched_at = datetime.utcnow()
            cached.expires_at = expires_at
        else:
            cached = CachedMetadata(
                media_type=media_type,
                tmdb_id=tmdb_id,
                provider=provider,
                raw_json=raw_json,
                expires_at=expires_at
            )
            self.db.add(cached)
        
        await self.db.commit()
        await self.db.refresh(cached)

        # Single emission point for lazy fetch, bulk import, and background
        # refresh. Delivery setup never fails the cache write.
        try:
            from app.services.webhooks import emit_cache_write_event

            await emit_cache_write_event(
                media_type=media_type,
                provider=provider,
                provider_item_id=tmdb_id,
                fetched_at=cached.fetched_at or datetime.utcnow(),
                expires_at=cached.expires_at,
            )
        except Exception as exc:
            logger.warning(
                "Webhook event setup failed for %s/%s/%s (%s)",
                media_type, tmdb_id, provider, type(exc).__name__,
            )

        return cached
    
    async def record_metadata_access(
        self, media_type: str, tmdb_id: int, provider: str = "tmdb"
    ) -> None:
        """Count one explicit detail/images read for a cached metadata entry.

        Only the detail and cached-images metadata endpoints call this method;
        searches, image-proxy reads and bulk-import freshness checks do not.
        """
        # Imported lazily: the refresh service uses CacheService for writes.
        from app.services.cache_refresh import get_cache_refresh_config

        config = await get_cache_refresh_config(self.db)
        now = datetime.utcnow()
        result = await self.db.execute(
            select(CachedMetadataAccess).where(
                CachedMetadataAccess.media_type == media_type,
                CachedMetadataAccess.tmdb_id == tmdb_id,
                CachedMetadataAccess.provider == provider,
            )
        )
        access = result.scalar_one_or_none()
        if access is None:
            self.db.add(
                CachedMetadataAccess(
                    media_type=media_type,
                    tmdb_id=tmdb_id,
                    provider=provider,
                    access_count=1,
                    window_started_at=now,
                    last_accessed_at=now,
                )
            )
        else:
            window_elapsed = now - access.window_started_at >= timedelta(
                minutes=config["window_minutes"]
            )
            if window_elapsed:
                access.access_count = 1
                access.window_started_at = now
            else:
                access.access_count += 1
            access.last_accessed_at = now
        await self.db.commit()

    async def get_cached_image_info(self, image_path: str, provider: str = "tmdb") -> Optional[CachedImage]:
        """Get cached image info if not expired."""
        result = await self.db.execute(
            select(CachedImage).where(
                CachedImage.image_path == image_path,
                CachedImage.provider == provider,
                CachedImage.expires_at > datetime.utcnow()
            )
        )
        cached = result.scalar_one_or_none()
        if cached:
            cached.hit_count = (cached.hit_count or 0) + 1
            await self._bump_setting_counter("cache_hit_count")
            await self.db.commit()
            return cached
        await self._bump_setting_counter("cache_miss_count")
        await self.db.commit()
        return None
    
    async def set_cached_image(
        self, image_path: str, provider: str, content_type: str, file_size: int, file_path: str, ttl_days: Optional[int] = None
    ) -> CachedImage:
        """Cache image metadata."""
        if ttl_days is None:
            ttl_days = await self.get_ttl_days()
        
        expires_at = self._calculate_expiry(ttl_days)
        
        result = await self.db.execute(
            select(CachedImage).where(
                CachedImage.image_path == image_path,
                CachedImage.provider == provider
            )
        )
        cached = result.scalar_one_or_none()
        
        if cached:
            cached.content_type = content_type
            cached.file_size = file_size
            cached.file_path = file_path
            cached.fetched_at = datetime.utcnow()
            cached.expires_at = expires_at
        else:
            cached = CachedImage(
                image_path=image_path,
                provider=provider,
                content_type=content_type,
                file_size=file_size,
                file_path=file_path,
                expires_at=expires_at
            )
            self.db.add(cached)
        
        await self.db.commit()
        await self.db.refresh(cached)
        return cached
    
    async def cleanup_expired(self) -> int:
        """Remove expired cache entries. Returns count of deleted rows."""
        now = datetime.utcnow()
        
        # Clean expired metadata
        metadata_result = await self.db.execute(
            delete(CachedMetadata).where(CachedMetadata.expires_at <= now)
        )
        
        # Clean expired images
        image_result = await self.db.execute(
            delete(CachedImage).where(CachedImage.expires_at <= now)
        )

        # Clean expired search results
        search_result = await self.db.execute(
            delete(CachedSearch).where(CachedSearch.expires_at <= now)
        )

        # Drop access counters that no longer have a cache row; the returned
        # count intentionally stays limited to metadata/image rows.
        matching_cache = select(1).where(
            CachedMetadata.media_type == CachedMetadataAccess.media_type,
            CachedMetadata.tmdb_id == CachedMetadataAccess.tmdb_id,
            CachedMetadata.provider == CachedMetadataAccess.provider,
        )
        await self.db.execute(
            delete(CachedMetadataAccess).where(~exists(matching_cache))
        )

        await self.db.commit()
        return (
            metadata_result.rowcount
            + image_result.rowcount
            + search_result.rowcount
        )

    async def purge_all(self) -> Dict[str, int]:
        """Delete every cached row and reset hit/miss counters."""
        metadata_result = await self.db.execute(delete(CachedMetadata))
        image_result = await self.db.execute(delete(CachedImage))
        search_result = await self.db.execute(delete(CachedSearch))
        access_result = await self.db.execute(delete(CachedMetadataAccess))
        await self.db.execute(
            select(Setting).where(
                Setting.key.in_(["cache_hit_count", "cache_miss_count"])
            )
        )
        for setting in (
            await self.db.execute(
                select(Setting).where(
                    Setting.key.in_(["cache_hit_count", "cache_miss_count"])
                )
            )
        ).scalars():
            setting.value = "0"
            setting.updated_at = datetime.utcnow()
        await self.db.commit()
        metadata_deleted = metadata_result.rowcount or 0
        image_deleted = image_result.rowcount or 0
        search_deleted = search_result.rowcount or 0
        access_deleted = access_result.rowcount or 0
        return {
            "deleted_count": (
                metadata_deleted + image_deleted + search_deleted + access_deleted
            ),
            "deleted_metadata": metadata_deleted,
            "deleted_images": image_deleted,
            "deleted_searches": search_deleted,
            "deleted_access": access_deleted,
        }

    async def _db_size_bytes(self) -> int:
        url = settings.DATABASE_URL
        if url.startswith("sqlite") and "///" in url:
            path = url.split("///", 1)[1]
            if path and path != ":memory:" and os.path.exists(path):
                try:
                    return os.path.getsize(path)
                except OSError:
                    return 0
        return 0

    async def get_stats(self) -> Dict[str, Any]:
        """Summarize cache row counts, hits/misses, hit rate, and DB size."""
        now = datetime.utcnow()
        metadata_entries = (
            await self.db.execute(select(func.count()).select_from(CachedMetadata))
        ).scalar_one()
        image_entries = (
            await self.db.execute(select(func.count()).select_from(CachedImage))
        ).scalar_one()
        search_entries = (
            await self.db.execute(select(func.count()).select_from(CachedSearch))
        ).scalar_one()
        expired_entries = (
            await self.db.execute(
                select(func.count()).select_from(CachedMetadata).where(
                    CachedMetadata.expires_at <= now
                )
            )
        ).scalar_one() + (
            await self.db.execute(
                select(func.count()).select_from(CachedImage).where(
                    CachedImage.expires_at <= now
                )
            )
        ).scalar_one() + (
            await self.db.execute(
                select(func.count()).select_from(CachedSearch).where(
                    CachedSearch.expires_at <= now
                )
            )
        ).scalar_one()
        metadata_hits = (
            await self.db.execute(select(func.coalesce(func.sum(CachedMetadata.hit_count), 0)))
        ).scalar_one()
        image_hits = (
            await self.db.execute(select(func.coalesce(func.sum(CachedImage.hit_count), 0)))
        ).scalar_one()
        search_hits = (
            await self.db.execute(select(func.coalesce(func.sum(CachedSearch.hit_count), 0)))
        ).scalar_one()
        hits = int(metadata_hits or 0) + int(image_hits or 0) + int(search_hits or 0)
        miss_result = await self.db.execute(
            select(Setting).where(Setting.key == "cache_miss_count")
        )
        miss_setting = miss_result.scalar_one_or_none()
        try:
            misses = int(miss_setting.value) if miss_setting else 0
        except (TypeError, ValueError):
            misses = 0
        total = hits + misses
        return {
            "metadata_entries": metadata_entries,
            "image_entries": image_entries,
            "search_entries": search_entries,
            "expired_entries": expired_entries,
            "hits": hits,
            "misses": misses,
            "hit_rate": round(hits / total, 4) if total else 0.0,
            "db_size_bytes": await self._db_size_bytes(),
        }