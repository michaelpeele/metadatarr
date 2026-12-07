from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from app.api.v1.sources import scan_source_items
from app.models import ManualMatch, RegisteredSource, ScanFingerprint
from app.services.scan_fingerprint import (
    get_fingerprint,
    mappings_intact,
    store_fingerprint,
)


async def _seed_source(db):
    source = RegisteredSource(
        name="Fingerprint Store Source",
        source_type="manual",
        base_path="/tmp/metadatarr-fingerprint-store-source",
    )
    db.add(source)
    await db.commit()
    return source.id


async def _seed_match(db, source_id, local_folder_path, tmdb_id=101):
    match = ManualMatch(
        source_id=source_id,
        media_type="movie",
        local_title="Stub Title",
        local_year=2020,
        local_folder_path=local_folder_path,
        tmdb_id=tmdb_id,
    )
    db.add(match)
    await db.commit()
    return match.id


async def _stored_mapped_count(db, source_id, folder_key):
    row = await get_fingerprint(db, source_id, folder_key)
    assert row is not None
    return row.mapped_count


def test_upsert_same_key_keeps_one_row_with_updated_values(run_db):
    async def exercise(db):
        source_id = await _seed_source(db)

        await store_fingerprint(db, source_id, "", "a" * 64, 3, 0, 111.5)
        await db.commit()

        first = await get_fingerprint(db, source_id, "")
        assert first is not None
        first_updated_at = first.updated_at
        # Backdate so a fresh updated_at on the second call is deterministic
        # rather than depending on clock resolution between the two calls.
        first.updated_at = datetime(2000, 1, 1)
        await db.flush()

        await store_fingerprint(db, source_id, "", "b" * 64, 5, 2, 222.5)
        await db.commit()

        row = await get_fingerprint(db, source_id, "")
        assert row is not None
        count = (
            await db.execute(
                select(func.count())
                .select_from(ScanFingerprint)
                .where(ScanFingerprint.source_id == source_id)
            )
        ).scalar_one()
        missing = await get_fingerprint(db, source_id, "no-such-folder")
        return (
            count,
            row.fingerprint,
            row.entry_count,
            row.mapped_count,
            row.dir_mtime,
            row.updated_at,
            first_updated_at,
            missing is None,
        )

    (
        count,
        fingerprint,
        entry_count,
        mapped_count,
        dir_mtime,
        updated_at,
        first_updated_at,
        missing_is_none,
    ) = run_db(exercise)

    assert count == 1
    assert fingerprint == "b" * 64
    assert entry_count == 5
    assert mapped_count == 2
    assert dir_mtime == 222.5
    # Fresh: at least as new as the first store, and refreshed past the backdate.
    assert updated_at >= first_updated_at
    assert updated_at > datetime(2000, 1, 1)
    assert missing_is_none


def test_mappings_intact_true_at_stored_count_false_after_insert(run_db):
    async def exercise(db):
        source_id = await _seed_source(db)
        await _seed_match(db, source_id, "Stub Title (2020)", tmdb_id=101)

        await store_fingerprint(db, source_id, "", "a" * 64, 2, 1, 111.5)
        await db.commit()
        baseline = await _stored_mapped_count(db, source_id, "")

        intact_at_baseline = await mappings_intact(db, source_id, baseline)
        intact_none = await mappings_intact(db, source_id, None)

        await _seed_match(db, source_id, "Other Title (2021)", tmdb_id=102)
        intact_after_insert = await mappings_intact(db, source_id, baseline)

        return intact_at_baseline, intact_none, intact_after_insert

    intact_at_baseline, intact_none, intact_after_insert = run_db(exercise)

    assert intact_at_baseline is True
    assert intact_none is False
    assert intact_after_insert is False


def test_mappings_intact_false_after_delete(run_db):
    async def exercise(db):
        source_id = await _seed_source(db)
        await _seed_match(db, source_id, "Stub Title (2020)", tmdb_id=101)
        await _seed_match(db, source_id, "Other Title (2021)", tmdb_id=102)

        await store_fingerprint(db, source_id, "", "a" * 64, 2, 2, 111.5)
        await db.commit()
        baseline = await _stored_mapped_count(db, source_id, "")

        intact_at_baseline = await mappings_intact(db, source_id, baseline)

        match = (
            await db.execute(
                select(ManualMatch).where(
                    ManualMatch.local_folder_path == "Other Title (2021)"
                )
            )
        ).scalar_one()
        await db.delete(match)
        await db.commit()
        intact_after_delete = await mappings_intact(db, source_id, baseline)

        return intact_at_baseline, intact_after_delete

    intact_at_baseline, intact_after_delete = run_db(exercise)

    assert intact_at_baseline is True
    assert intact_after_delete is False


def test_successful_scan_stores_root_row(run_db, tmp_path):
    base = tmp_path / "library"
    base.mkdir()
    (base / "Alpha (2020)").mkdir()
    (base / "Beta 2021").mkdir()
    (base / ".hidden").mkdir()
    (base / "note.txt").write_text("skip me", encoding="utf-8")

    base_path_str = str(base)
    expected_mtime = Path(base_path_str).stat().st_mtime
    expected_entry_count = 2

    async def exercise(db):
        source = RegisteredSource(
            name="Scan Store Source",
            source_type="manual",
            base_path=base_path_str,
        )
        db.add(source)
        await db.commit()

        db.add(
            ManualMatch(
                source_id=source.id,
                media_type="movie",
                local_title="Alpha",
                local_year=2020,
                local_folder_path="Alpha (2020)",
                tmdb_id=101,
            )
        )
        await db.commit()

        await scan_source_items(source.id, db=db)

        row = await get_fingerprint(db, source.id, "")
        count = (
            await db.execute(
                select(func.count())
                .select_from(ScanFingerprint)
                .where(
                    ScanFingerprint.source_id == source.id,
                    ScanFingerprint.folder_key == "",
                )
            )
        ).scalar_one()
        return row, count

    row, count = run_db(exercise)

    assert row is not None
    assert row.folder_key == ""
    assert isinstance(row.fingerprint, str)
    assert len(row.fingerprint) == 64
    assert row.fingerprint == row.fingerprint.lower()
    int(row.fingerprint, 16)
    assert row.entry_count == expected_entry_count
    assert row.mapped_count == 1
    assert abs(row.dir_mtime - expected_mtime) < 1e-6
    assert count == 1


def test_missing_base_path_stores_nothing(run_db, tmp_path):
    base_path_str = str(tmp_path / "does-not-exist")

    async def exercise(db):
        source = RegisteredSource(
            name="Missing Path Source",
            source_type="manual",
            base_path=base_path_str,
        )
        db.add(source)
        await db.commit()

        await scan_source_items(source.id, db=db)

        row = await get_fingerprint(db, source.id, "")
        count = (
            await db.execute(
                select(func.count())
                .select_from(ScanFingerprint)
                .where(ScanFingerprint.source_id == source.id)
            )
        ).scalar_one()
        return row, count

    row, count = run_db(exercise)

    assert row is None
    assert count == 0
