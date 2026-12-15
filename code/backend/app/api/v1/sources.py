from fastapi import APIRouter, Depends, HTTPException, status, Query, Path
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from pydantic import BaseModel, Field, field_validator
from typing import Annotated, List, Optional
from datetime import datetime
from pathlib import PurePosixPath
from pathlib import Path as FilePath
import re
import os

from app.core.database import get_db
from app.core.security import get_current_api_key
from app.core.validation import (
    MAX_FOLDER_PATH_LENGTH,
    MAX_ID,
    ensure_non_blank,
)
from app.models import RegisteredSource, ManualMatch, CachedMetadata
from app.services.metadata import TMDB_IMAGE_BASE_URL
import json
from app.services.scan_fingerprint import (
    fingerprint_entries,
    get_fingerprint,
    mappings_intact,
    stat_entry,
    store_fingerprint,
)

router = APIRouter()

class SourceBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    source_type: str = Field(..., pattern="^(curatarr|splitarr|manual|plex)$")
    base_path: str = Field(..., min_length=1, max_length=MAX_FOLDER_PATH_LENGTH)
    host_path: Optional[str] = Field(None, max_length=MAX_FOLDER_PATH_LENGTH)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return ensure_non_blank(value, "name")

    @field_validator("base_path")
    @classmethod
    def validate_base_path(cls, value: str) -> str:
        return ensure_non_blank(value, "base_path")


class SourceCreate(SourceBase):
    pass


class SourceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    base_path: Optional[str] = Field(None, min_length=1, max_length=MAX_FOLDER_PATH_LENGTH)
    host_path: Optional[str] = Field(None, min_length=1, max_length=MAX_FOLDER_PATH_LENGTH)
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return ensure_non_blank(value, "name")

    @field_validator("base_path")
    @classmethod
    def validate_base_path(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return ensure_non_blank(value, "base_path")

    @field_validator("host_path")
    @classmethod
    def validate_host_path(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return ensure_non_blank(value, "host_path")

class SourceResponse(SourceBase):
    id: int
    is_active: bool
    registered_at: datetime
    last_scanned_at: Optional[datetime]
    
    class Config:
        from_attributes = True

class SourceItem(BaseModel):
    id: str  # folder name (unique within source)
    title: str
    folder_path: str  # relative path from base_path
    year: Optional[int] = None
    matched: bool = False
    match_id: Optional[int] = None
    tmdb_id: Optional[int] = None
    poster_path: Optional[str] = None
    media_type: Optional[str] = None

class SourceItemsResponse(BaseModel):
    source_id: int
    source_name: str
    total_items: int
    matched_count: int
    unmatched_count: int
    items: List[SourceItem]

class SourceDetailResponse(SourceResponse):
    match_count: int = 0


class SourceFolderEntry(BaseModel):
    name: str
    path: str  # relative to the source base_path


class SourceFoldersResponse(BaseModel):
    source_id: int
    path: str
    folders: List[SourceFolderEntry]

@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def register_source(
    source: SourceCreate,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Register a new media source (Curatarr, Splitarr, etc.)."""
    # Check for duplicate name
    existing = await db.execute(
        select(RegisteredSource).where(RegisteredSource.name == source.name)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Source with name '{source.name}' already exists"
        )
    
    new_source = RegisteredSource(**source.model_dump())
    db.add(new_source)
    await db.commit()
    await db.refresh(new_source)
    
    return new_source

@router.get("", response_model=List[SourceResponse])
async def list_sources(
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """List all registered sources."""
    result = await db.execute(
        select(RegisteredSource).order_by(RegisteredSource.registered_at.desc())
    )
    return result.scalars().all()

@router.get("/{source_id}", response_model=SourceDetailResponse)
async def get_source(
    source_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Get a source with match count."""
    result = await db.execute(
        select(RegisteredSource)
        .options(selectinload(RegisteredSource.matches))
        .where(RegisteredSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    return SourceDetailResponse(
        **source.__dict__,
        match_count=len(source.matches)
    )

@router.patch("/{source_id}", response_model=SourceResponse)
async def update_source(
    source_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    source_update: SourceUpdate,
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Update a registered source."""
    result = await db.execute(
        select(RegisteredSource).where(RegisteredSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    update_data = source_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(source, field, value)
    
    await db.commit()
    await db.refresh(source)
    return source


def _parse_year_from_name(name: str) -> Optional[int]:
    """Try to extract a 4-digit year from a folder name.

    A canonical ``(Year)`` suffix wins over an earlier year-like token in
    the title itself (``Blade Runner 2049 (2017)`` → 2017). A bare year is
    the title, not a year (``1883``, ``1923`` → None).
    """
    text = (name or "").strip()
    if not text or re.fullmatch(r"(?:18|19|20)\d{2}", text):
        return None
    match = re.search(r"\((\d{4})\)\s*$", text)
    if match and text[: match.start()].strip(" .[]()"):
        year = int(match.group(1))
        return year if 1900 <= year <= 2099 else None
    # Trailing year like "Movie Name 2023" (but not the whole name).
    match = re.search(r"\b((?:19|20)\d{2})\b$", text)
    if match and text[: match.start()].strip(" .[]()"):
        return int(match.group(1))
    # Scene/dot names: "Movie.1999.1080p…"
    match = re.search(r"\.((?:19|20)\d{2})[\.\s]", text)
    if match:
        return int(match.group(1))
    match = re.search(r"[(\.\s]((?:19|20)\d{2})[)\.\s]", text)
    if match:
        return int(match.group(1))
    return None


async def scan_source_items(
    source_id: int,
    media_type: str = "all",
    filter: str = "all",
    db: Optional[AsyncSession] = None,
    full: bool = False,
) -> SourceItemsResponse:
    """Scan one source and cross-reference its folders with manual matches.

    Shared by ``GET /sources/{id}/items`` and the bulk import service so both
    enumerate the library with exactly the same rules.
    """
    owns_session = db is None
    if owns_session:
        from app.core.database import async_session_maker

        db = async_session_maker()

    try:
        result = await db.execute(
            select(RegisteredSource).where(RegisteredSource.id == source_id)
        )
        source = result.scalar_one_or_none()
        if not source:
            raise HTTPException(status_code=404, detail="Source not found")
    
        base_path = FilePath(source.base_path)

        # Root dir_mtime fast path: when a stored root fingerprint row exists,
        # the source root mtime is unchanged (within 1e-6) and the stored
        # mapped_count still matches the live ManualMatch count, no top-level
        # entry can have been added, removed, or renamed -- which is all this
        # scan reads. Skip listing entirely and build items from DB matches
        # only via the DB-only branch below (disk_items stays empty). Any
        # doubt (no row, dir_mtime None or different, stat failure, match
        # count differs) falls through to the full scan unchanged.
        #
        # A hit is only taken when DB-only reconstruction is provably the
        # same item list the full scan would return: the stored entry_count
        # must equal the stored mapped_count (comparing two stored values
        # needs no listing, unlike counting current entries) and every match
        # must reconstruct exactly as a matched disk item would -- its
        # ``local_folder_path`` is exactly its folder key (last component,
        # no prefix), its ``local_title`` equals that key, and its
        # ``local_year`` equals the year parsed from that key. Otherwise a
        # hit would silently rename matched items to their stored titles
        # and drop unmatched disk folders. Matches loaded for this check
        # are reused below. ``full=True`` skips this check entirely, so
        # the scan below always lists the directory and still refreshes
        # the stored root row at the end.
        fast_path = False
        matches: Optional[List[ManualMatch]] = None
        stored_root = await get_fingerprint(db, source_id, "")
        if not full and stored_root is not None and stored_root.dir_mtime is not None:
            try:
                current_mtime = FilePath(source.base_path).stat().st_mtime
            except OSError:
                current_mtime = None
            if (
                current_mtime is not None
                and abs(stored_root.dir_mtime - current_mtime) < 1e-6
                and stored_root.entry_count == stored_root.mapped_count
                and await mappings_intact(db, source_id, stored_root.mapped_count)
            ):
                match_result = await db.execute(
                    select(ManualMatch).where(
                        ManualMatch.source_id == source_id
                    )
                )
                matches = match_result.scalars().all()
                reconstructable = len(matches) == stored_root.mapped_count
                if reconstructable:
                    for m in matches:
                        folder_key = (
                            m.local_folder_path.rstrip('/').split('/')[-1]
                        )
                        if not (
                            m.local_folder_path == folder_key
                            and m.local_title == folder_key
                            and m.local_year
                            == _parse_year_from_name(folder_key)
                        ):
                            reconstructable = False
                            break
                if reconstructable:
                    fast_path = True

        # Scan filesystem
        disk_items: List[SourceItem] = []
        # Root fingerprint inputs, captured only on the successful full-scan
        # path. ``root_fingerprint_ready`` stays False (store nothing) when the
        # base path is missing/not a directory, the root stat fails, an entry
        # vanishes mid-scan, or the dir_mtime fast path above hits.
        root_mtime: Optional[float] = None
        entry_count: int = 0
        root_fingerprint: Optional[str] = None
        root_fingerprint_ready: bool = False
        if not fast_path and base_path.exists() and base_path.is_dir():
            try:
                root_mtime = base_path.stat().st_mtime
            except OSError:
                root_mtime = None

            try:
                entries = sorted(os.listdir(str(base_path)))
            except PermissionError:
                entries = []
        
            fingerprint_parts = []
            fingerprint_ok = root_mtime is not None
            for entry in entries:
                entry_path = base_path / entry
                # Only include directories (skip files like .DS_Store)
                if entry_path.is_dir() and not entry.startswith('.'):
                    year = _parse_year_from_name(entry)
                    disk_items.append(SourceItem(
                        id=entry,
                        title=entry,
                        folder_path=entry,
                        year=year,
                        matched=False,
                    ))
                    entry_count += 1
                    if fingerprint_ok:
                        stat = stat_entry(entry_path)
                        if stat is None:
                            fingerprint_ok = False
                        else:
                            fingerprint_parts.append(stat)
            if fingerprint_ok:
                root_fingerprint = fingerprint_entries(fingerprint_parts)
                root_fingerprint_ready = True
    
        # Get all matches for this source (already loaded above when the
        # fast-path check needed to verify DB-only reconstruction).
        if matches is None:
            match_result = await db.execute(
                select(ManualMatch).where(ManualMatch.source_id == source_id)
            )
            matches = match_result.scalars().all()
        mapped_count = len(matches)
    
        # Build lookup by folder path
        match_by_folder = {}
        for m in matches:
            # Normalize: use the last component of the path as folder key
            folder_key = m.local_folder_path.rstrip('/').split('/')[-1]
            match_by_folder[folder_key] = m
    
        # Poster lookup: batched by distinct tmdb_id (media_type filter in
        # Python) so large libraries stay under SQLite expression limits.
        poster_by_key = {}
        matched_ids = {m.tmdb_id for m in matches if m.tmdb_id}
        wanted_keys = {
            (m.media_type, m.tmdb_id) for m in matches if m.tmdb_id
        }
        if matched_ids:
            poster_result = await db.execute(
                select(CachedMetadata).where(
                    CachedMetadata.tmdb_id.in_(matched_ids)
                )
            )
            for cached in poster_result.scalars().all():
                if (cached.media_type, cached.tmdb_id) not in wanted_keys:
                    continue
                try:
                    payload = json.loads(cached.raw_json)
                except (TypeError, ValueError):
                    continue
                raw_poster = payload.get("poster_path")
                if not raw_poster:
                    continue
                if cached.provider == "tmdb":
                    if raw_poster.startswith(("http://", "https://")):
                        url = raw_poster
                    else:
                        url = f"{TMDB_IMAGE_BASE_URL}/w500{raw_poster}"
                else:
                    url = raw_poster
                poster_by_key[(cached.media_type, cached.tmdb_id, cached.provider)] = url

        def _poster_for(match) -> Optional[str]:
            # ManualMatch has no provider column; cached rows are keyed by
            # provider, so prefer tmdb then any other provider for the id.
            for provider in ("tmdb", "tvdb", "omdb", "anilist"):
                url = poster_by_key.get((match.media_type, match.tmdb_id, provider))
                if url:
                    return url
            return None

        # Cross-reference disk items with matches
        for item in disk_items:
            if item.id in match_by_folder:
                m = match_by_folder[item.id]
                item.matched = True
                item.match_id = m.id
                item.tmdb_id = m.tmdb_id
                item.media_type = m.media_type
                item.poster_path = _poster_for(m)
                # Remove the matched entry from lookup so we can add unmatched DB-only entries
                del match_by_folder[item.id]
    
        # Add any matches that don't have a corresponding disk item (stale / remote-only)
        for folder_key, m in match_by_folder.items():
            disk_items.append(SourceItem(
                id=folder_key,
                title=m.local_title,
                folder_path=m.local_folder_path,
                year=m.local_year,
                matched=True,
                match_id=m.id,
                tmdb_id=m.tmdb_id,
                media_type=m.media_type,
                poster_path=_poster_for(m),
            ))
    
        # Apply media_type filter
        if media_type != 'all':
            disk_items = [
                i for i in disk_items
                if (i.media_type == media_type or i.media_type is None)
            ]
    
        # Apply match filter
        if filter == 'matched':
            disk_items = [i for i in disk_items if i.matched]
        elif filter == 'unmatched':
            disk_items = [i for i in disk_items if not i.matched]
    
        matched_count = sum(1 for i in disk_items if i.matched)
        unmatched_count = sum(1 for i in disk_items if not i.matched)

        source.last_scanned_at = datetime.utcnow()
        if root_fingerprint_ready:
            await store_fingerprint(
                db,
                source_id,
                "",
                root_fingerprint,
                entry_count,
                mapped_count,
                root_mtime,
            )
        await db.commit()

        return SourceItemsResponse(
            source_id=source_id,
            source_name=source.name,
            total_items=len(disk_items),
            matched_count=matched_count,
            unmatched_count=unmatched_count,
            items=disk_items,
        )
    finally:
        if owns_session:
            await db.close()


@router.get("/{source_id}/items", response_model=SourceItemsResponse)
async def list_source_items(
    source_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    media_type: str = Query("movie", pattern="^(movie|tv|all)$"),
    filter: str = Query("all", pattern="^(all|matched|unmatched)$"),
    full: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Scan a source's filesystem and return media items with match status."""
    return await scan_source_items(
        source_id, media_type=media_type, filter=filter, db=db, full=full
    )


@router.get("/{source_id}/folders", response_model=SourceFoldersResponse)
async def list_source_folders(
    source_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    path: str = Query("", max_length=MAX_FOLDER_PATH_LENGTH),
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """List a source folder's immediate subfolders for the folder tree view.

    ``path`` is relative to the source ``base_path`` and must stay inside it.
    Hidden entries and files are skipped, matching the item scan rules.
    """
    result = await db.execute(
        select(RegisteredSource).where(RegisteredSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    relative = PurePosixPath(path.strip()) if path.strip() else PurePosixPath()
    if relative.is_absolute() or ".." in relative.parts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Folder path must stay inside the source root"
        )

    target = FilePath(source.base_path)
    for part in relative.parts:
        target = target / part
    if not target.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")

    try:
        entries = sorted(os.listdir(str(target)), key=str.casefold)
    except (PermissionError, FileNotFoundError):
        entries = []

    folders: List[SourceFolderEntry] = []
    for entry in entries:
        if entry.startswith("."):
            continue
        if not (target / entry).is_dir():
            continue
        folders.append(SourceFolderEntry(name=entry, path=str(relative / entry)))

    return SourceFoldersResponse(
        source_id=source_id,
        path="" if not relative.parts else str(relative),
        folders=folders,
    )


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    db: AsyncSession = Depends(get_db),
    current_key: str = Depends(get_current_api_key)
):
    """Delete a source and all its matches."""
    result = await db.execute(
        select(RegisteredSource).where(RegisteredSource.id == source_id)
    )
    source = result.scalar_one_or_none()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    
    await db.delete(source)
    await db.commit()
    return None