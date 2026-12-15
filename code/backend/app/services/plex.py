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
from app.core.crypto import plex_token_cipher
from app.models import Setting

PLEX_PRODUCT_NAME = "MetaDatarr"
PLEX_PIN_URL = "https://plex.tv/api/v2/pins"
# `strong=true` returns a 25-character code; the default 4-character code is
# only accepted by plex.tv/link, not by the app.plex.tv sign-in page.
PLEX_PIN_CREATE_URL = f"{PLEX_PIN_URL}?strong=true"
PLEX_PIN_CHECK_URL = "https://plex.tv/api/v2/pins/{pin_id}"
PLEX_RESOURCES_URL = "https://clients.plex.tv/api/v2/resources"
PLEX_AUTH_URL = "https://app.plex.tv/auth"
PLEX_AUTH_FALLBACK_URL = "https://plex.tv/link"
CLIENT_IDENTIFIER_KEY = "plex_client_identifier"
PRODUCT_NAME_KEY = "plex_product_name"
PLEX_TOKEN_KEY = "plex_auth_token"
SELECTED_SERVER_KEY = "plex_selected_server"


def _token_cipher() -> Fernet:
    """Resolve the shared Plex cipher; error messages and 500 mapping stay stable."""
    return plex_token_cipher()


@dataclass(frozen=True)
class PlexIdentity:
    client_identifier: str
    product_name: str


@dataclass(frozen=True)
class PlexPin:
    pin_id: str
    auth_url: str


@dataclass(frozen=True)
class PlexConnection:
    uri: str
    local: bool
    relay: bool


@dataclass(frozen=True)
class PlexServer:
    server_id: str
    name: str
    connections: list[PlexConnection]


@dataclass(frozen=True)
class PlexRescanResult:
    triggered: bool
    skipped: bool
    reason: Optional[str] = None


