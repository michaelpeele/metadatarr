import uuid
from dataclasses import dataclass
from typing import Optional
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import Setting

PLEX_PRODUCT_NAME = "MetaDatarr"
PLEX_PIN_URL = "https://plex.tv/api/v2/pins"
PLEX_PIN_CHECK_URL = "https://plex.tv/api/v2/pins/{pin_id}"
PLEX_AUTH_URL = "https://app.plex.tv/auth"
PLEX_AUTH_FALLBACK_URL = "https://plex.tv/link"
CLIENT_IDENTIFIER_KEY = "plex_client_identifier"
PRODUCT_NAME_KEY = "plex_product_name"
PLEX_TOKEN_KEY = "plex_auth_token"


def _token_cipher() -> Fernet:
    key = settings.PLEX_TOKEN_ENCRYPTION_KEY
    if not key:
        raise RuntimeError("PLEX_TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise RuntimeError("PLEX_TOKEN_ENCRYPTION_KEY is invalid") from exc


@dataclass(frozen=True)
class PlexIdentity:
    client_identifier: str
    product_name: str


@dataclass(frozen=True)
class PlexPin:
    pin_id: str
    auth_url: str


class PlexService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_client_identity(self) -> PlexIdentity:
        """Resolve the install-scoped Plex client identity, creating it once."""
        identifier_result = await self.db.execute(
            select(Setting).where(Setting.key == CLIENT_IDENTIFIER_KEY)
        )
        identifier_setting = identifier_result.scalar_one_or_none()

        product_result = await self.db.execute(
            select(Setting).where(Setting.key == PRODUCT_NAME_KEY)
        )
        product_setting = product_result.scalar_one_or_none()

        client_identifier = identifier_setting.value if identifier_setting else str(uuid.uuid4())
        product_name = product_setting.value if product_setting else PLEX_PRODUCT_NAME

        if not identifier_setting:
            self.db.add(Setting(key=CLIENT_IDENTIFIER_KEY, value=client_identifier))
        if not product_setting:
            self.db.add(Setting(key=PRODUCT_NAME_KEY, value=product_name))

        await self.db.commit()

        return PlexIdentity(
            client_identifier=client_identifier,
            product_name=product_name,
        )

    async def save_token(self, token: str) -> None:
        """Encrypt and persist the Plex token."""
        ciphertext = _token_cipher().encrypt(token.encode("utf-8")).decode("utf-8")
        result = await self.db.execute(
            select(Setting).where(Setting.key == PLEX_TOKEN_KEY)
        )
        token_setting = result.scalar_one_or_none()

        if token_setting:
            token_setting.value = ciphertext
        else:
            self.db.add(Setting(key=PLEX_TOKEN_KEY, value=ciphertext))

        await self.db.commit()

    async def get_token(self) -> Optional[str]:
        """Return the decrypted Plex token, or None when none is stored."""
        result = await self.db.execute(
            select(Setting).where(Setting.key == PLEX_TOKEN_KEY)
        )
        token_setting = result.scalar_one_or_none()

        if not token_setting:
            return None

        return _token_cipher().decrypt(token_setting.value.encode("utf-8")).decode("utf-8")

    async def has_token(self) -> bool:
        """Report whether a Plex token row exists."""
        result = await self.db.execute(
            select(Setting.key).where(Setting.key == PLEX_TOKEN_KEY)
        )
        return result.scalar_one_or_none() is not None

    async def clear_token(self) -> None:
        """Delete the stored Plex token if present."""
        result = await self.db.execute(
            select(Setting).where(Setting.key == PLEX_TOKEN_KEY)
        )
        token_setting = result.scalar_one_or_none()

        if token_setting:
            await self.db.delete(token_setting)

        await self.db.commit()

    @staticmethod
    def _build_auth_url(code: str) -> str:
        if code:
            return f"{PLEX_AUTH_URL}#?{urlencode({'code': code})}"
        return PLEX_AUTH_FALLBACK_URL

    async def create_oauth_pin(self) -> PlexPin:
        """Create a Plex classic PIN and return an auth URL and pin id."""
        identity = await self.get_client_identity()
        headers = {
            "X-Plex-Product": identity.product_name,
            "X-Plex-Client-Identifier": identity.client_identifier,
            "Accept": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(PLEX_PIN_URL, headers=headers)
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Plex PIN request timed out",
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN request failed",
            ) from exc

        if response.is_error:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN request failed",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN response was invalid",
            ) from exc

        pin_id = payload.get("id")
        code = payload.get("code")
        if pin_id in (None, "") or not isinstance(code, str) or not code:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN response was invalid",
            )

        return PlexPin(
            pin_id=str(pin_id),
            auth_url=self._build_auth_url(code),
        )

    async def poll_oauth_pin(self, pin_id: str) -> bool:
        """Poll a Plex PIN; persist the claimed token and report linked status."""
        identity = await self.get_client_identity()
        headers = {
            "X-Plex-Product": identity.product_name,
            "X-Plex-Client-Identifier": identity.client_identifier,
            "Accept": "application/json",
        }
        url = PLEX_PIN_CHECK_URL.format(pin_id=pin_id)

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(url, headers=headers)
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Plex PIN poll timed out",
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN poll failed",
            ) from exc

        if response.is_error:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN poll failed",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex PIN poll response was invalid",
            ) from exc

        token = payload.get("authToken")
        if not isinstance(token, str) or not token:
            return await self.has_token()

        try:
            await self.save_token(token)
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Plex token storage is not configured",
            ) from exc
        return True
