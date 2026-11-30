"""Fixed-window, per-client in-memory rate limiting for the FastAPI app.

Counters live in process memory, so this limiter is per-process: a multi-worker
deployment (several uvicorn/gunicorn workers) or a multi-container deployment each
gets its own independent limit rather than a single shared one. Put a shared
limiter (e.g. Redis) in front of the app if a cluster-wide quota is required.

``RATE_LIMIT_TRUST_PROXY`` is opt-in because ``X-Forwarded-For`` is spoofable by
clients. nginx already forwards X-Real-IP and X-Forwarded-For, but only trust the
left-most forwarded entry when the app sits behind a proxy that overwrites it.

No new runtime dependency: the store is a plain dict with opportunistic pruning and
a hard bucket cap so memory cannot grow unbounded.
"""

import logging
import time
from collections import OrderedDict
from typing import Dict, List, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import settings

logger = logging.getLogger(__name__)

# Hard cap on the number of client buckets so memory cannot grow unbounded.
MAX_BUCKETS = 10000

# client identity -> (window_start_epoch, count), oldest-first for eviction.
_buckets: "OrderedDict[str, Tuple[int, int]]" = OrderedDict()


def reset_rate_limit_store() -> None:
    """Clear all rate-limit buckets (used by tests)."""
    _buckets.clear()


def _exempt_paths() -> List[str]:
    raw = settings.RATE_LIMIT_EXEMPT_PATHS or ""
    return [path.strip() for path in raw.split(",") if path.strip()]


def _client_identity(request: Request) -> str:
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


def check_rate_limit(client_id: str, now: int | None = None) -> Tuple[bool, int]:
    """Record one hit and return ``(allowed, retry_after_seconds)``.

    ``retry_after`` is the whole number of seconds until the current window resets
    (always >= 1) and is only meaningful when ``allowed`` is False.
    """
    now = int(time.time()) if now is None else int(now)
    window = max(1, int(settings.RATE_LIMIT_WINDOW_SECONDS))
    max_requests = max(1, int(settings.RATE_LIMIT_MAX_REQUESTS))

    _prune_expired(now, window)

    start, count = _buckets.get(client_id, (now, 0))
    if now - start >= window:
        start, count = now, 0

    if count >= max_requests:
        retry_after = max(1, (start + window) - now)
        _buckets[client_id] = (start, count)
        _buckets.move_to_end(client_id)
        _enforce_cap()
        return False, retry_after

    _buckets[client_id] = (start, count + 1)
    _buckets.move_to_end(client_id)
    _enforce_cap()
    return True, 0


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Reject over-limit clients with HTTP 429; fail open on any limiter error."""

    def _evaluate(self, request: Request) -> Tuple[bool, int]:
        if not settings.RATE_LIMIT_ENABLED:
            return False, 0
        if request.method == "OPTIONS":
            return False, 0
        if request.url.path in _exempt_paths():
            return False, 0
        allowed, retry_after = check_rate_limit(_client_identity(request))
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