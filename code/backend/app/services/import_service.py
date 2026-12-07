"""Bulk metadata import orchestration (pre-cache the entire library).

The job runs in a FastAPI background task with its own database sessions. No
request-scoped session is kept alive past the response, and status is committed
after every item so ``GET /import/status`` stays observable while the job runs.
"""

import asyncio
import json
import re
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import metadata as metadata_api
from app.api.v1 import sources as sources_api
from app.core.database import async_session_maker
from app.models import RegisteredSource, ScanFingerprint, Setting
from app.services.metadata import CacheService
from app.services.providers import PROVIDER_ORDER, load_enabled_providers
from app.services.scan_fingerprint import get_fingerprint

RUNNING_KEY = "bulk_import_running"
STATUS_KEY = "bulk_import_status"
MAX_CONCURRENCY = 4
FAILED_SEARCH_RETRY_AFTER_HOURS = 24

ProviderMap = Dict[str, Any]


def _now() -> str:
    return datetime.utcnow().isoformat()


def _empty_status() -> Dict[str, Any]:
    return {
        "job_id": None,
        "state": "idle",
        "running": False,
        "phase": "idle",
        "total": 0,
        "cached": 0,
        "unchanged": 0,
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


async def get_status(db: AsyncSession) -> Dict[str, Any]:
    """Read the persisted status row, filling in fields missing from older rows."""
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


async def try_start_import() -> Optional[str]:
    """Atomically check-and-set the running guard; return a job id or None."""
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


def _normalize_title(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def _clean_folder_title(title: str) -> str:
    """Drop a trailing year from a folder name before searching."""
    return re.sub(r"\s*[(\[]?(?:19|20)\d{2}[)\]]?\s*$", "", title or "").strip()


def _candidate_year(candidate: Any) -> Optional[int]:
    for field in ("release_date", "first_air_date"):
        value = getattr(candidate, field, None)
        if value and len(str(value)) >= 4 and str(value)[:4].isdigit():
            return int(str(value)[:4])
    return None


async def _find_confident_match(
    item: Any,
    providers: ProviderMap,
    available: List[str],
    db: AsyncSession,
) -> Optional[Tuple[str, int, str]]:
    """Search both media types and accept only an exact normalized title match."""
    title = _clean_folder_title(item.title)
    if not title:
        return None

    for media_type in ("movie", "tv"):
        try:
            results = await metadata_api.search_media(
                q=title,
                media_type=media_type,
                year=item.year,
                page=1,
                provider="all",
                db=db,
                tmdb=providers.get("tmdb"),
                tvdb=providers.get("tvdb"),
                omdb=providers.get("omdb"),
                anilist=providers.get("anilist"),
            )
        except HTTPException as exc:
            # A provider resolver that degrades to 503 must not abort the run.
            if exc.status_code == 503:
                continue
            raise

        for candidate in results.candidates:
            if candidate.provider not in available:
                continue
            if _normalize_title(candidate.title or "") != _normalize_title(title):
                continue
            year = _candidate_year(candidate)
            if item.year and year and int(item.year) != year:
                continue
            return candidate.provider, int(candidate.tmdb_id), media_type
    return None


async def _import_one(
    item: Any,
    providers: ProviderMap,
    available: List[str],
    source_id: Optional[int] = None,
    full: bool = False,
) -> str:
    """Cache one item. Returns 'cached' or 'skipped'."""
    if not available:
        return "skipped"

    async with async_session_maker() as db:
        cache = CacheService(db)

        if item.matched and item.tmdb_id and item.media_type in ("movie", "tv"):
            media_type = item.media_type
            tmdb_id = int(item.tmdb_id)
            provider = available[0]
        else:
            if not full and source_id is not None:
                existing = await get_fingerprint(db, source_id, item.folder_path)
                if (
                    existing is not None
                    and existing.last_attempt_at is not None
                    and datetime.utcnow() - existing.last_attempt_at
                    < timedelta(hours=FAILED_SEARCH_RETRY_AFTER_HOURS)
                ):
                    return "skipped"

            match = await _find_confident_match(item, providers, available, db)
            if match is None:
                if source_id is not None:
                    existing = await get_fingerprint(db, source_id, item.folder_path)
                    if existing is None:
                        db.add(
                            ScanFingerprint(
                                source_id=source_id,
                                folder_key=item.folder_path,
                                fingerprint=None,
                                entry_count=None,
                                mapped_count=None,
                                dir_mtime=None,
                                last_attempt_at=datetime.utcnow(),
                            )
                        )
                    else:
                        existing.last_attempt_at = datetime.utcnow()
                    await db.commit()
                return "skipped"
            provider, tmdb_id, media_type = match

        if await cache.get_cached_metadata(media_type, tmdb_id, provider):
            return "skipped"

        provider_service = providers.get(provider)
        if provider_service is None:
            return "skipped"

        # Same sequence used by GET /metadata/{tmdb_id}: details + images, cached
        # under the provider identity so later detail requests are hits.
        details = dict(await provider_service.get_details(tmdb_id, media_type))
        images = await provider_service.get_images(tmdb_id, media_type)
        details["images"] = images
        details["provider"] = provider
        await cache.set_cached_metadata(media_type, tmdb_id, provider, details)
        return "cached"


async def run_bulk_import(job_id: str, providers: ProviderMap, full: bool = False) -> Dict[str, Any]:
    """Background task: scan every source and pre-cache each item."""
    status = _empty_status()
    status.update(
        job_id=job_id,
        state="running",
        running=True,
        phase="scanning",
        started_at=_now(),
    )
    await _write_status_standalone(status)
    semaphore = asyncio.Semaphore(MAX_CONCURRENCY)
    counter_lock = asyncio.Lock()

    try:
        async with async_session_maker() as db:
            sources_result = await db.execute(
                select(RegisteredSource).order_by(RegisteredSource.id)
            )
            sources = sources_result.scalars().all()
            enabled = await load_enabled_providers(db)

        items: list[tuple[int, Any]] = []
        for source in sources:
            # Identical scan to GET /sources/{id}/items with all/all.
            scanned = await sources_api.scan_source_items(
                source.id, media_type="all", filter="all", full=full
            )
            items.extend((source.id, item) for item in scanned.items)

        status["total"] = len(items)
        status["phase"] = "importing"
        await _write_status_standalone(status)

        available = [
            provider
            for provider in PROVIDER_ORDER
            if provider in enabled and providers.get(provider) is not None
        ]

        async def process(source_id: int, item: Any) -> None:
            async with semaphore:
                outcome = "skipped"
                try:
                    outcome = await _import_one(
                        item, providers, available, source_id=source_id, full=full
                    )
                except Exception as exc:  # continue past per-item failures
                    async with counter_lock:
                        status["failed"] += 1
                        status["last_error"] = f"{type(exc).__name__}: {exc}"
                        await _write_status_standalone(status)
                    return
                async with counter_lock:
                    status[outcome] += 1
                    await _write_status_standalone(status)

        await asyncio.gather(*(process(source_id, item) for source_id, item in items))

        status["phase"] = "complete"
        status["state"] = "completed"
    except Exception as exc:  # whole-run failure still clears the guard
        status["phase"] = "failed"
        status["state"] = "failed"
        status["last_error"] = f"{type(exc).__name__}: {exc}"
    finally:
        status["running"] = False
        status["finished_at"] = _now()
        await _write_status_standalone(status)
        await _clear_running_flag()
    return status


async def _write_status_standalone(status: Dict[str, Any]) -> None:
    async with async_session_maker() as db:
        await _write_status(db, status)


async def _clear_running_flag() -> None:
    async with async_session_maker() as db:
        await _set_running(db, False)
