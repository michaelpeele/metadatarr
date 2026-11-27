from fastapi import Request, HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.auth import AuthService

security = HTTPBearer(auto_error=False)

async def get_current_api_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> str:
    """
    Validate API key from Authorization header.
    Expected format: Authorization: Bearer <api_key>
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    provided_key = credentials.credentials
    is_valid = await AuthService.validate_key(db, provided_key)
    
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    return provided_key

async def optional_api_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> str | None:
    """Optional API key validation for endpoints that can work with or without auth."""
    if not credentials:
        return None
    
    provided_key = credentials.credentials
    is_valid = await AuthService.validate_key(db, provided_key)
    
    return provided_key if is_valid else None