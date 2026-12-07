from fastapi import APIRouter, Depends, HTTPException, Query, Request, Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import Annotated, List, Optional, Dict, Any
from datetime import datetime
import httpx

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.validation import MAX_ID, MAX_SEARCH_QUERY_LENGTH, ensure_non_blank
from app.models import ManualMatch, RegisteredSource, CachedMetadata, Setting
from app.services.metadata import CacheService
from app.services.providers import (
    BaseProvider,
    TMDBProvider,
    TVDBProvider,
    OMDBProvider,
    AniListProvider,
    build_provider,
    load_enabled_providers,
    registered_provider_names,
)
from app.services.search import search_all_providers
from app.core.config import settings
from app.core.crypto import decrypt_provider_key

router = APIRouter()

class MatchCandidate(BaseModel):
    tmdb_id: int
    title: str
    original_title: Optional[str] = None
    release_date: Optional[str] = None
    first_air_date: Optional[str] = None
    overview: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    vote_average: float
    vote_count: int
    media_type: str
    genre_ids: List[int] = []
    provider: str = "tmdb"

class MediaSearchResult(BaseModel):
    candidates: List[MatchCandidate]
    total_results: int
    page: int

class MetadataResponse(BaseModel):
    tmdb_id: int
    title: str
    original_title: Optional[str] = None
    overview: Optional[str] = None
    release_date: Optional[str] = None
    first_air_date: Optional[str] = None
    poster_path: Optional[str] = None
    backdrop_path: Optional[str] = None
    vote_average: float
    vote_count: int
    genres: List[Dict[str, Any]] = []
    runtime: Optional[int] = None
    episode_run_time: List[int] = []
    number_of_seasons: Optional[int] = None
    number_of_episodes: Optional[int] = None
    status: Optional[str] = None
    tagline: Optional[str] = None
    homepage: Optional[str] = None
    production_companies: List[Dict[str, Any]] = []
    production_countries: List[Dict[str, Any]] = []
    spoken_languages: List[Dict[str, Any]] = []
    external_ids: Dict[str, Any] = {}
    credits: Dict[str, Any] = {}
    images: Dict[str, Any] = {}
    videos: Dict[str, Any] = {}
    keywords: Dict[str, Any] = {}
    matched_by_manual: bool = False
    matched_tmdb_id: Optional[int] = None
    source_name: Optional[str] = None
    provider: str = "tmdb"

class MatchRequest(BaseModel):
    tmdb_id: int

async def get_tmdb_provider() -> TMDBProvider:
    """Get TMDB provider with API key from settings."""
    # This would ideally fetch from settings table
    tmdb_api_key = settings.INITIAL_API_KEY  # Placeholder - should come from settings
    if not tmdb_api_key:
        raise HTTPException(status_code=503, detail="TMDB API key not configured")
    return build_provider("tmdb", tmdb_api_key, provider_cls=TMDBProvider)

async def get_tvdb_provider(db: AsyncSession = Depends(get_db)) -> TVDBProvider:
    """Get TVDB provider, preferring env config and falling back to the stored key."""
    api_key = settings.TVDB_API_KEY
    if not api_key:
        result = await db.execute(
            select(Setting).where(Setting.key == "tvdb_api_key")
        )
        setting = result.scalar_one_or_none()
        if setting:
            api_key = decrypt_provider_key(setting.value) if setting.value else None
    if not api_key:
        raise HTTPException(status_code=503, detail="TVDB API key not configured")
    return build_provider("tvdb", api_key, settings.TVDB_PIN, provider_cls=TVDBProvider)

async def get_omdb_provider(db: AsyncSession = Depends(get_db)) -> OMDBProvider:
    """Get OMDb provider, preferring env config and falling back to the stored key."""
    api_key = settings.OMDB_API_KEY
    if not api_key:
        result = await db.execute(
            select(Setting).where(Setting.key == "omdb_api_key")
        )
        setting = result.scalar_one_or_none()
        if setting:
            api_key = decrypt_provider_key(setting.value) if setting.value else None
    if not api_key:
        raise HTTPException(status_code=503, detail="OMDb API key not configured")
    return build_provider("omdb", api_key, provider_cls=OMDBProvider)

