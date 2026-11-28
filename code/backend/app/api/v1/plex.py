from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.services.plex import PlexService

router = APIRouter()


class PlexStatusResponse(BaseModel):
    linked: bool


@router.get("/status", response_model=PlexStatusResponse)
async def get_plex_status(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Report whether a Plex account is linked."""
    service = PlexService(db)
    return {"linked": await service.has_token()}