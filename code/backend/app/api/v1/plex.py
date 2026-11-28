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


class PlexOAuthPollResponse(BaseModel):
    linked: bool


class PlexConnectionResponse(BaseModel):
    uri: str
    local: bool
    relay: bool


class PlexServerResponse(BaseModel):
    name: str
    connections: list[PlexConnectionResponse]


class PlexServersResponse(BaseModel):
    servers: list[PlexServerResponse]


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


@router.get("/oauth/poll/{pin_id}", response_model=PlexOAuthPollResponse)
async def poll_plex_oauth(
    pin_id: str,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Poll a Plex PIN and report whether the account is linked."""
    service = PlexService(db)
    linked = await service.poll_oauth_pin(pin_id)
    return {"linked": linked}


@router.get("/servers", response_model=PlexServersResponse)
async def get_plex_servers(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Discover Plex Media Servers for the linked account."""
    service = PlexService(db)
    servers = await service.discover_servers()
    return {
        "servers": [
            {
                "name": server.name,
                "connections": [
                    {
                        "uri": connection.uri,
                        "local": connection.local,
                        "relay": connection.relay,
                    }
                    for connection in server.connections
                ],
            }
            for server in servers
        ]
    }