import secrets
import hashlib
from datetime import datetime
from typing import Optional, Tuple
from passlib.context import CryptContext
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ApiKey

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def key_identity(plaintext_key: str) -> str:
    """Return a stable, non-reversible identity for rate-limit buckets."""
    return hashlib.sha256(plaintext_key.encode()).hexdigest()[:32]

class AuthService:
    KEY_PREFIX = "mdt_"
    KEY_LENGTH = 32
    
    @staticmethod
    def generate_key() -> Tuple[str, str]:
        """Generate a new API key. Returns (full_key, key_hash)."""
        random_part = secrets.token_urlsafe(AuthService.KEY_LENGTH)
        full_key = f"{AuthService.KEY_PREFIX}{random_part}"
        key_hash = pwd_context.hash(full_key)
        key_prefix = full_key[:16]
        return full_key, key_hash, key_prefix
    
    @staticmethod
    def verify_key(full_key: str, key_hash: str) -> bool:
        """Verify a plain key against its hash."""
        return pwd_context.verify(full_key, key_hash)
    
    @staticmethod
    async def create_api_key(db: AsyncSession, initial_key: Optional[str] = None) -> Tuple[str, ApiKey]:
        """Create a new API key, revoking any existing active key. Returns (plaintext_key, api_key_model)."""
        # Revoke any existing active key
        await db.execute(
            update(ApiKey)
            .where(ApiKey.is_active == True)
            .values(is_active=False, revoked_at=datetime.utcnow())
        )
        
        if initial_key:
            full_key = initial_key
            key_hash = pwd_context.hash(full_key)
            key_prefix = full_key[:16]
        else:
            full_key, key_hash, key_prefix = AuthService.generate_key()
        
        api_key = ApiKey(
            key_hash=key_hash,
            key_prefix=key_prefix,
            is_active=True
        )
        db.add(api_key)
        await db.flush()
        await db.refresh(api_key)
        
        return full_key, api_key
    
    @staticmethod
    async def get_active_key(db: AsyncSession) -> Optional[ApiKey]:
        """Get the currently active API key record."""
        result = await db.execute(
            select(ApiKey).where(ApiKey.is_active == True)
        )
        return result.scalar_one_or_none()
    
    @staticmethod
    async def validate_key(db: AsyncSession, provided_key: str) -> Optional[ApiKey]:
        """Validate a provided API key and return its record when valid."""
        active_key = await AuthService.get_active_key(db)
        if not active_key:
            return None
        if not AuthService.verify_key(provided_key, active_key.key_hash):
            return None
        
        # Update last_used_at
        active_key.last_used_at = datetime.utcnow()
        await db.commit()
        return active_key
    
    @staticmethod
    async def revoke_key(db: AsyncSession) -> bool:
        """Revoke the currently active API key."""
        result = await db.execute(
            update(ApiKey)
            .where(ApiKey.is_active == True)
            .values(is_active=False, revoked_at=datetime.utcnow())
        )
        await db.commit()
        return result.rowcount > 0
    
    @staticmethod
    async def rotate_key(db: AsyncSession) -> Tuple[str, ApiKey]:
        """Generate a new key and revoke the old one atomically."""
        return await AuthService.create_api_key(db)