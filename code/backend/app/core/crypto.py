"""Shared Fernet helpers for secrets persisted in the Setting table."""

import base64
import binascii
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def _cipher(key: Optional[str], env_name: str) -> Fernet:
    if not key:
        raise RuntimeError(f"{env_name} is not configured")
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"{env_name} is invalid") from exc


def plex_token_cipher() -> Fernet:
    """Fernet cipher for stored Plex tokens."""
    return _cipher(settings.PLEX_TOKEN_ENCRYPTION_KEY, "PLEX_TOKEN_ENCRYPTION_KEY")


def provider_key_cipher() -> Fernet:
    """Fernet cipher for stored provider API keys."""
    return _cipher(
        settings.PROVIDER_KEY_ENCRYPTION_KEY, "PROVIDER_KEY_ENCRYPTION_KEY"
    )


def encrypt_provider_key(value: str) -> str:
    """Encrypt a provider API key before it is persisted."""
    return provider_key_cipher().encrypt(value.encode("utf-8")).decode("utf-8")


def encrypt_webhook_secret(value: str) -> str:
    """Encrypt a webhook signing secret before it is persisted."""
    return provider_key_cipher().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_webhook_secret(value: Optional[str]) -> Optional[str]:
    """Decrypt a stored webhook signing secret.

    Unlike provider keys there is no legacy plaintext path: every webhook row is
    new, so an undecryptable token is always a configuration error.
    """
    if value is None:
        return None

    cipher = provider_key_cipher()
    try:
        return cipher.decrypt(value.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError("Webhook signing secret cannot be decrypted") from exc


def _looks_like_fernet_token(value: str) -> bool:
    try:
        raw = base64.urlsafe_b64decode(value.encode("ascii"))
    except (ValueError, UnicodeEncodeError, binascii.Error):
        return False
    return bool(raw) and raw[0] == 0x80


def decrypt_provider_key(value: Optional[str]) -> Optional[str]:
    """Decrypt a stored provider API key, tolerating legacy plaintext rows.

    Values that are not Fernet tokens are returned unchanged so keys written
    before encryption was introduced keep working until the next save. A token
    that cannot be decrypted is a configuration error, never plaintext.
    """
    if value is None:
        return None

    cipher = provider_key_cipher()
    try:
        return cipher.decrypt(value.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        if _looks_like_fernet_token(value):
            raise RuntimeError("PROVIDER_KEY_ENCRYPTION_KEY is invalid") from exc
        return value
