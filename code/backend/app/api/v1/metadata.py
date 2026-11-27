from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import httpx

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.models import ManualMatch, RegisteredSource, CachedMetadata
from app.services.metadata import TMDBProvider, CacheService
from app.core.config import settings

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

class MatchRequest(BaseModel):
    tmdb_id: int

async def get_tmdb_provider() -> TMDBProvider:
    """Get TMDB provider with API key from settings."""
    # This would ideally fetch from settings table
    tmdb_api_key = settings.INITIAL_API_KEY  # Placeholder - should come from settings
    if not tmdb_api_key:
        raise HTTPException(status_code=503, detail="TMDB API key not configured")
    return TMDBProvider(tmdb_api_key)

async def get_cache_service(db: AsyncSession = Depends(get_db)) -> CacheService:
    return CacheService(db)

@router.get("/search", response_model=MediaSearchResult)
async def search_media(
    q: str = Query(..., min_length=1, description="Search query"),
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    year: Optional[int] = Query(None, ge=1900, le=2100),
    page: int = Query(1, ge=1),
    tmdb: TMDBProvider = Depends(get_tmdb_provider)
):
    """Search TMDB for movies or TV shows."""
    try:
        results = await tmdb.search(q, media_type, year)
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
                genre_ids=r.get("genre_ids", [])
            )
            for r in results
        ]
        return MediaSearchResult(
            candidates=candidates,
            total_results=len(candidates),
            page=page
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail="TMDB search failed")

@router.get("/{tmdb_id}", response_model=MetadataResponse)
async def get_media_metadata(
    tmdb_id: int,
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    source_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
    cache: CacheService = Depends(get_cache_service),
    tmdb: TMDBProvider = Depends(get_tmdb_provider),
    current_key: str = Depends(get_current_api_key)
):
    """Get detailed metadata for a movie/TV show, respecting manual matches."""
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
    cached = await cache.get_cached_metadata(media_type, tmdb_id)
    if cached:
        return MetadataResponse(**cached, matched_by_manual=bool(source_id and manual_match))
    
    # Fetch from TMDB
    try:
        details = await tmdb.get_details(tmdb_id, media_type)
        images = await tmdb.get_images(tmdb_id, media_type)
        details["images"] = images
        
        # Cache the result
        await cache.set_cached_metadata(media_type, tmdb_id, "tmdb", details)
        
        return MetadataResponse(**details, matched_by_manual=bool(source_id and manual_match))
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(status_code=404, detail="Media not found")
        raise HTTPException(status_code=e.response.status_code, detail="TMDB request failed")

@router.get("/{tmdb_id}/images")
async def get_media_images(
    tmdb_id: int,
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    cache: CacheService = Depends(get_cache_service),
    tmdb: TMDBProvider = Depends(get_tmdb_provider),
    current_key: str = Depends(get_current_api_key)
):
    """Get all images for a movie/TV show."""
    cached = await cache.get_cached_metadata(media_type, tmdb_id)
    if cached and "images" in cached:
        return cached["images"]
    
    try:
        images = await tmdb.get_images(tmdb_id, media_type)
        return images
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail="TMDB images request failed")