def _connection_sort_tier(connection: PlexConnection) -> int:
    if connection.relay:
        return 2
    if connection.local:
        return 0
    return 1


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
        """Delete the stored Plex token and selection if present."""
        for key in (PLEX_TOKEN_KEY, SELECTED_SERVER_KEY):
            result = await self.db.execute(
                select(Setting).where(Setting.key == key)
            )
            setting = result.scalar_one_or_none()

            if setting:
                await self.db.delete(setting)

        await self.db.commit()

    @staticmethod
    def _build_auth_url(code: str, client_identifier: str) -> str:
        """Build the hosted sign-in URL; without clientID Plex answers "unable to complete"."""
        if not code:
            return PLEX_AUTH_FALLBACK_URL
        params = urlencode(
            {
                "clientID": client_identifier,
                "code": code,
                "context[device][product]": PLEX_PRODUCT_NAME,
            }
        )
        return f"{PLEX_AUTH_URL}#?{params}"

    async def create_oauth_pin(self) -> PlexPin:
        """Create a strong Plex PIN and return an auth URL and pin id."""
        identity = await self.get_client_identity()
        headers = {
            "X-Plex-Product": identity.product_name,
            "X-Plex-Client-Identifier": identity.client_identifier,
            "Accept": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(PLEX_PIN_CREATE_URL, headers=headers)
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
            auth_url=self._build_auth_url(code, identity.client_identifier),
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

    async def discover_servers(self) -> list[PlexServer]:
        """Discover Plex Media Servers for the linked account, local-first."""
        try:
            token = await self.get_token()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Plex token storage is not configured",
            ) from exc

        if not token:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Plex account is not linked",
            )

        identity = await self.get_client_identity()
        headers = {
            "X-Plex-Token": token,
            "X-Plex-Product": identity.product_name,
            "X-Plex-Client-Identifier": identity.client_identifier,
            "Accept": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(PLEX_RESOURCES_URL, headers=headers)
        except httpx.TimeoutException as exc:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="Plex resources request timed out",
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex resources request failed",
            ) from exc

        if response.is_error:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex resources request failed",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex resources response was invalid",
            ) from exc

        if not isinstance(payload, list):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Plex resources response was invalid",
            )

        servers: list[PlexServer] = []
        seen_ids: set[str] = set()
        for resource in payload:
            if not isinstance(resource, dict):
                continue
            if not self._is_media_server(resource):
                continue

            raw_connections = resource.get("connections")
            connections: list[PlexConnection] = []
            seen_uris: set[str] = set()
            if isinstance(raw_connections, list):
                for connection in raw_connections:
                    if not isinstance(connection, dict):
                        continue
                    uri = connection.get("uri")
                    if not isinstance(uri, str) or not uri:
                        continue
                    if uri in seen_uris:
                        continue
                    seen_uris.add(uri)
                    connections.append(
                        PlexConnection(
                            uri=uri,
                            local=connection.get("local") is True,
                            relay=connection.get("relay") is True,
                        )
                    )

            connections.sort(key=_connection_sort_tier)

            name = resource.get("name")
            if not isinstance(name, str) or not name:
                product = resource.get("product")
                name = product if isinstance(product, str) and product else "Plex Media Server"

            server_id = self._resolve_server_id(resource, name, connections)
            if server_id in seen_ids:
                continue
            seen_ids.add(server_id)

            servers.append(
                PlexServer(server_id=server_id, name=name, connections=connections)
            )

        return servers

    @staticmethod
    def _resolve_server_id(
        resource: dict, name: str, connections: list[PlexConnection]
    ) -> str:
        """Derive a stable server id, preferring Plex resource identifiers."""
        client_identifier = resource.get("clientIdentifier")
        if isinstance(client_identifier, str) and client_identifier:
            return client_identifier

        machine_identifier = resource.get("machineIdentifier")
        if isinstance(machine_identifier, str) and machine_identifier:
            return machine_identifier

        preferred_uri = connections[0].uri if connections else ""
        return f"{name}@{preferred_uri}"

    async def get_selected_server(self) -> Optional[str]:
        """Return the persisted selected server id, or None when unset."""
        result = await self.db.execute(
            select(Setting).where(Setting.key == SELECTED_SERVER_KEY)
        )
        selected_setting = result.scalar_one_or_none()
        return selected_setting.value if selected_setting else None

    async def set_selected_server(self, server_id: str) -> str:
        """Persist the chosen Plex server id after validating it against discovery."""
        if not isinstance(server_id, str) or not server_id.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="server_id must be a non-empty string",
            )

        try:
            token = await self.get_token()
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Plex token storage is not configured",
            ) from exc

        if not token:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Plex account is not linked",
            )

        servers = await self.discover_servers()
        if not any(server.server_id == server_id for server in servers):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Plex server not found",
            )

        result = await self.db.execute(
            select(Setting).where(Setting.key == SELECTED_SERVER_KEY)
        )
        selected_setting = result.scalar_one_or_none()

        if selected_setting:
            selected_setting.value = server_id
        else:
            self.db.add(Setting(key=SELECTED_SERVER_KEY, value=server_id))

        await self.db.commit()
        return server_id

    async def trigger_rescan(self) -> PlexRescanResult:
        """Best-effort trigger a library rescan on the selected server.

        Never raises: Plex being unlinked, unselected, unreachable, slow, or
        erroring yields a non-raising result so match mutations are unaffected.
        """
        try:
            token = await self.get_token()
        except RuntimeError:
            return PlexRescanResult(
                triggered=False,
                skipped=True,
                reason="Plex token storage is not configured",
            )

        if not token:
            return PlexRescanResult(
                triggered=False,
                skipped=True,
                reason="Plex account is not linked",
            )

        selected_server = await self.get_selected_server()
        if not selected_server:
            return PlexRescanResult(
                triggered=False,
                skipped=True,
                reason="No Plex server selected",
            )

        try:
            servers = await self.discover_servers()
        except HTTPException:
            return PlexRescanResult(
                triggered=False,
                skipped=False,
                reason="Plex server discovery failed",
            )
        except Exception:
            return PlexRescanResult(
                triggered=False,
                skipped=False,
                reason="Plex rescan failed",
            )

        selected = next(
            (server for server in servers if server.server_id == selected_server),
            None,
        )
        if selected is None or not selected.connections:
            return PlexRescanResult(
                triggered=False,
                skipped=True,
                reason="Selected Plex server not found",
            )

        try:
            identity = await self.get_client_identity()
        except Exception:
            return PlexRescanResult(
                triggered=False,
                skipped=False,
                reason="Plex rescan failed",
            )

        headers = {
            "X-Plex-Token": token,
            "X-Plex-Product": identity.product_name,
            "X-Plex-Client-Identifier": identity.client_identifier,
            "Accept": "application/json",
        }

        for connection in selected.connections:
            url = f"{connection.uri.rstrip('/')}/library/sections/all/refresh"
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    response = await client.post(url, headers=headers)
                if response.is_error:
                    continue
                return PlexRescanResult(triggered=True, skipped=False)
            except Exception:
                continue

        return PlexRescanResult(
            triggered=False,
            skipped=False,
            reason="Plex rescan request failed",
        )

    @staticmethod
    def _is_media_server(resource: dict) -> bool:
        provides = resource.get("provides")
        if isinstance(provides, list) and "server" in provides:
            return True
        product = resource.get("product")
        if isinstance(product, str) and product and product.casefold() == "plex media server".casefold():
            return True
        return False
