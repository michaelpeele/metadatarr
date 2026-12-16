"""Bulk metadata import orchestration (pre-cache the entire library).

The job runs in a FastAPI background task with its own database sessions. No
request-scoped session is kept alive past the response, and status is committed
after every item so ``GET /import/status`` stays observable while the job runs.
"""

import asyncio
import html
import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import metadata as metadata_api
from app.api.v1 import sources as sources_api
from app.core.database import async_session_maker
from app.models import ManualMatch, RegisteredSource, ScanFingerprint, Setting
from app.services.metadata import CacheService
from app.services.providers import PROVIDER_ORDER, load_enabled_providers
from app.services.scan_fingerprint import (
    folder_fingerprint_details,
    get_fingerprint,
    manual_match_count,
    mappings_intact,
    store_fingerprint,
)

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
        "processed": 0,
        "cached": 0,
        "unchanged": 0,
        "skipped": 0,
        "failed": 0,
        "current_item": None,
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
                if "processed" not in stored:
                    status["processed"] = (
                        status["cached"]
                        + status["unchanged"]
                        + status["skipped"]
                        + status["failed"]
                    )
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


_ARTICLES = {"the", "a", "an"}


def _normalize_title(value: str) -> str:
    """Normalize for comparison, dropping a leading or trailing article.

    Dropping articles on both sides makes ``Avengers, The`` (library sort
    style) compare equal to TMDB's ``The Avengers``.
    """
    tokens = re.sub(
        r"[^a-z0-9]+", " ", html.unescape(value or "").lower()
    ).split()
    if len(tokens) > 1 and tokens[0] in _ARTICLES:
        tokens = tokens[1:]
    if len(tokens) > 1 and tokens[-1] in _ARTICLES:
        tokens = tokens[:-1]
    return " ".join(tokens)


def _clean_folder_title(title: str) -> str:
    """Drop a trailing year from a folder name before searching.

    A bare year is the title itself (``1923``, ``1917``): never strip the
    whole title away.
    """
    raw = html.unescape(title or "").strip()
    cleaned = re.sub(r"\s*[(\[]?(?:19|20)\d{2}[)\]]?\s*$", "", raw).strip()
    return cleaned if cleaned else raw


_RELEASE_TOKENS = {
    "2160p", "1080p", "720p", "480p", "4k", "uhd",
    "bluray", "blu-ray", "bdrip", "brrip", "webrip", "web-dl", "webdl", "hdtv",
    "x264", "x265", "h264", "h265", "hevc", "avc",
    "aac", "ac3", "dts", "dolby", "truehd",
    "remux", "extended", "unrated", "imax", "hdr", "hdr10", "dv",
    "proper", "repack", "internal",
}
_RELEASE_TOKEN_PREFIX = re.compile(
    r"^(?:x264|x265|h264|h265|hevc|bluray|blu-ray|web-dl|webdl|aac|ac3|dts|truehd)-",
    re.I,
)
_YEAR_TOKEN = re.compile(r"\(?(?:18|19|20)\d{2}\)?")


def _scene_clean_title(title: str) -> str:
    """Reduce a dotted/underscored release name to its bare title.

    Mirrors Curatarr's TitleQueryParser: separators become spaces and the
    title ends at the first release token or standalone year token.
    """
    tokens = re.sub(r"[._]+", " ", html.unescape(title or "")).split()
    kept = []
    for token in tokens:
        word = token.strip("-")
        low = word.lower()
        if low in _RELEASE_TOKENS or _RELEASE_TOKEN_PREFIX.match(low):
            break
        if kept and _YEAR_TOKEN.fullmatch(low):
            break
        kept.append(word)
    return " ".join(kept).strip(" -")


def _article_inverted(title: str) -> str:
    """Move a trailing article to the front: ``Avengers, The`` → ``The Avengers``."""
    match = re.match(r"^(.*),\s*(The|A|An)\s*$", title or "", re.I) or re.match(
        r"^(.*)\s+(The|A|An)\s*$", title or "", re.I
    )
    if match:
        return f"{match.group(2)} {match.group(1)}".strip()
    return title or ""


