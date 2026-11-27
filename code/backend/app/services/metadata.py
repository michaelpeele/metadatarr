import httpx
import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    CachedMetadata, CachedImage, ManualMatch, RegisteredSource, Setting
)
from app.services.auth import AuthService

TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p"

class TMDBProvider:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def close(self):
        await self.client.aclose()
    
    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "accept": "application/json"
        }
    
    async def search(self, query: str, media_type: str, year: Optional[int] = None) -> List[Dict[str, Any]]:
        """Search TMDB for movies or TV shows."""
        endpoint = f"/search/{media_type}"
        params = {"query": query, "language": "en-US", "page": 1}
        if year:
            if media_type == "movie":
                params["year"] = year
            else:
                params["first_air_date_year"] = year
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=params
        )
        response.raise_for_status()
        data = response.json()
        return data.get("results", [])
    
    async def get_details(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get detailed metadata for a specific TMDB ID."""
        endpoint = f"/{media_type}/{tmdb_id}"
        params = {
            "append_to_response": "credits,external_ids,images,videos,keywords,release_dates" if media_type == "movie" else "credits,external_ids,images,videos,keywords,content_ratings",
            "language": "en-US"
        }
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=params
        )
        response.raise_for_status()
        return response.json()
    
    async def get_images(self, tmdb_id: int, media_type: str) -> Dict[str, Any]:
        """Get all images (posters, backdrops, logos) for a TMDB ID."""
        endpoint = f"/{media_type}/{tmdb_id}/images"
        params = {"include_image_language": "en,null"}
        
        response = await self.client.get(
            f"{TMDB_BASE_URL}{endpoint}",
            headers=self._headers(),
            params=params
        )
        response.raise_for_status()
        return response.json()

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
        return cached
    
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
        
        await self.db.commit()
        return metadata_result.rowcount + image_result.rowcount