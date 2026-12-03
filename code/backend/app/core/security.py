from fastapi import Request, HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.config import settings
from app.core.session import session_from_request
from app.services.auth import AuthService, key_identity
from app.services.rate_limit import check_key_rate_limit

security = HTTPBearer(auto_error=False)

async def _validate_and_enforce_key_quota(
    request: Request,
    provided_key: str,
    db: AsyncSession,
    required: bool,
) -> bool:
    """Validate one key, expose its identity, and enforce its quota."""
    api_key = await AuthService.validate_key(db, provided_key)
    if not api_key:
        if required:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or revoked API key",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return False

    identity = key_identity(provided_key)
    request.state.api_key_id = api_key.id
    request.state.api_key_identity = identity

    if settings.RATE_LIMIT_PER_KEY_ENABLED:
        allowed, retry_after = check_key_rate_limit(identity)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
                headers={"Retry-After": str(retry_after)},
            )

    return True

async def get_current_api_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> str:
    """
    Accept a signed UI session cookie or an API key.

    API key callers must send Authorization: Bearer <api_key>. UI sessions are
    not charged against per-key quotas; they are only issued after a password
    login.
    """
    if settings.AUTH_DISABLED:
        return "disabled"

    session_user = session_from_request(request)
    if session_user:
        request.state.api_key_identity = f"session:{session_user}"
        return "session"

    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    provided_key = credentials.credentials
    await _validate_and_enforce_key_quota(request, provided_key, db, required=True)
    return provided_key

async def optional_api_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> str | None:
    """Optional API key validation for endpoints that can work with or without auth."""
    if settings.AUTH_DISABLED:
        return None

    if session_from_request(request):
        return None

    if not credentials:
        return None
    
    provided_key = credentials.credentials
    if await _validate_and_enforce_key_quota(request, provided_key, db, required=False):
        return provided_key
    return None
