"""Background cache refresh endpoints.

``POST /cache-refresh/start`` schedules a bounded refresh of frequently
accessed metadata entries; ``GET /cache-refresh/status`` reports job progress.
Provider resolution mirrors the bulk import router so a missing provider key
cannot block the other providers.
"""

from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import metadata as metadata_api
from app.core.database import get_db
from app.core.security import get_current_api_key
from app.services import cache_refresh

router = APIRouter()


class CacheRefreshStatusResponse(BaseModel):
    job_id: Optional[str] = None
    state: str = "idle"
    running: bool = False
    phase: str = "idle"
    total: int = 0
    refreshed: int = 0
    skipped: int = 0
    failed: int = 0
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    last_error: Optional[str] = None


class CacheRefreshStartResponse(CacheRefreshStatusResponse):
    pass


async def _optional_tmdb_safe(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Any:
    try:
        return await metadata_api._optional_tmdb(request, db)
    except HTTPException as exc:
        if exc.status_code == 503:
            return None
        raise


async def _optional_tvdb_safe(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Any:
    try:
        return await metadata_api._optional_tvdb(request, db)
    except HTTPException as exc:
        if exc.status_code == 503:
            return None
        raise


async def _optional_omdb_safe(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Any:
    try:
        return await metadata_api._optional_omdb(request, db)
    except HTTPException as exc:
        if exc.status_code == 503:
            return None
        raise


async def _optional_anilist_safe(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Any:
    try:
        return await metadata_api._optional_anilist(request, db)
    except HTTPException as exc:
        if exc.status_code == 503:
            return None
        raise


@router.post(
    "/start", response_model=CacheRefreshStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_cache_refresh(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    tmdb: Any = Depends(_optional_tmdb_safe),
    tvdb: Any = Depends(_optional_tvdb_safe),
    omdb: Any = Depends(_optional_omdb_safe),
    anilist: Any = Depends(_optional_anilist_safe),
    current_key: str = Depends(get_current_api_key),
):
    """Start a bounded refresh of frequently accessed cache entries."""
    job_id = await cache_refresh.try_start_refresh()
    if job_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Background cache refresh is already running",
        )

    providers = {
        "tmdb": tmdb,
        "tvdb": tvdb,
        "omdb": omdb,
        "anilist": anilist,
    }
    background_tasks.add_task(cache_refresh.run_refresh_cycle, job_id, providers)
    return await cache_refresh.get_status(db)


@router.get("/status", response_model=CacheRefreshStatusResponse)
async def get_cache_refresh_status(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Report the current background refresh state and counters."""
    return await cache_refresh.get_status(db)
