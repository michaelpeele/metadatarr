"""UI session helpers: password hashing and signed session cookies.

The browser UI authenticates once with a username and password, then carries a
signed ``HttpOnly`` cookie. Machine consumers keep using bearer API keys, so the
UI never needs a key and the API never trusts a browser hint.
"""

import base64
import hashlib
import hmac
import secrets
import time

from fastapi import Request

from app.core.config import settings

COOKIE_NAME = "metadatarr.auth"

_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_FALLBACK_SECRET = secrets.token_hex(32)


def login_configured() -> bool:
    """True when a UI username and password hash are configured."""
    return bool(settings.ADMIN_USERNAME and settings.ADMIN_PASSWORD_HASH)


def hash_password(password: str) -> str:
    """Return a ``scrypt:<salt_hex>:<digest_hex>`` hash (stdlib only)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    return f"scrypt:{salt.hex()}:{digest.hex()}"


def verify_password_hash(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, salt_hex, digest_hex = stored.split(":")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    try:
        digest = hashlib.scrypt(
            password.encode(),
            salt=bytes.fromhex(salt_hex),
            n=_SCRYPT_N,
            r=_SCRYPT_R,
            p=_SCRYPT_P,
            dklen=_SCRYPT_DKLEN,
        )
    except ValueError:
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def verify_credentials(username: str, password: str) -> bool:
    """Check a username/password pair against the configured admin account."""
    if not login_configured():
        return False
    password_ok = verify_password_hash(password, settings.ADMIN_PASSWORD_HASH)
    username_ok = hmac.compare_digest(username, settings.ADMIN_USERNAME or "")
    return username_ok and password_ok


def _secret() -> bytes:
    raw = (
        settings.SESSION_SECRET
        or settings.PROVIDER_KEY_ENCRYPTION_KEY
        or settings.PLEX_TOKEN_ENCRYPTION_KEY
        or _FALLBACK_SECRET
    )
    return raw.encode()


def _sign(payload: str) -> str:
    return hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()


def issue_session(username: str) -> str:
    payload = f"{username}:{int(time.time())}"
    return base64.urlsafe_b64encode(f"{payload}:{_sign(payload)}".encode()).decode()


def verify_session(token: str | None) -> str | None:
    """Return the session username, or None when the cookie is invalid/expired."""
    if not token or not login_configured():
        return None
    try:
        decoded = base64.urlsafe_b64decode(token.encode()).decode()
        username, issued, signature = decoded.rsplit(":", 2)
        issued_at = int(issued)
    except (ValueError, UnicodeDecodeError):
        return None
    if not hmac.compare_digest(signature, _sign(f"{username}:{issued_at}")):
        return None
    if issued_at + settings.SESSION_TTL_DAYS * 86400 <= time.time():
        return None
    if username != settings.ADMIN_USERNAME:
        return None
    return username


def session_from_request(request: Request) -> str | None:
    return verify_session(request.cookies.get(COOKIE_NAME))
