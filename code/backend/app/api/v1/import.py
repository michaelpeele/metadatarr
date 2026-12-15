"""Bulk metadata import endpoints.

``POST /import/start`` schedules the library-wide pre-cache in a FastAPI
background task and returns immediately; ``GET /import/status`` reports the
last (or running) job without holding a request open.
"""

from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import metadata as metadata_api
from app.core.database import get_db
from app.core.security import get_current_api_key
from app.services import import_service

router = APIRouter()


class BulkImportStatusResponse(BaseModel):
    job_id: Optional[str] = None
    state: str = "idle"
    running: bool = False
    phase: str = "idle"
    total: int = 0
    processed: int = 0
    cached: int = 0
    unchanged: int = 0
    skipped: int = 0
    failed: int = 0
    current_item: Optional[str] = None
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    last_error: Optional[str] = None


class BulkImportStartResponse(BulkImportStatusResponse):
    pass


async def _optional_tmdb_safe(
    request: Request, db: AsyncSession = Depends(get_db)
) -> Any:
    """Resolve the existing optional TMDB dependency; 503 degrades to None."""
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


@router.post("/start", response_model=BulkImportStartResponse, status_code=status.HTTP_202_ACCEPTED)
async def start_bulk_import(
    background_tasks: BackgroundTasks,
    # ``full`` is a query parameter (not a body field) to match the
    # ``GET /sources/{id}/items?full=true`` style.
    full: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    tmdb: Any = Depends(_optional_tmdb_safe),
    tvdb: Any = Depends(_optional_tvdb_safe),
    omdb: Any = Depends(_optional_omdb_safe),
    anilist: Any = Depends(_optional_anilist_safe),
    current_key: str = Depends(get_current_api_key),
):
    """Start pre-caching every item from every registered source."""
    job_id = await import_service.try_start_import()
    if job_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bulk metadata import is already running",
        )

    providers = {
        "tmdb": tmdb,
        "tvdb": tvdb,
        "omdb": omdb,
        "anilist": anilist,
    }
    background_tasks.add_task(import_service.run_bulk_import, job_id, providers, full=full)
    return await import_service.get_status(db)


@router.get("/status", response_model=BulkImportStatusResponse)
async def get_bulk_import_status(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Report the current bulk import state and counters."""
    return await import_service.get_status(db)
