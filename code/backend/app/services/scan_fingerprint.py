"""Pure helpers for fingerprinting a folder's entries into a SHA256 hex string.

The digest covers every entry's name, size and nanosecond mtime, so a scan can
skip a folder it has already imported when nothing inside it changed. Entries are
hashed in name order, so the result does not depend on filesystem listing order.

The pure helpers stay DB-free (no database, no scanning, no recursion): they
only hash what they are given. The async store helpers at the end of this
module are the DB-aware counterpart and require an ``AsyncSession``.
"""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional, Tuple

from sqlalchemy import func, select

from app.models import ManualMatch, ScanFingerprint


def fingerprint_entries(entries: Iterable[Tuple[str, int, int]]) -> str:
    """Return the SHA256 hex digest of ``(name, size, mtime_ns)`` entries.

    Entries are sorted by name so the digest is stable regardless of input
    order. Each entry is encoded as ``name NUL size NUL mtime_ns newline`` in
    UTF-8; the NUL separators keep fields from colliding.
    """
    digest = hashlib.sha256()
    for name, size, mtime_ns in sorted(entries, key=lambda entry: entry[0]):
        digest.update(f"{name}\x00{size}\x00{mtime_ns}\n".encode("utf-8"))
    return digest.hexdigest()


def stat_entry(path: Path) -> Optional[Tuple[str, int, int]]:
    """Return ``(name, size, mtime_ns)`` for ``path`` without following symlinks.

    Symlinked entries are measured as links, never followed. Returns ``None`` on
    any ``OSError`` (for example the entry vanished mid-scan); never raises.
    """
    try:
        stat = path.stat(follow_symlinks=False)
    except OSError:
        return None
    return (path.name, stat.st_size, stat.st_mtime_ns)


def folder_fingerprint(folder: Path) -> Optional[str]:
    """Fingerprint the immediate entries of ``folder``; no recursion.

    Hidden entries whose name starts with ``.`` are skipped to match
    ``sources.py`` scan behavior. Returns ``None`` if any entry cannot be
    stat-ed (it vanished mid-scan).
    """
    details = folder_fingerprint_details(folder)
    if details is None:
        return None
    return details[0]


def folder_fingerprint_details(folder: Path) -> Optional[Tuple[str, int]]:
    """Return ``(fingerprint_hex, entry_count)`` for ``folder``'s immediate entries.

    One enumeration in a single place (this helper owns the hidden-entry
    skip rule, ``name.startswith(".")``) returns both the digest and the
    number of immediate non-hidden entries it covered, so callers never
    re-enumerate with a second divergent rule. Returns ``None`` if the
    folder cannot be listed or any entry cannot be stat-ed (it vanished
    mid-scan); never raises.
    """
    collected = []
    try:
        iterator = folder.iterdir()
    except OSError:
        return None
    try:
        for entry in iterator:
            if entry.name.startswith("."):
                continue
            stat = stat_entry(entry)
            if stat is None:
                return None
            collected.append(stat)
    except OSError:
        return None
    return fingerprint_entries(collected), len(collected)


# ---------------------------------------------------------------------------
# Database helpers
#
# Separation choice: the pure functions above stay DB-free so fingerprinting
# works without a live session; the async helpers below are the only
# DB-aware part of this module and require an AsyncSession. Callers own the
# transaction: none of these helpers commit.
# ---------------------------------------------------------------------------


async def get_fingerprint(db, source_id, folder_key) -> Optional[ScanFingerprint]:
    """Return the stored fingerprint row for ``(source_id, folder_key)``.

    Returns ``None`` when no row exists. A returned row is not by itself
    trustworthy: trust requires the row to exist AND
    ``mappings_intact(db, source_id, row.mapped_count)`` AND either the
    dir_mtime path (the folder's current ``st_mtime`` equals ``dir_mtime``
    within 1e-6) or the fingerprint path (the recomputed hash equals the
    stored ``fingerprint`` AND the recomputed entry count equals the stored
    ``entry_count``). Per-item rows use ``dir_mtime=None``, so only the
    fingerprint path can ever trust them.
    """
    result = await db.execute(
        select(ScanFingerprint).where(
            ScanFingerprint.source_id == source_id,
            ScanFingerprint.folder_key == folder_key,
        )
    )
    return result.scalar_one_or_none()


async def store_fingerprint(
    db, source_id, folder_key, fingerprint, entry_count, mapped_count, dir_mtime
) -> ScanFingerprint:
    """Upsert the fingerprint row for ``(source_id, folder_key)``.

    Updates the existing row's ``fingerprint``, ``entry_count``,
    ``mapped_count`` and ``dir_mtime``, or inserts a new row with those
    fields; either way ``updated_at`` is set to now. Does NOT commit -- the
    caller owns the transaction.

    Store rules (enforced by callers, documented here):

    - Store only after a successful scan: the root row (``folder_key=""``,
      ``dir_mtime`` = root ``st_mtime``) at the end of a successful full
      scan, or a per-item row only after the item was processed without
      failure. Per-item rows use ``dir_mtime=None``.
    - On failure store nothing for that folder, and never delete an
      existing row here: a stale row stays in place and its count/mtime
      mismatch distrusts it later.
    - ``mapped_count`` is the ``ManualMatch`` count for the source at store
      time, used by the intact guard.

    Trust in a stored row requires the row to exist AND
    ``mappings_intact(...)`` AND (dir_mtime path: mtime equal within 1e-6)
    OR (fingerprint path: recomputed hash equal AND ``entry_count`` equal).
    """
    existing = await get_fingerprint(db, source_id, folder_key)
    now = datetime.utcnow()
    if existing is None:
        row = ScanFingerprint(
            source_id=source_id,
            folder_key=folder_key,
            fingerprint=fingerprint,
            entry_count=entry_count,
            mapped_count=mapped_count,
            dir_mtime=dir_mtime,
            updated_at=now,
        )
        db.add(row)
        return row

    existing.fingerprint = fingerprint
    existing.entry_count = entry_count
    existing.mapped_count = mapped_count
    existing.dir_mtime = dir_mtime
    existing.updated_at = now
    return existing


async def manual_match_count(db, source_id) -> int:
    """Return the live ``ManualMatch`` count for ``source_id``.

    Single count query (``SELECT count(*) FROM ManualMatch WHERE
    source_id = ?``) shared by ``mappings_intact`` and store-time callers,
    so both compare against the same semantics.
    """
    result = await db.execute(
        select(func.count())
        .select_from(ManualMatch)
        .where(ManualMatch.source_id == source_id)
    )
    return result.scalar_one()


async def mappings_intact(db, source_id, mapped_count) -> bool:
    """Return True only when the live match count equals ``mapped_count``.

    Compares ``mapped_count`` to ``manual_match_count(db, source_id)`` with
    one count query. A ``None`` stored value yields ``False`` (distrust: no
    trustworthy baseline).

    Part of the trust check: a stored fingerprint row may be trusted only
    when the row exists AND this guard passes AND (dir_mtime path: mtime
    equal within 1e-6) OR (fingerprint path: recomputed hash equal AND
    ``entry_count`` equal). Per-item rows use ``dir_mtime=None``, so only
    the fingerprint path can trust them.
    """
    if mapped_count is None:
        return False

    return await manual_match_count(db, source_id) == mapped_count
