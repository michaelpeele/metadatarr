from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status, Query, Request, Path
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field, field_validator
from typing import Annotated, List, Optional
from datetime import datetime
import httpx

from app.core.database import get_db, async_session_maker
from app.core.security import get_current_api_key
from app.core.validation import (
    MAX_FOLDER_PATH_LENGTH,
    MAX_ID,
    MAX_SEARCH_QUERY_LENGTH,
    MAX_YEAR,
    MIN_YEAR,
    ensure_non_blank,
    ensure_relative_path,
)
from app.models import ManualMatch, RegisteredSource, Setting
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
from app.services.plex import PlexService
from app.core.config import settings
from app.core.crypto import decrypt_provider_key

router = APIRouter()


async def _run_plex_rescan() -> None:
    """Open a fresh session and trigger a Plex rescan, swallowing all errors."""
    try:
        async with async_session_maker() as session:
            await PlexService(session).trigger_rescan()
    except Exception:
        pass


def _schedule_plex_rescan(background_tasks: BackgroundTasks) -> None:
    background_tasks.add_task(_run_plex_rescan)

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

class SearchMatchesResponse(BaseModel):
    candidates: List[MatchCandidate]
    total_results: int

class MatchCreate(BaseModel):
    source_id: int = Field(..., ge=1, le=MAX_ID)
    media_type: str = Field(..., pattern="^(movie|tv)$")
    local_title: str = Field(..., min_length=1, max_length=500)
    local_year: Optional[int] = Field(None, ge=MIN_YEAR, le=MAX_YEAR)
    local_folder_path: str = Field(..., min_length=1, max_length=MAX_FOLDER_PATH_LENGTH)
    tmdb_id: int = Field(..., ge=1, le=MAX_ID)

    @field_validator("local_title")
    @classmethod
    def validate_local_title(cls, value: str) -> str:
        return ensure_non_blank(value, "local_title")

    @field_validator("local_folder_path")
    @classmethod
    def validate_local_folder_path(cls, value: str) -> str:
        return ensure_relative_path(value, "local_folder_path")

class MatchResponse(BaseModel):
    id: int
    source_id: int
    source_name: str
    media_type: str
    local_title: str
    local_year: Optional[int]
    local_folder_path: str
    tmdb_id: int
    matched_at: datetime
    matched_by: Optional[str]
    
    class Config:
        from_attributes = True

async def get_tmdb_provider(db: AsyncSession = Depends(get_db)) -> TMDBProvider:
    """Get TMDB provider, preferring the stored key and falling back to env."""
    api_key = None
    result = await db.execute(
        select(Setting).where(Setting.key == "tmdb_api_key")
    )
    setting = result.scalar_one_or_none()
    if setting and setting.value:
        api_key = decrypt_provider_key(setting.value)
    if not api_key:
        api_key = settings.TMDB_API_KEY
    if not api_key:
        raise HTTPException(status_code=503, detail="TMDB API key not configured")
    return build_provider("tmdb", api_key, provider_cls=TMDBProvider)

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

async def _optional_tmdb(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Optional[TMDBProvider]:
    """Resolve the stubbed or real TMDB provider without failing the other provider."""
    override = request.app.dependency_overrides.get(get_tmdb_provider)
    if override is not None:
        return await override()
    try:
        return await get_tmdb_provider(db)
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

@router.get("/search", response_model=SearchMatchesResponse)
async def search_match_candidates(
    q: str = Query(..., min_length=1, max_length=MAX_SEARCH_QUERY_LENGTH),
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    year: Optional[int] = Query(None, ge=1900, le=2100),
    page: int = Query(1, ge=1, le=1000),
    provider: str = Query("tmdb", pattern="^(tmdb|tvdb|omdb|anilist|all)$"),
    db: AsyncSession = Depends(get_db),
    tmdb: Optional[TMDBProvider] = Depends(_optional_tmdb),
    tvdb: Optional[TVDBProvider] = Depends(_optional_tvdb),
    omdb: Optional[OMDBProvider] = Depends(_optional_omdb),
    anilist: Optional[AniListProvider] = Depends(_optional_anilist),
    current_key: str = Depends(get_current_api_key)
):
    """Search one provider or all enabled providers for match candidates."""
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
        return SearchMatchesResponse(
            candidates=candidates, total_results=len(candidates)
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
        return SearchMatchesResponse(candidates=candidates, total_results=len(candidates))
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail=f"{label} search failed")

@router.get("", response_model=List[MatchResponse])
async def list_matches(
    source_id: Optional[int] = Query(None, ge=1, le=MAX_ID),
    media_type: Optional[str] = Query(None, pattern="^(movie|tv)$"),
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """List all manual matches, optionally filtered."""
    query = select(ManualMatch).options(selectinload(ManualMatch.source))
    
    if source_id:
        query = query.where(ManualMatch.source_id == source_id)
    if media_type:
        query = query.where(ManualMatch.media_type == media_type)
    
    query = query.order_by(ManualMatch.matched_at.desc())
    result = await db.execute(query)
    matches = result.scalars().all()
    
    return [
        MatchResponse(
            **m.__dict__,
            source_name=m.source.name if m.source else "Unknown"
        )
        for m in matches
    ]

@router.post("", response_model=MatchResponse, status_code=status.HTTP_201_CREATED)
async def create_match(
    match: MatchCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Create a manual match (override auto-match)."""
    # Verify source exists
    source_result = await db.execute(
        select(RegisteredSource).where(RegisteredSource.id == match.source_id)
    )
    source = source_result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    # Check for existing match for same folder path
    existing = await db.execute(
        select(ManualMatch).where(
            ManualMatch.source_id == match.source_id,
            ManualMatch.media_type == match.media_type,
            ManualMatch.local_folder_path == match.local_folder_path
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Match already exists for this folder path"
        )
    
    new_match = ManualMatch(
        source_id=match.source_id,
        media_type=match.media_type,
        local_title=match.local_title,
        local_year=match.local_year,
        local_folder_path=match.local_folder_path,
        tmdb_id=match.tmdb_id,
        matched_by="api"
    )
    db.add(new_match)
    await db.commit()
    await db.refresh(new_match)
    _schedule_plex_rescan(background_tasks)
    
    return MatchResponse(
        **new_match.__dict__,
        source_name=source.name
    )

@router.delete("/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_match(
    match_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Delete a manual match (unmatch)."""
    result = await db.execute(
        select(ManualMatch).where(ManualMatch.id == match_id)
    )
    match = result.scalar_one_or_none()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    
    await db.delete(match)
    await db.commit()
    _schedule_plex_rescan(background_tasks)
    return None

@router.post("/unmatch", status_code=status.HTTP_204_NO_CONTENT)
async def unmatch_by_folder(
    background_tasks: BackgroundTasks,
    source_id: int = Query(..., ge=1, le=MAX_ID),
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    local_folder_path: str = Query(..., min_length=1, max_length=MAX_FOLDER_PATH_LENGTH),
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Unmatch by folder path (convenience endpoint)."""
    try:
        ensure_relative_path(local_folder_path, "local_folder_path")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    result = await db.execute(
        delete(ManualMatch).where(
            ManualMatch.source_id == source_id,
            ManualMatch.media_type == media_type,
            ManualMatch.local_folder_path == local_folder_path
        )
    )
    await db.commit()
    
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Match not found")
    _schedule_plex_rescan(background_tasks)
    return None