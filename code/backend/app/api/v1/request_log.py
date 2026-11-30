"""Request log stats and manual retention purge endpoints.

``GET /request-log/stats`` reports row counts and the effective retention
config; ``POST /request-log/purge`` runs the age/count retention sweep now.
Both require a valid API key.
"""

from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.models import RequestLog
from app.services import request_log

router = APIRouter()


class RequestLogStatsResponse(BaseModel):
    total: int
    last_24h: int
    oldest_created_at: Optional[datetime] = None
    newest_created_at: Optional[datetime] = None
    retention: Dict[str, Any]


class RequestLogPurgeResponse(BaseModel):
    deleted: int


@router.get("/stats", response_model=RequestLogStatsResponse)
async def get_request_log_stats(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Report request-log volume and the effective retention configuration."""
    total = (
        await db.execute(select(func.count()).select_from(RequestLog))
    ).scalar_one()
    since = datetime.utcnow() - timedelta(hours=24)
    last_24h = (
        await db.execute(
            select(func.count()).select_from(RequestLog).where(RequestLog.created_at >= since)
        )
    ).scalar_one()
    oldest, newest = (
        await db.execute(
            select(func.min(RequestLog.created_at), func.max(RequestLog.created_at))
        )
    ).one()

    return RequestLogStatsResponse(
        total=total,
        last_24h=last_24h,
        oldest_created_at=oldest,
        newest_created_at=newest,
        retention=await request_log.get_request_log_config(db),
    )


@router.post("/purge", response_model=RequestLogPurgeResponse)
async def purge_request_log(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Run age- and count-based retention immediately."""
    deleted = await request_log.purge_request_logs(db)
    return RequestLogPurgeResponse(deleted=deleted)