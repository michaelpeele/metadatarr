"""Request log persistence with age- and count-based retention.

Every unit of work uses its own session from ``async_session_maker``; the
request-scoped session is never carried into the middleware or the sweeper.
Logging is fail-open: a logging failure must never turn a request into a 500.
Only the method, path (no query string), status code, latency, client host and
api_key_id are stored. Exception messages, API keys and secrets are never
persisted or logged.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from time import perf_counter
from typing import Any, Dict, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.config import settings as app_settings
from app.core.database import async_session_maker
from app.models import RequestLog, Setting

logger = logging.getLogger(__name__)

# Settings row key -> short config name. The public config surface uses
# request_log_<name>.
CONFIG_KEYS = {
    "request_log_enabled": "enabled",
    "request_log_retention_days": "retention_days",
    "request_log_max_rows": "max_rows",
    "request_log_sweep_interval_minutes": "sweep_interval_minutes",
    "request_log_batch_size": "batch_size",
}

INT_BOUNDS = {
    "retention_days": (1, 3650),
    "max_rows": (1000, 10000000),
    "sweep_interval_minutes": (1, 10080),
    "batch_size": (100, 10000),
}

# Hard cap on delete batches per sweep so one run cannot hold a long SQLite
# write lock.
MAX_SWEEP_BATCHES = 10000


def default_config() -> Dict[str, Any]:
    """Env-backed defaults, also used to fill missing Setting rows."""
    return {
        "enabled": bool(app_settings.REQUEST_LOG_ENABLED),
        "retention_days": app_settings.REQUEST_LOG_RETENTION_DAYS,
        "max_rows": app_settings.REQUEST_LOG_MAX_ROWS,
        "sweep_interval_minutes": app_settings.REQUEST_LOG_SWEEP_INTERVAL_MINUTES,
        "batch_size": app_settings.REQUEST_LOG_BATCH_SIZE,
    }


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def validate_request_log_config(values: Dict[str, Any]) -> Dict[str, Any]:
    """Validate persisted/env values and return a complete config dictionary."""
    config = default_config()
    for name, value in (values or {}).items():
        if name in config:
            config[name] = value

    config["enabled"] = _coerce_bool(config["enabled"])
    for name, (minimum, maximum) in INT_BOUNDS.items():
        try:
            parsed = int(config[name])
        except (TypeError, ValueError):
            raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
        if not minimum <= parsed <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        config[name] = parsed
    return config


async def get_request_log_config(db: AsyncSession) -> Dict[str, Any]:
    """Read the five request-log settings, falling back to env defaults."""
    result = await db.execute(
        select(Setting).where(Setting.key.in_(list(CONFIG_KEYS)))
    )
    stored = {
        CONFIG_KEYS[row.key]: row.value
        for row in result.scalars().all()
        if row.key in CONFIG_KEYS
    }
    return validate_request_log_config(stored)


async def record_request(
    method: str,
    path: str,
    status_code: int,
    latency_ms: Optional[int] = None,
    client_host: Optional[str] = None,
    api_key_id: Optional[int] = None,
) -> None:
    """Insert one request-log row in a fresh session.

    Callers must still guard this call: a database failure here is swallowed by
    the middleware so request handling is never affected.
    """
    async with async_session_maker() as db:
        db.add(
            RequestLog(
                method=(method or "")[:10],
                path=(path or "")[:500],
                status_code=int(status_code),
                latency_ms=latency_ms,
                api_key_id=api_key_id,
                client_host=client_host[:64] if client_host else None,
            )
        )
        await db.commit()


async def _delete_ids(db: AsyncSession, ids) -> int:
    if not ids:
        return 0
    result = await db.execute(delete(RequestLog).where(RequestLog.id.in_(ids)))
    await db.commit()
    return result.rowcount if result.rowcount is not None else len(ids)


async def purge_request_logs(
    db: AsyncSession, config: Optional[Dict[str, Any]] = None
) -> int:
    """Delete age-expired rows and trim to the max row count.

    Deletes run in bounded batches with a commit per batch and a hard iteration
    cap so a single sweep cannot hold a long SQLite write lock.
    """
    config = validate_request_log_config(config or await get_request_log_config(db))
    batch_size = config["batch_size"]
    deleted = 0

    cutoff = datetime.utcnow() - timedelta(days=config["retention_days"])
    for _ in range(MAX_SWEEP_BATCHES):
        ids = (
            await db.execute(
                select(RequestLog.id)
                .where(RequestLog.created_at < cutoff)
                .order_by(RequestLog.id.asc())
                .limit(batch_size)
            )
        ).scalars().all()
        if not ids:
            break
        deleted += await _delete_ids(db, ids)
        if len(ids) < batch_size:
            break

    for _ in range(MAX_SWEEP_BATCHES):
        total = (
            await db.execute(select(func.count()).select_from(RequestLog))
        ).scalar_one()
        excess = total - config["max_rows"]
        if excess <= 0:
            break
        ids = (
            await db.execute(
                select(RequestLog.id)
                .order_by(RequestLog.created_at.asc(), RequestLog.id.asc())
                .limit(min(excess, batch_size))
            )
        ).scalars().all()
        if not ids:
            break
        deleted += await _delete_ids(db, ids)
        if len(ids) < min(excess, batch_size):
            break

    return deleted


async def run_startup_purge() -> int:
    """Purge once at startup, off the request path."""
    async with async_session_maker() as db:
        config = await get_request_log_config(db)
    if not config["enabled"]:
        return 0
    async with async_session_maker() as db:
        return await purge_request_logs(db, config)


async def run_scheduled_purge() -> int:
    """One sweeper tick; a no-op while logging is disabled."""
    async with async_session_maker() as db:
        config = await get_request_log_config(db)
    if not config["enabled"]:
        return 0
    async with async_session_maker() as db:
        return await purge_request_logs(db, config)


async def _sweeper_loop(interval_seconds: float, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except asyncio.TimeoutError:
            pass
        else:
            break
        if stop.is_set():
            break
        try:
            await run_scheduled_purge()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Request log sweep failed (%s)", type(exc).__name__)


def start_request_log_sweeper(
    app: Any,
    interval_minutes: Optional[int] = None,
    tick_seconds: Optional[float] = None,
) -> asyncio.Task:
    """Start the retention loop without blocking startup."""
    if tick_seconds is not None:
        interval_seconds = float(tick_seconds)
    else:
        minutes = interval_minutes or app_settings.REQUEST_LOG_SWEEP_INTERVAL_MINUTES
        interval_seconds = float(minutes) * 60

    stop = asyncio.Event()
    task = asyncio.create_task(
        _sweeper_loop(interval_seconds, stop), name="metadatarr-request-log"
    )
    app.state.request_log_task = task
    app.state.request_log_stop = stop
    return task


async def stop_request_log_sweeper(app: Any) -> None:
    """Cancel and await the loop before the database engine is disposed."""
    stop = getattr(app.state, "request_log_stop", None)
    if stop is not None:
        stop.set()
    task = getattr(app.state, "request_log_task", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    app.state.request_log_task = None
    app.state.request_log_stop = None


def _elapsed_ms(started: float) -> int:
    return int((perf_counter() - started) * 1000)


class RequestLogMiddleware(BaseHTTPMiddleware):
    """Record one RequestLog row per request; never break request handling."""

    async def dispatch(self, request: Request, call_next):
        started = perf_counter()
        response = await call_next(request)
        latency_ms = _elapsed_ms(started)
        try:
            await record_request(
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                latency_ms=latency_ms,
                client_host=request.client.host if request.client else None,
                api_key_id=getattr(request.state, "api_key_id", None),
            )
        except Exception:
            # Fail-open: a logging failure must never turn a request into a 500.
            pass
        return response