from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.validation import (
    MAX_PIN_ID_LENGTH,
    MAX_SERVER_ID_LENGTH,
    ensure_non_blank,
)
from app.services.plex import PlexService

router = APIRouter()


class PlexStatusResponse(BaseModel):
    linked: bool
    selected_server: Optional[str]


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
    server_id: str
    name: str
    connections: list[PlexConnectionResponse]


class PlexServersResponse(BaseModel):
    servers: list[PlexServerResponse]


class PlexSelectServerRequest(BaseModel):
    server_id: str = Field(min_length=1, max_length=MAX_SERVER_ID_LENGTH)

    @field_validator("server_id")
    @classmethod
    def validate_server_id(cls, value: str) -> str:
        return ensure_non_blank(value, "server_id")


class PlexSelectServerResponse(BaseModel):
    selected_server: str


class PlexRescanResponse(BaseModel):
    triggered: bool
    skipped: bool
    reason: Optional[str] = None


@router.get("/status", response_model=PlexStatusResponse)
async def get_plex_status(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Report whether a Plex account is linked and which server is selected."""
    service = PlexService(db)
    return {
        "linked": await service.has_token(),
        "selected_server": await service.get_selected_server(),
    }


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
    pin_id: Annotated[str, Path(min_length=1, max_length=MAX_PIN_ID_LENGTH, pattern="^[A-Za-z0-9_-]+$")],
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
                "server_id": server.server_id,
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


@router.post("/servers/select", response_model=PlexSelectServerResponse)
async def select_plex_server(
    payload: PlexSelectServerRequest,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Persist the chosen Plex Media Server for the linked account."""
    service = PlexService(db)
    server_id = await service.set_selected_server(payload.server_id)
    return {"selected_server": server_id}


@router.post("/rescan", response_model=PlexRescanResponse)
async def trigger_plex_rescan(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key),
):
    """Best-effort trigger a Plex library rescan; always returns a status model."""
    service = PlexService(db)
    result = await service.trigger_rescan()
    return {
        "triggered": result.triggered,
        "skipped": result.skipped,
        "reason": result.reason,
    }