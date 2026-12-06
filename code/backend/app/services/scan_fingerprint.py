"""Pure helpers for fingerprinting a folder's entries into a SHA256 hex string.

The digest covers every entry's name, size and nanosecond mtime, so a scan can
skip a folder it has already imported when nothing inside it changed. Entries are
hashed in name order, so the result does not depend on filesystem listing order.

No database, no scanning, no recursion: this module only hashes what it is given.
"""

import hashlib
from pathlib import Path
from typing import Iterable, Optional, Tuple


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
    collected = []
    for entry in folder.iterdir():
        if entry.name.startswith("."):
            continue
        stat = stat_entry(entry)
        if stat is None:
            return None
        collected.append(stat)
    return fingerprint_entries(collected)