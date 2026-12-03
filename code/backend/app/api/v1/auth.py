from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.session import (
    COOKIE_NAME,
    issue_session,
    login_configured,
    session_from_request,
    verify_credentials,
)
from app.services.auth import AuthService, key_identity
from app.services.rate_limit import (
    check_login_rate_limit,
    clear_key_rate_limit,
    clear_login_rate_limit,
    client_identity,
)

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
    api_required: bool
    login_required: bool
    authenticated: bool

class LoginRequest(BaseModel):
    username: str
    password: str

def _set_session_cookie(response: Response, request: Request, username: str) -> None:
    """Issue the persistent HttpOnly session cookie (30 days by default)."""
    response.set_cookie(
        COOKIE_NAME,
        issue_session(username),
        max_age=settings.SESSION_TTL_DAYS * 86400,
        httponly=True,
        samesite="lax",
        secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https",
        path="/",
    )

@router.get("/status", response_model=AuthStatusResponse)
async def get_auth_status(request: Request, response: Response):
    """Report whether this browser needs to log in, and whether API keys are on."""
    signed_in_user = session_from_request(request)
    if signed_in_user:
        # Sliding expiration: each UI load refreshes the 30-day window.
        _set_session_cookie(response, request, signed_in_user)
    return AuthStatusResponse(
        auth_required=not (settings.AUTH_DISABLED or signed_in_user),
        api_required=not settings.AUTH_DISABLED,
        login_required=login_configured(),
        authenticated=signed_in_user is not None,
    )

@router.post("/login")
async def login(payload: LoginRequest, request: Request, response: Response):
    """Exchange the configured username and password for a session cookie."""
    if not login_configured():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="UI login is not configured",
        )

    # Throttle before verifying so guessing costs an attempt even when the
    # password is wrong; a successful login clears the counter.
    client_id = client_identity(request)
    allowed, retry_after = check_login_rate_limit(client_id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts",
            headers={"Retry-After": str(retry_after)},
        )

    if not verify_credentials(payload.username, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    clear_login_rate_limit(client_id)
    _set_session_cookie(response, request, payload.username)
    return {"authenticated": True}

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return None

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
