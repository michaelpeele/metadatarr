from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.services.plex import PlexService

router = APIRouter()


class PlexStatusResponse(BaseModel):
    linked: bool


class PlexOAuthStartResponse(BaseModel):
    auth_url: str
    pin_id: str


@router.get("/status", response_model=PlexStatusResponse)
async def get_plex_status(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Report whether a Plex account is linked."""
    service = PlexService(db)
    return {"linked": await service.has_token()}


@router.post("/oauth/start", response_model=PlexOAuthStartResponse)
async def start_plex_oauth(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Create a Plex classic PIN and return the auth URL and pin id."""
    service = PlexService(db)
    pin = await service.create_oauth_pin()
    return {"auth_url": pin.auth_url, "pin_id": pin.pin_id}