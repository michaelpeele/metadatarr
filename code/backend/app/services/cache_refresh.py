"""Background refresh of frequently accessed metadata cache entries.

All job state lives in ``Setting`` rows so ``GET /cache-refresh/status`` stays
observable. Every unit of work uses its own session; request-scoped sessions are
never carried into the scheduler or a background task. Provider failures are
recorded generically: exception messages and API keys are never persisted or
logged.
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings as app_settings
from app.core.database import async_session_maker
from app.models import CachedMetadata, CachedMetadataAccess, Setting
from app.services import import_service
from app.services.metadata import CacheService
from app.services.providers import PROVIDER_ORDER

logger = logging.getLogger(__name__)

RUNNING_KEY = "cache_refresh_running"
STATUS_KEY = "cache_refresh_status"
MAX_CONCURRENCY = 4

ProviderMap = Dict[str, Any]
Entry = Tuple[str, int, str]

# Settings row key -> short config name. The public Settings API exposes these
# as cache_refresh_<name>.
CONFIG_KEYS = {
    "cache_refresh_enabled": "enabled",
    "cache_refresh_threshold": "threshold",
    "cache_refresh_window_minutes": "window_minutes",
    "cache_refresh_lead_minutes": "lead_minutes",
    "cache_refresh_interval_minutes": "interval_minutes",
    "cache_refresh_max_entries": "max_entries",
    "cache_refresh_failure_cooldown_minutes": "failure_cooldown_minutes",
}

INT_BOUNDS = {
    "threshold": (2, 1000),
    "window_minutes": (1, 10080),
    "lead_minutes": (1, 1440),
    "interval_minutes": (1, 10080),
    "max_entries": (1, 500),
    "failure_cooldown_minutes": (1, 10080),
}


def _now() -> str:
    return datetime.utcnow().isoformat()


def default_config() -> Dict[str, Any]:
    """Env-backed defaults, also used to fill missing Setting rows."""
    return {
        "enabled": bool(app_settings.CACHE_REFRESH_ENABLED),
        "threshold": app_settings.CACHE_REFRESH_THRESHOLD,
        "window_minutes": app_settings.CACHE_REFRESH_WINDOW_MINUTES,
        "lead_minutes": app_settings.CACHE_REFRESH_LEAD_MINUTES,
        "interval_minutes": app_settings.CACHE_REFRESH_INTERVAL_MINUTES,
        "max_entries": app_settings.CACHE_REFRESH_MAX_ENTRIES,
        "failure_cooldown_minutes": app_settings.CACHE_REFRESH_FAILURE_COOLDOWN_MINUTES,
    }


def _coerce_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def validate_cache_refresh_config(values: Dict[str, Any]) -> Dict[str, Any]:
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

    if config["lead_minutes"] > config["window_minutes"]:
        raise ValueError("lead_minutes must not exceed window_minutes")
    return config


async def get_cache_refresh_config(db: AsyncSession) -> Dict[str, Any]:
    """Read the seven cache-refresh settings, falling back to env defaults."""
    result = await db.execute(
        select(Setting).where(Setting.key.in_(list(CONFIG_KEYS)))
    )
    stored = {
        CONFIG_KEYS[row.key]: row.value
        for row in result.scalars().all()
        if row.key in CONFIG_KEYS
    }
    return validate_cache_refresh_config(stored)


async def set_cache_refresh_config(
    db: AsyncSession, updates: Dict[str, Any]
) -> Dict[str, Any]:
    """Persist validated cache-refresh settings and return the full config."""
    unknown = set(updates or {}) - set(default_config())
    if unknown:
        raise ValueError(f"Unknown cache refresh setting: {sorted(unknown)[0]}")

    current = await get_cache_refresh_config(db)
    config = validate_cache_refresh_config({**current, **updates})

    result = await db.execute(
        select(Setting).where(Setting.key.in_(list(CONFIG_KEYS)))
    )
    rows = {row.key: row for row in result.scalars().all()}
    for key, name in CONFIG_KEYS.items():
        if name not in updates:
            continue
        value = config[name]
        serialized = "true" if value is True else "false" if value is False else str(value)
        row = rows.get(key)
        if row:
            row.value = serialized
            row.updated_at = datetime.utcnow()
        else:
            db.add(Setting(key=key, value=serialized))
    await db.commit()
    return config


def _empty_status() -> Dict[str, Any]:
    return {
        "job_id": None,
        "state": "idle",
        "running": False,
        "phase": "idle",
        "total": 0,
        "refreshed": 0,
        "skipped": 0,
        "failed": 0,
        "started_at": None,
        "finished_at": None,
        "last_error": None,
    }


def _is_running_value(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "running"}


async def _set_running(db: AsyncSession, running: bool) -> None:
    result = await db.execute(select(Setting).where(Setting.key == RUNNING_KEY))
    setting = result.scalar_one_or_none()
    value = "1" if running else "0"
    if setting:
        setting.value = value
        setting.updated_at = datetime.utcnow()
    else:
        db.add(Setting(key=RUNNING_KEY, value=value))
    await db.commit()


async def _write_status(db: AsyncSession, status: Dict[str, Any]) -> None:
    result = await db.execute(select(Setting).where(Setting.key == STATUS_KEY))
    setting = result.scalar_one_or_none()
    value = json.dumps(status)
    if setting:
        setting.value = value
        setting.updated_at = datetime.utcnow()
    else:
        db.add(Setting(key=STATUS_KEY, value=value))
    await db.commit()


async def _write_status_standalone(status: Dict[str, Any]) -> None:
    async with async_session_maker() as db:
        await _write_status(db, status)


async def _clear_running_flag() -> None:
    async with async_session_maker() as db:
        await _set_running(db, False)


async def get_status(db: AsyncSession) -> Dict[str, Any]:
    """Read the persisted status row, filling fields missing from older rows."""
    result = await db.execute(select(Setting).where(Setting.key == STATUS_KEY))
    setting = result.scalar_one_or_none()
    status = _empty_status()
    if setting and setting.value:
        try:
            stored = json.loads(setting.value)
            if isinstance(stored, dict):
                status.update({k: v for k, v in stored.items() if k in status})
        except (TypeError, ValueError):
            pass
    return status


async def try_start_refresh() -> Optional[str]:
    """Atomically check-and-set the cache refresh guard; return a job id."""
    job_id = uuid.uuid4().hex
    async with async_session_maker() as db:
        result = await db.execute(select(Setting).where(Setting.key == RUNNING_KEY))
        setting = result.scalar_one_or_none()
        if _is_running_value(setting.value if setting else None):
            return None

        await _set_running(db, True)
        status = _empty_status()
        status.update(
            job_id=job_id,
            state="running",
            running=True,
            phase="starting",
            started_at=_now(),
        )
        await _write_status(db, status)
    return job_id


def _identity_filter(config_entry: Entry, model=CachedMetadata):
    media_type, tmdb_id, provider = config_entry
    return and_(
        model.media_type == media_type,
        model.tmdb_id == tmdb_id,
        model.provider == provider,
    )


def _is_popular(
    access: CachedMetadataAccess,
    config: Dict[str, Any],
    now: datetime,
    expires_at: datetime,
) -> bool:
    window_cutoff = now - timedelta(minutes=config["window_minutes"])
    cooldown_cutoff = now - timedelta(minutes=config["failure_cooldown_minutes"])
    return (
        access.access_count >= config["threshold"]
        and access.window_started_at >= window_cutoff
        and access.last_accessed_at >= window_cutoff
        and now < expires_at <= now + timedelta(minutes=config["lead_minutes"])
        and (
            access.last_refresh_attempt_at is None
            or access.last_refresh_attempt_at <= cooldown_cutoff
        )
    )


async def select_refresh_candidates(
    db: AsyncSession, config: Dict[str, Any]
) -> List[Entry]:
    """Join cache + access rows and return entries due for a background refresh."""
    config = validate_cache_refresh_config(config)
    now = datetime.utcnow()
    window_cutoff = now - timedelta(minutes=config["window_minutes"])
    expiry_cutoff = now + timedelta(minutes=config["lead_minutes"])
    cooldown_cutoff = now - timedelta(minutes=config["failure_cooldown_minutes"])

    result = await db.execute(
        select(
            CachedMetadata.media_type,
            CachedMetadata.tmdb_id,
            CachedMetadata.provider,
        )
        .join(
            CachedMetadataAccess,
            and_(
                CachedMetadataAccess.media_type == CachedMetadata.media_type,
                CachedMetadataAccess.tmdb_id == CachedMetadata.tmdb_id,
                CachedMetadataAccess.provider == CachedMetadata.provider,
            ),
        )
        .where(
            CachedMetadata.expires_at > now,
            CachedMetadata.expires_at <= expiry_cutoff,
            CachedMetadataAccess.access_count >= config["threshold"],
            CachedMetadataAccess.window_started_at >= window_cutoff,
            CachedMetadataAccess.last_accessed_at >= window_cutoff,
            CachedMetadataAccess.last_refresh_attempt_at.is_(None)
            | (CachedMetadataAccess.last_refresh_attempt_at <= cooldown_cutoff),
        )
        .order_by(CachedMetadata.expires_at.asc(), CachedMetadata.id.asc())
        .limit(config["max_entries"])
    )
    return [tuple(row) for row in result.all()]


async def build_provider_map() -> ProviderMap:
    """Resolve providers for the scheduler, preferring dependency overrides.

    Tests populate ``app.dependency_overrides`` with in-memory stubs; those are
    still honoured first. In production there is no request and no override, so
    each provider is resolved from the real metadata API getters using a fresh
    session. A provider whose key is not configured (HTTPException 503) or that
    fails to resolve is skipped without logging or persisting error details.
    No network call is made here; resolution happens at tick time.
    """
    from fastapi import HTTPException

    from app.api.v1 import metadata as metadata_api
    from app.main import app

    providers: ProviderMap = {}
    for name in PROVIDER_ORDER:
        getter = getattr(metadata_api, f"get_{name}_provider", None)
        if getter is None:
            continue

        override = app.dependency_overrides.get(getter)
        if override is not None:
            try:
                providers[name] = await override()
            except Exception:
                # An unavailable provider is skipped without exposing its error.
                continue
            continue

        try:
            if name == "tmdb":
                providers[name] = await getter()
            else:
                async with async_session_maker() as db:
                    providers[name] = await getter(db)
        except HTTPException:
            # 503 (key not configured) or any HTTP error: skip quietly.
            continue
        except Exception:
            # Resolution failure must never leak keys or exception text.
            continue
    return providers


async def _refresh_one(
    entry: Entry, providers: ProviderMap, config: Dict[str, Any]
) -> str:
    """Refresh one entry in its own session; returns refreshed/skipped."""
    media_type, tmdb_id, provider = entry
    async with async_session_maker() as db:
        now = datetime.utcnow()
        cached_result = await db.execute(
            select(CachedMetadata).where(
                _identity_filter(entry), CachedMetadata.expires_at > now
            )
        )
        cached = cached_result.scalar_one_or_none()
        if cached is None:
            return "skipped"

        access_result = await db.execute(
            select(CachedMetadataAccess).where(
                _identity_filter(entry, CachedMetadataAccess)
            )
        )
        access = access_result.scalar_one_or_none()
        if access is None or not _is_popular(access, config, now, cached.expires_at):
            return "skipped"

        provider_service = providers.get(provider)
        if provider_service is None:
            return "skipped"

        # Identical detail+images merge used by GET /v1/metadata/{tmdb_id}.
        details = dict(await provider_service.get_details(tmdb_id, media_type))
        images = await provider_service.get_images(tmdb_id, media_type)
        details["images"] = images
        details["provider"] = provider
        await CacheService(db).set_cached_metadata(
            media_type, tmdb_id, provider, details
        )

        refreshed_at = datetime.utcnow()
        access.access_count = 1
        access.window_started_at = refreshed_at
        access.last_refreshed_at = refreshed_at
        access.last_refresh_attempt_at = None
        await db.commit()
        return "refreshed"


async def _record_refresh_failure(entry: Entry) -> None:
    """Mark a failed attempt in a fresh session; leave cache bytes untouched."""
    async with async_session_maker() as db:
        result = await db.execute(
            select(CachedMetadataAccess).where(
                _identity_filter(entry, CachedMetadataAccess)
            )
        )
        access = result.scalar_one_or_none()
        if access is not None:
            access.last_refresh_attempt_at = datetime.utcnow()
            await db.commit()


async def run_refresh_cycle(
    job_id: str, providers: ProviderMap
) -> Dict[str, Any]:
    """Refresh all selected candidates, persisting status after every entry."""
    status = _empty_status()
    status.update(
        job_id=job_id,
        state="running",
        running=True,
        phase="selecting",
        started_at=_now(),
    )
    await _write_status_standalone(status)

    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
    counter_lock = asyncio.Lock()
    in_flight: set = set()
    key_lock = asyncio.Lock()

    try:
        async with async_session_maker() as db:
            config = await get_cache_refresh_config(db)
            candidates = await select_refresh_candidates(db, config)

        status["total"] = len(candidates)
        status["phase"] = "refreshing"
        await _write_status_standalone(status)

        async def process(entry: Entry) -> None:
            async with semaphore:
                key = tuple(entry)
                async with key_lock:
                    claimed = key not in in_flight
                    if claimed:
                        in_flight.add(key)
                if not claimed:
                    async with counter_lock:
                        status["skipped"] += 1
                        await _write_status_standalone(status)
                    return

                try:
                    outcome = await _refresh_one(entry, providers, config)
                except Exception as exc:
                    await _record_refresh_failure(entry)
                    media_type, tmdb_id, provider = entry
                    logger.warning(
                        "Cache refresh failed for %s/%s/%s (%s)",
                        media_type, tmdb_id, provider, type(exc).__name__,
                    )
                    async with counter_lock:
                        status["failed"] += 1
                        # Generic details only: never persist provider payloads,
                        # exception messages, API keys or secrets.
                        status["last_error"] = (
                            f"{type(exc).__name__}: provider refresh failed"
                        )
                        await _write_status_standalone(status)
                    return
                finally:
                    async with key_lock:
                        in_flight.discard(key)

                async with counter_lock:
                    status[outcome] += 1
                    await _write_status_standalone(status)

        await asyncio.gather(*(process(entry) for entry in candidates))
        status["phase"] = "complete"
        status["state"] = "completed"
    except asyncio.CancelledError:
        status["phase"] = "cancelled"
        status["state"] = "cancelled"
        status["last_error"] = "refresh cancelled"
        raise
    except Exception as exc:
        status["phase"] = "failed"
        status["state"] = "failed"
        status["last_error"] = f"{type(exc).__name__}: refresh cycle failed"
    finally:
        status["running"] = False
        status["finished_at"] = _now()
        await _write_status_standalone(status)
        await _clear_running_flag()
    return status


async def run_scheduled_cycle() -> Optional[str]:
    """One scheduler tick; defers while bulk import is running or disabled."""
    async with async_session_maker() as db:
        config = await get_cache_refresh_config(db)
        import_flag = (
            await db.execute(
                select(Setting).where(Setting.key == import_service.RUNNING_KEY)
            )
        ).scalar_one_or_none()

    if not config["enabled"] or import_service._is_running_value(
        import_flag.value if import_flag else None
    ):
        status = _empty_status()
        status.update(
            state="skipped",
            phase="deferred",
            started_at=_now(),
            finished_at=_now(),
        )
        await _write_status_standalone(status)
        return None

    job_id = await try_start_refresh()
    if job_id is None:
        return None
    providers = await build_provider_map()
    return await run_refresh_cycle(job_id, providers)


async def _scheduler_loop(interval_seconds: float, stop: asyncio.Event) -> None:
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
            await run_scheduled_cycle()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Cache refresh tick failed (%s)", type(exc).__name__)


def start_scheduler(
    app: Any,
    interval_minutes: Optional[int] = None,
    tick_seconds: Optional[float] = None,
) -> asyncio.Task:
    """Start the refresh loop without blocking startup; injectable tick interval."""
    if tick_seconds is not None:
        interval_seconds = float(tick_seconds)
    else:
        minutes = interval_minutes or app_settings.CACHE_REFRESH_INTERVAL_MINUTES
        interval_seconds = float(minutes) * 60

    stop = asyncio.Event()
    task = asyncio.create_task(
        _scheduler_loop(interval_seconds, stop), name="metadatarr-cache-refresh"
    )
    app.state.cache_refresh_task = task
    app.state.cache_refresh_stop = stop
    return task


async def stop_scheduler(app: Any) -> None:
    """Cancel and await the loop before the database engine is disposed."""
    stop = getattr(app.state, "cache_refresh_stop", None)
    if stop is not None:
        stop.set()
    task = getattr(app.state, "cache_refresh_task", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    app.state.cache_refresh_task = None
    app.state.cache_refresh_stop = None