async def get_anilist_provider(db: AsyncSession = Depends(get_db)) -> AniListProvider:
    """Get AniList provider; the token is optional and never required."""
    api_key = settings.ANILIST_API_KEY
    if not api_key:
        result = await db.execute(
            select(Setting).where(Setting.key == "anilist_api_key")
        )
        setting = result.scalar_one_or_none()
        if setting:
            api_key = decrypt_provider_key(setting.value) if setting.value else None
    return build_provider("anilist", api_key, provider_cls=AniListProvider)

async def get_cache_service(db: AsyncSession = Depends(get_db)) -> CacheService:
    return CacheService(db)

async def _optional_tmdb(request: Request) -> Optional[TMDBProvider]:
    """Resolve the stubbed or real TMDB provider without failing the other provider."""
    override = request.app.dependency_overrides.get(get_tmdb_provider)
    if override is not None:
        return await override()
    try:
        return await get_tmdb_provider()
    except HTTPException as exc:
        if exc.status_code == 503 and exc.detail == "TMDB API key not configured":
            return None
        raise

async def _optional_tvdb(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Optional[TVDBProvider]:
    """Resolve the stubbed or real TVDB provider without failing TMDB requests."""
    override = request.app.dependency_overrides.get(get_tvdb_provider)
    if override is not None:
        return await override()
    try:
        return await get_tvdb_provider(db)
    except HTTPException as exc:
        if exc.status_code == 503 and exc.detail == "TVDB API key not configured":
            return None
        raise

async def _optional_omdb(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Optional[OMDBProvider]:
    """Resolve the stubbed or real OMDb provider without failing other requests."""
    override = request.app.dependency_overrides.get(get_omdb_provider)
    if override is not None:
        return await override()
    try:
        return await get_omdb_provider(db)
    except HTTPException as exc:
        if exc.status_code == 503 and exc.detail == "OMDb API key not configured":
            return None
        raise

async def _optional_anilist(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Optional[AniListProvider]:
    """Resolve the stubbed or real AniList provider (never 503; token optional)."""
    override = request.app.dependency_overrides.get(get_anilist_provider)
    if override is not None:
        return await override()
    return await get_anilist_provider(db)

_PROVIDER_UNAVAILABLE = {
    "tmdb": "TMDB API key not configured",
    "tvdb": "TVDB API key not configured",
    "omdb": "OMDb API key not configured",
    "anilist": "AniList provider not available",
}


async def get_provider(
    provider: str,
    tmdb: Optional[TMDBProvider],
    tvdb: Optional[TVDBProvider],
    omdb: Optional[OMDBProvider],
    anilist: Optional[AniListProvider],
) -> BaseProvider:
    """Resolve the requested provider from the registry; TMDB stays the default."""
    if provider not in registered_provider_names():
        raise HTTPException(status_code=503, detail="Provider not available")
    resolved = {"tmdb": tmdb, "tvdb": tvdb, "omdb": omdb, "anilist": anilist}
    provider_service = resolved.get(provider)
    if provider_service is None:
        detail = _PROVIDER_UNAVAILABLE.get(provider, "Provider not available")
        raise HTTPException(status_code=503, detail=detail)
    return provider_service

@router.get("/search", response_model=MediaSearchResult)
async def search_media(
    q: str = Query(..., min_length=1, max_length=MAX_SEARCH_QUERY_LENGTH, description="Search query"),
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    year: Optional[int] = Query(None, ge=1900, le=2100),
    page: int = Query(1, ge=1, le=1000),
    provider: str = Query("tmdb", pattern="^(tmdb|tvdb|omdb|anilist|all)$"),
    db: AsyncSession = Depends(get_db),
    tmdb: Optional[TMDBProvider] = Depends(_optional_tmdb),
    tvdb: Optional[TVDBProvider] = Depends(_optional_tvdb),
    omdb: Optional[OMDBProvider] = Depends(_optional_omdb),
    anilist: Optional[AniListProvider] = Depends(_optional_anilist),
    current_key: str = Depends(get_current_api_key),
):
    """Search one provider or all enabled providers for movies or TV shows."""
    try:
        ensure_non_blank(q, "q")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    if provider == "all":
        enabled_providers = await load_enabled_providers(db)
        results = await search_all_providers(
            q,
            media_type,
            year,
            enabled_providers,
            {
                "tmdb": tmdb,
                "tvdb": tvdb,
                "omdb": omdb,
                "anilist": anilist,
            },
        )
        candidates = [MatchCandidate(**candidate) for candidate in results]
        return MediaSearchResult(
            candidates=candidates, total_results=len(candidates), page=page
        )

    provider_service = await get_provider(provider, tmdb, tvdb, omdb, anilist)
    label = provider.upper()
    try:
        results = await provider_service.search(q, media_type, year)
        candidates = [
            MatchCandidate(
                tmdb_id=r["id"],
                title=r.get("title") or r.get("name", ""),
                original_title=r.get("original_title") or r.get("original_name"),
                release_date=r.get("release_date"),
                first_air_date=r.get("first_air_date"),
                overview=r.get("overview"),
                poster_path=r.get("poster_path"),
                backdrop_path=r.get("backdrop_path"),
                vote_average=r.get("vote_average", 0),
                vote_count=r.get("vote_count", 0),
                media_type=media_type,
                genre_ids=r.get("genre_ids", []),
                provider=provider,
            )
            for r in results
        ]
        return MediaSearchResult(
            candidates=candidates,
            total_results=len(candidates),
            page=page
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail=f"{label} search failed")

@router.get("/{tmdb_id}", response_model=MetadataResponse)
async def get_media_metadata(
    tmdb_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    source_id: Optional[int] = Query(None, ge=1, le=MAX_ID),
    provider: str = Query("tmdb", pattern="^(tmdb|tvdb|omdb|anilist)$"),
    db: AsyncSession = Depends(get_db),
    cache: CacheService = Depends(get_cache_service),
    tmdb: Optional[TMDBProvider] = Depends(_optional_tmdb),
    tvdb: Optional[TVDBProvider] = Depends(_optional_tvdb),
    omdb: Optional[OMDBProvider] = Depends(_optional_omdb),
    anilist: Optional[AniListProvider] = Depends(_optional_anilist),
    current_key: str = Depends(get_current_api_key)
):
    """Get detailed metadata for a movie/TV show, respecting manual matches."""
    provider_service = await get_provider(provider, tmdb, tvdb, omdb, anilist)
    identity = provider
    label = identity.upper()
    manual_match = None

    # Check for manual match override
    if source_id:
        match_result = await db.execute(
            select(ManualMatch)
            .options(selectinload(ManualMatch.source))
            .where(
                ManualMatch.source_id == source_id,
                ManualMatch.media_type == media_type,
                ManualMatch.local_folder_path == f"{media_type}/{tmdb_id}"  # This would be the actual folder path from client
            )
        )
        manual_match = match_result.scalar_one_or_none()
        if manual_match:
            # Override with matched TMDB ID
            tmdb_id = manual_match.tmdb_id
    
    # Check cache first
    cached = await cache.get_cached_metadata(media_type, tmdb_id, identity)
    if cached:
        await cache.record_metadata_access(media_type, tmdb_id, identity)
        return MetadataResponse(**cached, matched_by_manual=bool(source_id and manual_match))
    
    # Fetch from the selected provider
    try:
        details = dict(await provider_service.get_details(tmdb_id, media_type))
        images = await provider_service.get_images(tmdb_id, media_type)
        details["images"] = images
        details["provider"] = identity
        
        # Cache the result under the provider identity
        await cache.set_cached_metadata(media_type, tmdb_id, identity, details)
        await cache.record_metadata_access(media_type, tmdb_id, identity)

        return MetadataResponse(**details, matched_by_manual=bool(source_id and manual_match))
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(status_code=404, detail="Media not found")
        raise HTTPException(status_code=e.response.status_code, detail=f"{label} request failed")

@router.get("/{tmdb_id}/images")
async def get_media_images(
    tmdb_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    provider: str = Query("tmdb", pattern="^(tmdb|tvdb|omdb|anilist)$"),
    cache: CacheService = Depends(get_cache_service),
    tmdb: Optional[TMDBProvider] = Depends(_optional_tmdb),
    tvdb: Optional[TVDBProvider] = Depends(_optional_tvdb),
    omdb: Optional[OMDBProvider] = Depends(_optional_omdb),
    anilist: Optional[AniListProvider] = Depends(_optional_anilist),
    current_key: str = Depends(get_current_api_key)
):
    """Get all images for a movie/TV show from the selected provider."""
    provider_service = await get_provider(provider, tmdb, tvdb, omdb, anilist)
    identity = provider
    label = identity.upper()

    cached = await cache.get_cached_metadata(media_type, tmdb_id, identity)
    if cached and "images" in cached:
        await cache.record_metadata_access(media_type, tmdb_id, identity)
        return cached["images"]
    
    try:
        images = await provider_service.get_images(tmdb_id, media_type)
        return images
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail=f"{label} images request failed")
