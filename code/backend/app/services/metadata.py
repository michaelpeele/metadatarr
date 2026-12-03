import json
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    CachedMetadata, CachedImage, CachedMetadataAccess, ManualMatch,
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
            return json.loads(cached.raw_json)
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
        return result.scalar_one_or_none()
    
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
        return metadata_result.rowcount + image_result.rowcount