def _search_variants(title: str) -> List[str]:
    """Ordered, de-duplicated search queries derived from a folder title."""
    base = _clean_folder_title(title)
    scene = _clean_folder_title(_scene_clean_title(title))
    ordered = [base, _article_inverted(base), scene, _article_inverted(scene)]
    seen = set()
    variants = []
    for variant in ordered:
        key = (variant or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            variants.append(variant.strip())
    return variants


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
    """Search both media types and accept only an exact normalized title match.

    Title equality is article-insensitive and checks ``original_title`` as
    well as ``title``. The folder year first acts as a strict filter; if
    nothing matches, a year-tolerant pass accepts a single exact-title
    candidate within one year (festival/premiere vs release-year drift).
    """
    variants = _search_variants(getattr(item, "title", "") or "")
    if not variants:
        return None
    folder_year = getattr(item, "year", None)

    async def _search(query: str, media_type: str, year: Optional[int]):
        try:
            results = await metadata_api.search_media(
                response=Response(),
                q=query,
                media_type=media_type,
                year=year,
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
                return []
            raise
        return results.candidates

    def _title_matches(candidate: Any, query: str) -> bool:
        wanted = _normalize_title(query)
        if not wanted:
            return False
        for value in (candidate.title, getattr(candidate, "original_title", None)):
            if value and _normalize_title(value) == wanted:
                return True
        return False

    # Strict pass: same behaviour as before, plus article/original-title
    # equality and the derived query variants.
    for query in variants:
        for media_type in ("movie", "tv"):
            for candidate in await _search(query, media_type, folder_year):
                if candidate.provider not in available:
                    continue
                if not _title_matches(candidate, query):
                    continue
                year = _candidate_year(candidate)
                if folder_year and year and int(folder_year) != year:
                    continue
                return candidate.provider, int(candidate.tmdb_id), media_type

    if not folder_year:
        return None

    # Year-tolerant pass: search without the year filter and accept only a
    # single distinct exact-title candidate within one year. Ambiguity
    # (same title, several films) stays unmatched for manual matching.
    acceptable: List[Tuple[str, int, str]] = []
    seen = set()
    for query in variants:
        for media_type in ("movie", "tv"):
            for candidate in await _search(query, media_type, None):
                if candidate.provider not in available:
                    continue
                if not _title_matches(candidate, query):
                    continue
                year = _candidate_year(candidate)
                if year is not None and abs(year - int(folder_year)) > 1:
                    continue
                key = (media_type, int(candidate.tmdb_id))
                if key in seen:
                    continue
                seen.add(key)
                acceptable.append(
                    (candidate.provider, int(candidate.tmdb_id), media_type)
                )
    if len(acceptable) == 1:
        return acceptable[0]
    return None


def _resolve_item_folder(source_base_path: Optional[Any], item: Any) -> Optional[Path]:
    """Resolve ``source_base_path / item.folder_path`` or return ``None``.

    ``None`` (missing/empty base path or missing folder) means the item is
    not eligible for a fingerprint skip and no fingerprint can be stored.
    """
    if not source_base_path:
        return None
    try:
        folder = Path(source_base_path) / item.folder_path
    except (TypeError, ValueError):
        return None
    if not folder.is_dir():
        return None
    return folder


async def _fingerprint_trusted(
    db: AsyncSession,
    source_id: int,
    item: Any,
    folder: Optional[Path],
) -> Optional[Tuple[str, int]]:
    """Return recomputed ``(fingerprint, entry_count)`` only on a trust hit.

    Trust requires a stored non-null fingerprint, an intact mapping count,
    and recomputed details matching both the stored fingerprint and the
    stored entry count. Any miss -- including ``None`` details from a
    vanished entry -- returns ``None`` (never skip).
    """
    row = await get_fingerprint(db, source_id, item.folder_path)
    if row is None or row.fingerprint is None:
        return None
    if not await mappings_intact(db, source_id, row.mapped_count):
        return None
    if folder is None:
        return None
    details = folder_fingerprint_details(folder)
    if details is None:
        return None
    if details[0] != row.fingerprint or details[1] != row.entry_count:
        return None
    return details


async def _store_item_fingerprint(
    db: AsyncSession,
    source_id: int,
    item: Any,
    folder: Optional[Path],
    details: Optional[Tuple[str, int]],
) -> None:
    """Upsert the per-item fingerprint row after a successful outcome.

    No-op unless trustworthy recomputed details are available; details are
    computed now when the caller has not already computed them. Commits so
    the row survives the session close. Never called on failure.
    """
    if details is None and folder is not None:
        details = folder_fingerprint_details(folder)
    if details is None:
        return
    fingerprint, entry_count = details
    mapped_count = await manual_match_count(db, source_id)
    await store_fingerprint(
        db,
        source_id,
        item.folder_path,
        fingerprint,
        entry_count,
        mapped_count,
        None,
    )
    await db.commit()


async def _ensure_auto_match(
    db: AsyncSession,
    source_id: Optional[int],
    item: Any,
    media_type: str,
    tmdb_id: int,
) -> None:
    """Persist a manual match for a confident auto-match, if absent.

    Only called after ``_find_confident_match`` accepts an exact
    normalized title (+ year when present). Existing rows for the same
    folder are left untouched; a race losing the unique constraint is
    treated as already matched.
    """
    if source_id is None or getattr(item, "matched", False):
        return
    folder_path = getattr(item, "folder_path", None)
    if not folder_path:
        return
    existing = (
        await db.execute(
            select(ManualMatch).where(
                ManualMatch.source_id == source_id,
                ManualMatch.media_type == media_type,
                ManualMatch.local_folder_path == folder_path,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return
    db.add(
        ManualMatch(
            source_id=source_id,
            media_type=media_type,
            local_title=getattr(item, "title", folder_path),
            local_year=getattr(item, "year", None),
            local_folder_path=folder_path,
            tmdb_id=int(tmdb_id),
            matched_by="bulk_import",
        )
    )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()


async def _import_one(
    item: Any,
    providers: ProviderMap,
    available: List[str],
    source_id: Optional[int] = None,
    full: bool = False,
    source_base_path: Optional[Any] = None,
) -> str:
    """Cache one item. Returns 'cached', 'skipped' or 'unchanged'."""
    if not available:
        return "skipped"

    item_folder = _resolve_item_folder(source_base_path, item)
    recomputed: Optional[Tuple[str, int]] = None
    auto_matched = False

    async with async_session_maker() as db:
        cache = CacheService(db)

        # Fingerprint trust only proves the folder is unchanged; for an
        # unmatched item it must not skip the auto-match pass below.
        if (
            not full
            and item.matched
            and source_id is not None
            and item_folder is not None
        ):
            if await _fingerprint_trusted(db, source_id, item, item_folder) is not None:
                return "unchanged"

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
            auto_matched = True

        # Persist the confident match before the cache check so repeated
        # full runs still fill the wall, and so a later provider failure
        # does not lose the mapping.
        if auto_matched:
            await _ensure_auto_match(db, source_id, item, media_type, tmdb_id)

        if await cache.get_cached_metadata(media_type, tmdb_id, provider):
            if source_id is not None and item_folder is not None:
                await _store_item_fingerprint(db, source_id, item, item_folder, recomputed)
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
        if source_id is not None and item_folder is not None:
            await _store_item_fingerprint(db, source_id, item, item_folder, recomputed)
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

        items: list[tuple[int, Any, Optional[str]]] = []
        for source in sources:
            # Identical scan to GET /sources/{id}/items with all/all.
            scanned = await sources_api.scan_source_items(
                source.id, media_type="all", filter="all", full=full
            )
            items.extend(
                (source.id, item, source.base_path) for item in scanned.items
            )

        status["total"] = len(items)
        status["phase"] = "importing"
        await _write_status_standalone(status)

        available = [
            provider
            for provider in PROVIDER_ORDER
            if provider in enabled and providers.get(provider) is not None
        ]

        async def process(source_id: int, item: Any, source_base_path: Optional[Any]) -> None:
            async with semaphore:
                outcome = "skipped"
                async with counter_lock:
                    status["current_item"] = getattr(item, "title", None) or getattr(
                        item, "folder_path", None
                    )
                    status["processed"] = (
                        status["cached"]
                        + status["unchanged"]
                        + status["skipped"]
                        + status["failed"]
                        + 1
                    )
                    await _write_status_standalone(status)
                try:
                    outcome = await _import_one(
                        item,
                        providers,
                        available,
                        source_id=source_id,
                        full=full,
                        source_base_path=source_base_path,
                    )
                except Exception as exc:  # continue past per-item failures
                    async with counter_lock:
                        status["failed"] += 1
                        status["processed"] = (
                            status["cached"]
                            + status["unchanged"]
                            + status["skipped"]
                            + status["failed"]
                        )
                        status["last_error"] = f"{type(exc).__name__}: {exc}"
                        await _write_status_standalone(status)
                    return
                async with counter_lock:
                    status[outcome] += 1
                    status["processed"] = (
                        status["cached"]
                        + status["unchanged"]
                        + status["skipped"]
                        + status["failed"]
                    )
                    await _write_status_standalone(status)

        await asyncio.gather(
            *(
                process(source_id, item, source_base_path)
                for source_id, item, source_base_path in items
            )
        )

        # Auto-matches are written concurrently above; refresh every stored
        # mapped_count after all items finish so the intact guard matches the
        # final live match count on the next run.
        async with async_session_maker() as refresh_db:
            for source_id in {source_id for source_id, _, _ in items}:
                live_mapped = await manual_match_count(refresh_db, source_id)
                rows = (
                    await refresh_db.execute(
                        select(ScanFingerprint).where(
                            ScanFingerprint.source_id == source_id,
                            ScanFingerprint.fingerprint.isnot(None),
                        )
                    )
                ).scalars()
                for row in rows:
                    row.mapped_count = live_mapped
            await refresh_db.commit()

        status["phase"] = "complete"
        status["state"] = "completed"
        status["current_item"] = None
        status["processed"] = (
            status["cached"] + status["unchanged"] + status["skipped"] + status["failed"]
        )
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
