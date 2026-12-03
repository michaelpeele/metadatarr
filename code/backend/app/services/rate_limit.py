"""Fixed-window, per-process in-memory rate limiting for the FastAPI app.

Counters live in process memory, so this limiter is per-process: a multi-worker
deployment (several uvicorn/gunicorn workers) or a multi-container deployment each
gets its own independent limit rather than a single shared one. Put a shared
limiter (e.g. Redis) in front of the app if a cluster-wide quota is required.

IP buckets and API-key buckets use separate ID prefixes so the two identities
cannot collide. API-key buckets use a stable key digest, never the plaintext key.

``RATE_LIMIT_TRUST_PROXY`` is opt-in because ``X-Forwarded-For`` is spoofable by
clients. nginx already forwards X-Real-IP and X-Forwarded-For, but only trust the
left-most forwarded entry when the app sits behind a proxy that overwrites it.

No new runtime dependency: the store is a plain dict with opportunistic pruning and
a hard bucket cap so memory cannot grow unbounded.
"""

import logging
import time
from collections import OrderedDict
from typing import List, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings

logger = logging.getLogger(__name__)

# Hard cap on the number of buckets so memory cannot grow unbounded.
MAX_BUCKETS = 10000

# prefixed bucket identity -> (window_start_epoch, count), oldest-first for eviction.
_buckets: "OrderedDict[str, Tuple[int, int]]" = OrderedDict()


def reset_rate_limit_store() -> None:
    """Clear all rate-limit buckets (used by tests)."""
    _buckets.clear()


def _exempt_paths() -> List[str]:
    raw = settings.RATE_LIMIT_EXEMPT_PATHS or ""
    return [path.strip() for path in raw.split(",") if path.strip()]


def client_identity(request: Request) -> str:
    """Return the identity to bucket this request under."""
    if settings.RATE_LIMIT_TRUST_PROXY:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _prune_expired(now: int, window: int) -> None:
    """Drop buckets whose window has elapsed."""
    for key in [k for k, (start, _count) in _buckets.items() if now - start >= window]:
        _buckets.pop(key, None)


def _enforce_cap() -> None:
    """Evict oldest-first until the bucket count is within the hard cap."""
    while len(_buckets) > MAX_BUCKETS:
        _buckets.popitem(last=False)


def _check_bucket(
    bucket_id: str,
    max_requests: int,
    window_seconds: int,
    now: int | None = None,
) -> Tuple[bool, int]:
    """Record one hit and return ``(allowed, retry_after_seconds)``.

    ``retry_after`` is the whole number of seconds until the current window resets
    (always >= 1) and is only meaningful when ``allowed`` is False. Any limiter
    error fails open so rate limiting never breaks request handling.
    """
    try:
        current = int(time.time()) if now is None else int(now)
        window = max(1, int(window_seconds))
        limit = max(1, int(max_requests))

        _prune_expired(current, window)

        start, count = _buckets.get(bucket_id, (current, 0))
        if current - start >= window:
            start, count = current, 0

        if count >= limit:
            retry_after = max(1, (start + window) - current)
            _buckets[bucket_id] = (start, count)
            _buckets.move_to_end(bucket_id)
            _enforce_cap()
            return False, retry_after

        _buckets[bucket_id] = (start, count + 1)
        _buckets.move_to_end(bucket_id)
        _enforce_cap()
        return True, 0
    except Exception:
        logger.warning("Rate limit check failed; failing open", exc_info=True)
        return True, 0


def check_rate_limit(client_id: str, now: int | None = None) -> Tuple[bool, int]:
    """Record one client-IP hit against the IP quota."""
    return _check_bucket(
        f"ip:{client_id}",
        settings.RATE_LIMIT_MAX_REQUESTS,
        settings.RATE_LIMIT_WINDOW_SECONDS,
        now,
    )


def check_key_rate_limit(identity: str, now: int | None = None) -> Tuple[bool, int]:
    """Record one authenticated key hit against the per-key quota."""
    return _check_bucket(
        f"key:{identity}",
        settings.RATE_LIMIT_PER_KEY_MAX_REQUESTS,
        settings.RATE_LIMIT_PER_KEY_WINDOW_SECONDS,
        now,
    )


def clear_key_rate_limit(identity: str) -> None:
    """Remove one exact API-key bucket from this process."""
    _buckets.pop(f"key:{identity}", None)


def check_login_rate_limit(client_id: str, now: int | None = None) -> Tuple[bool, int]:
    """Record one login attempt against the client's login quota."""
    return _check_bucket(
        f"login:{client_id}",
        settings.LOGIN_MAX_ATTEMPTS,
        settings.LOGIN_LOCKOUT_WINDOW_SECONDS,
        now,
    )


def clear_login_rate_limit(client_id: str) -> None:
    """Forget a client's attempts after a successful login."""
    _buckets.pop(f"login:{client_id}", None)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Reject over-limit clients with HTTP 429; fail open on any limiter error."""

    def _evaluate(self, request: Request) -> Tuple[bool, int]:
        if not settings.RATE_LIMIT_ENABLED:
            return False, 0
        if request.method == "OPTIONS":
            return False, 0
        if request.url.path in _exempt_paths():
            return False, 0
        allowed, retry_after = check_rate_limit(client_identity(request))
        return (not allowed), retry_after

    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            limited, retry_after = self._evaluate(request)
        except Exception:
            # Fail open: a limiter error must never break request handling.
            logger.warning("Rate limit check failed; failing open", exc_info=True)
            limited, retry_after = False, 0
        if limited:
            return JSONResponse(
                {"detail": "Rate limit exceeded"},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
