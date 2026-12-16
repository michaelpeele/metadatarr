from fastapi import APIRouter, Depends, HTTPException, Query, Request, Path, Response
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
from app.services.metadata import CacheService, TMDB_IMAGE_BASE_URL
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
    poster_url: Optional[str] = None
    backdrop_url: Optional[str] = None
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
    season_episodes: List[Dict[str, Any]] = []

class MatchRequest(BaseModel):
    tmdb_id: int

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

async def get_cache_service(db: AsyncSession = Depends(get_db)) -> CacheService:
    return CacheService(db)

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

@router.get("/search", response_model=MediaSearchResult)
async def search_media(
    response: Response,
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
    cache = CacheService(db)
    cached_search = await cache.get_cached_search(provider, q, media_type, year, page)
    if cached_search is not None:
        response.headers["X-Cache"] = "HIT"
        candidates = [
            MatchCandidate(**candidate)
            for candidate in cached_search["candidates"]
        ]
        return MediaSearchResult(
            candidates=candidates,
            total_results=cached_search["total_results"],
            page=page
        )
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
        response.headers["X-Cache"] = "MISS"
        await cache.set_cached_search(
            provider,
            q,
            media_type,
            year,
            page,
            [candidate.model_dump() for candidate in candidates],
            len(candidates),
        )
        return MediaSearchResult(
            candidates=candidates,
            total_results=len(candidates),
            page=page
        )
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=e.response.status_code, detail=f"{label} search failed")

def _parse_seasons(seasons: Optional[str]) -> List[int]:
    if seasons is None:
        return []
    tokens = seasons.split(",")
    if not tokens:
        raise HTTPException(status_code=422, detail="seasons must contain integers between 0 and 1000")
    parsed: List[int] = []
    for token in tokens:
        value = token.strip()
        if value == "":
            raise HTTPException(status_code=422, detail="seasons must contain integers between 0 and 1000")
        try:
            number = int(value, 10)
        except ValueError:
            raise HTTPException(status_code=422, detail="seasons must contain integers between 0 and 1000")
        if number < 0 or number > 1000:
            raise HTTPException(status_code=422, detail="seasons must contain integers between 0 and 1000")
        parsed.append(number)
    return sorted(set(parsed))


def _shape_season_payload(season_number: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    episodes = []
    for episode in payload.get("episodes") or []:
        episodes.append(
            {
                "tmdb_id": episode.get("id"),
                "episode_number": episode.get("episode_number"),
                "title": episode.get("name"),
                "overview": episode.get("overview"),
                "runtime": episode.get("runtime"),
                "air_date": episode.get("air_date"),
            }
        )
    return {"season_number": season_number, "episodes": episodes}


def _cached_season_numbers(details: Dict[str, Any]) -> set:
    covered = set()
    for entry in details.get("season_episodes") or []:
        if isinstance(entry, dict) and "season_number" in entry:
            covered.add(entry.get("season_number"))
    return covered


async def _fetch_seasons(
    provider_service: BaseProvider, tmdb_id: int, season_numbers: List[int]
) -> List[Dict[str, Any]]:
    fetched: List[Dict[str, Any]] = []
    for season_number in season_numbers:
        try:
            payload = await provider_service.get_season(tmdb_id, season_number)
        except httpx.HTTPStatusError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                continue
            continue
        except httpx.HTTPError:
            continue
        if payload is None:
            continue
        fetched.append(_shape_season_payload(season_number, payload))
    return fetched


def _merge_season_episodes(details: Dict[str, Any], additions: List[Dict[str, Any]]) -> Dict[str, Any]:
    merged = dict(details)
    existing = list(merged.get("season_episodes") or [])
    by_number: Dict[Any, Dict[str, Any]] = {}
    for entry in existing:
        if isinstance(entry, dict) and "season_number" in entry:
            by_number[entry.get("season_number")] = entry
        # keep malformed entries out of the indexed map; they will be dropped on merge
    for entry in additions:
        by_number[entry.get("season_number")] = entry
    merged["season_episodes"] = sorted(
        by_number.values(), key=lambda item: item.get("season_number", 0)
    )
    return merged


def _tmdb_image_url(provider_name: Any, path: Any) -> Optional[str]:
    """Absolute w500 TMDB image URL for a raw path, or None.

    Only TMDB stores relative paths; other providers already put absolute
    URLs in ``poster_path``/``backdrop_path``, so the gate prevents
    double-prefixing them.
    """
    if provider_name == "tmdb" and path:
        return f"{TMDB_IMAGE_BASE_URL}/w500{path}"
    return None


def _build_metadata_response(
    details: Dict[str, Any], matched_by_manual: bool
) -> MetadataResponse:
    """Build a detail response, deriving absolute image URLs at response time.

    Works on a copy and strips any pre-existing ``poster_url``/
    ``backdrop_url`` keys, so derived URLs are never written back into the
    cached ``raw_json`` payload and a cached row carrying those keys cannot
    collide with the explicit values below. Legacy cached rows have no
    ``provider`` key; they predate multi-provider support, so default to
    ``"tmdb"``.
    """
    payload = dict(details)
    payload.pop("poster_url", None)
    payload.pop("backdrop_url", None)
    payload.pop("matched_by_manual", None)
    provider_name = payload.get("provider", "tmdb")
    payload["poster_url"] = _tmdb_image_url(provider_name, payload.get("poster_path"))
    payload["backdrop_url"] = _tmdb_image_url(
        provider_name, payload.get("backdrop_path")
    )
    return MetadataResponse(**payload, matched_by_manual=matched_by_manual)


@router.get("/{tmdb_id}", response_model=MetadataResponse)
async def get_media_metadata(
    tmdb_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    media_type: str = Query(..., pattern="^(movie|tv)$"),
    source_id: Optional[int] = Query(None, ge=1, le=MAX_ID),
    provider: str = Query("tmdb", pattern="^(tmdb|tvdb|omdb|anilist)$"),
    seasons: Optional[str] = Query(None),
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
    requested_seasons = _parse_seasons(seasons)
    seasons_honoured = bool(requested_seasons) and media_type == "tv" and identity == "tmdb"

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
        cached_details = dict(cached)
        if seasons_honoured:
            missing = [n for n in requested_seasons if n not in _cached_season_numbers(cached_details)]
            if missing:
                fetched = await _fetch_seasons(provider_service, tmdb_id, missing)
                if fetched:
                    cached_details = _merge_season_episodes(cached_details, fetched)
                    await cache.set_cached_metadata(media_type, tmdb_id, identity, cached_details)
        await cache.record_metadata_access(media_type, tmdb_id, identity)
        return _build_metadata_response(
            cached_details, matched_by_manual=bool(source_id and manual_match)
        )

    # Fetch from the selected provider
    try:
        details = dict(await provider_service.get_details(tmdb_id, media_type))
        images = await provider_service.get_images(tmdb_id, media_type)
        details["images"] = images
        details["provider"] = identity
        if seasons_honoured:
            fetched = await _fetch_seasons(provider_service, tmdb_id, requested_seasons)
            details["season_episodes"] = sorted(
                fetched, key=lambda item: item.get("season_number", 0)
            )

        # Cache the result under the provider identity
        await cache.set_cached_metadata(media_type, tmdb_id, identity, details)
        await cache.record_metadata_access(media_type, tmdb_id, identity)

        return _build_metadata_response(
            details, matched_by_manual=bool(source_id and manual_match)
        )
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
