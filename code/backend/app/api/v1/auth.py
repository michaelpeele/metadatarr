from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_api_key
from app.services.auth import AuthService, key_identity
from app.services.rate_limit import clear_key_rate_limit

router = APIRouter()

class KeyResponse(BaseModel):
    key: str
    prefix: str
    created_at: str

class KeyStatusResponse(BaseModel):
    active: bool
    prefix: str | None = None
    created_at: str | None = None
    last_used_at: str | None = None

class AuthStatusResponse(BaseModel):
    auth_required: bool

@router.get("/status", response_model=AuthStatusResponse)
async def get_auth_status():
    return AuthStatusResponse(auth_required=not settings.AUTH_DISABLED)

@router.post("/keys", response_model=KeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Generate a new API key (revokes existing active key)."""
    full_key, api_key = await AuthService.create_api_key(db)
    clear_key_rate_limit(key_identity(current_key))
    return KeyResponse(
        key=full_key,
        prefix=api_key.key_prefix,
        created_at=api_key.created_at.isoformat()
    )

@router.get("/keys/status", response_model=KeyStatusResponse)
async def get_key_status(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Get status of the currently active API key."""
    active_key = await AuthService.get_active_key(db)
    if not active_key:
        return KeyStatusResponse(active=False)
    
    return KeyStatusResponse(
        active=True,
        prefix=active_key.key_prefix,
        created_at=active_key.created_at.isoformat(),
        last_used_at=active_key.last_used_at.isoformat() if active_key.last_used_at else None
    )

@router.delete("/keys", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Revoke the currently active API key."""
    await AuthService.revoke_key(db)
    clear_key_rate_limit(key_identity(current_key))
    return None

@router.post("/keys/rotate", response_model=KeyResponse)
async def rotate_api_key(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Rotate the API key (generate new, revoke old)."""
    full_key, api_key = await AuthService.rotate_key(db)
    clear_key_rate_limit(key_identity(current_key))
    return KeyResponse(
        key=full_key,
        prefix=api_key.key_prefix,
        created_at=api_key.created_at.isoformat()
    )