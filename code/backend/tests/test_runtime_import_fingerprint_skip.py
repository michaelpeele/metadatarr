"""Integration coverage for per-item fingerprint skip in bulk import.

Second import of an unchanged library must cost zero provider calls; only
the changed (or newly added, or trust-invalidated) item folder reprocesses,
and a fingerprint row is stored only after a successful item outcome.
"""

import os

from sqlalchemy import select

from app.models import ManualMatch, ScanFingerprint
from app.services.scan_fingerprint import folder_fingerprint, folder_fingerprint_details


def _install_details(stub, details_by_id, failing_ids=()):
    """Give the TMDB stub a per-id detail response (or failure)."""

    async def get_details(tmdb_id, media_type):
        stub.detail_calls.append((tmdb_id, media_type))
        if tmdb_id in failing_ids:
            raise RuntimeError(f"detail boom {tmdb_id}")
        payload = details_by_id.get(tmdb_id)
        if payload is None:
            payload = {"tmdb_id": tmdb_id, "title": f"Item {tmdb_id}"}
        return dict(payload)

    stub.get_details = get_details


def _run_import(client, auth_headers):
    started = client.post("/v1/import/start", headers=auth_headers)
    assert started.status_code == 202
    return client.get("/v1/import/status", headers=auth_headers).json()


def _reset_call_counts(stub):
    stub.search_calls.clear()
    stub.detail_calls.clear()
    stub.image_calls.clear()


def _read_row(run_db, source_id, folder_key):
    async def read(db):
        row = (
            await db.execute(
                select(ScanFingerprint).where(
                    ScanFingerprint.source_id == source_id,
                    ScanFingerprint.folder_key == folder_key,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return {
            "fingerprint": row.fingerprint,
            "entry_count": row.entry_count,
            "mapped_count": row.mapped_count,
            "dir_mtime": row.dir_mtime,
            "last_attempt_at": row.last_attempt_at,
        }

    return run_db(read)


def _seed_item_with_file(base, folder_name, file_name="video.mkv", contents=b"x" * 64):
    folder = base / folder_name
    folder.mkdir()
    (folder / file_name).write_bytes(contents)
    return folder


def test_folder_fingerprint_details_agrees_with_folder_fingerprint(tmp_path):
    folder = tmp_path / "Movie (2020)"
    folder.mkdir()
    (folder / "video.mkv").write_bytes(b"payload")
    (folder / ".hidden").write_bytes(b"ignored")

    details = folder_fingerprint_details(folder)
    assert details is not None
    fingerprint, entry_count = details
    assert fingerprint == folder_fingerprint(folder)
    assert entry_count == 1
    assert len(fingerprint) == 64


def test_folder_fingerprint_details_missing_folder_returns_none(tmp_path):
    assert folder_fingerprint_details(tmp_path / "does-not-exist") is None


def test_second_run_unchanged_skips_provider_work(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    _seed_item_with_file(tmp_path, "Alpha (2020)")
    _seed_item_with_file(tmp_path, "Beta 2021")
    source = source_factory(name="Unchanged Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["total"] == 2
    assert first["cached"] == 2
    assert first["failed"] == 0
    assert stub_tmdb.search_calls
    assert stub_tmdb.detail_calls

    for folder_name in ("Alpha (2020)", "Beta 2021"):
        row = _read_row(run_db, source["id"], folder_name)
        assert row is not None, folder_name
        assert row["fingerprint"]
        assert row["entry_count"] == 1
        assert row["mapped_count"] == 2
        assert row["dir_mtime"] is None

    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 2
    assert second["unchanged"] == 2
    assert second["cached"] == 0
    assert second["skipped"] == 0
    assert second["failed"] == 0
    assert stub_tmdb.search_calls == []
    assert stub_tmdb.detail_calls == []
    assert stub_tmdb.image_calls == []


def test_changed_file_reprocesses_only_that_item(
    client, auth_headers, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    alpha_file = _seed_item_with_file(tmp_path, "Alpha (2020)") / "video.mkv"
    _seed_item_with_file(tmp_path, "Beta 2021")
    source = source_factory(name="Changed Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["total"] == 2
    assert first["cached"] == 2

    alpha_file.write_bytes(b"y" * 128)
    stat = alpha_file.stat()
    os.utime(alpha_file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 2
    assert second["unchanged"] == 1
    assert second["cached"] == 0
    assert second["skipped"] == 1
    assert second["failed"] == 0
    assert stub_tmdb.search_calls == []
    assert stub_tmdb.detail_calls == []
    assert stub_tmdb.image_calls == []

    third = _run_import(client, auth_headers)
    assert third["total"] == 2
    assert third["unchanged"] == 2
    assert third["cached"] == 0
    assert third["skipped"] == 0
    assert third["failed"] == 0


def test_mtime_only_change_reprocesses_only_that_item(
    client, auth_headers, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    """Separate from size-change case: mtime_ns bump alone must invalidate trust."""
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    alpha_dir = _seed_item_with_file(tmp_path, "Alpha (2020)", contents=b"same-size")
    alpha_file = alpha_dir / "video.mkv"
    _seed_item_with_file(tmp_path, "Beta 2021", contents=b"same-size")
    source = source_factory(name="Mtime Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["total"] == 2
    assert first["cached"] == 2

    # Change mtime_ns only; keep file size/content identical.
    stat = alpha_file.stat()
    os.utime(alpha_file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    assert alpha_file.stat().st_size == stat.st_size
    assert alpha_file.stat().st_mtime_ns != stat.st_mtime_ns

    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 2
    assert second["unchanged"] == 1
    # Alpha is a matched item whose metadata is already cached, so reprocess is a
    # cache-hit skip (no provider calls) — but it must NOT be counted as
    # fingerprint-unchanged.
    assert second["cached"] == 0
    assert second["skipped"] == 1
    assert second["failed"] == 0
    assert stub_tmdb.search_calls == []
    assert stub_tmdb.detail_calls == []


def test_full_true_import_bypasses_fingerprint_trust_and_refreshes_rows(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    _seed_item_with_file(tmp_path, "Alpha (2020)")
    _seed_item_with_file(tmp_path, "Beta 2021")
    source = source_factory(name="Full Fingerprint Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["cached"] == 2
    alpha_row_before = _read_row(run_db, source["id"], "Alpha (2020)")
    beta_row_before = _read_row(run_db, source["id"], "Beta 2021")
    assert alpha_row_before is not None and alpha_row_before["fingerprint"]
    assert beta_row_before is not None and beta_row_before["fingerprint"]

    # Second normal run is fully unchanged (fingerprint trust hit).
    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["unchanged"] == 2
    assert second["cached"] == 0
    assert stub_tmdb.search_calls == []
    assert stub_tmdb.detail_calls == []

    # full=true must bypass fingerprint trust and reprocess items. Cache hits
    # mean no provider detail calls, but items are not reported as
    # fingerprint-unchanged. The unmatched item (Beta) is re-searched because
    # fingerprint/cooldown are bypassed; the search resolves to a confident
    # match whose metadata is already cached, so the outcome is a cache-hit
    # skip (not a new cache write).
    _reset_call_counts(stub_tmdb)
    full = client.post("/v1/import/start?full=true", headers=auth_headers)
    assert full.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["state"] == "completed"
    assert status["total"] == 2
    assert status["unchanged"] == 0
    assert status["failed"] == 0
    assert status["cached"] == 0
    assert status["skipped"] == 2
    # Both items are matched after the first run's auto-match pass; full=true
    # bypasses fingerprint trust but both are cache-hit skips, so no search
    # or detail work happens.
    assert stub_tmdb.search_calls == []
    assert all(call[0] != "Alpha" for call in stub_tmdb.search_calls)
    assert stub_tmdb.detail_calls == []

    # Fingerprint rows still present after successful full reprocess.
    alpha_row_after = _read_row(run_db, source["id"], "Alpha (2020)")
    beta_row_after = _read_row(run_db, source["id"], "Beta 2021")
    assert alpha_row_after is not None
    assert beta_row_after is not None
    assert alpha_row_after["fingerprint"] == alpha_row_before["fingerprint"]
    assert beta_row_after["fingerprint"] == beta_row_before["fingerprint"]
    assert alpha_row_after["entry_count"] == 1
    assert beta_row_after["entry_count"] == 1



def test_new_folder_processed_and_row_stored(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    _seed_item_with_file(tmp_path, "Alpha (2020)", contents=b"a" * 32)
    source = source_factory(name="New Folder Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["total"] == 1
    assert first["cached"] == 1
    assert first["unchanged"] == 0
    assert _read_row(run_db, source["id"], "Beta 2021") is None

    _seed_item_with_file(tmp_path, "Beta 2021", contents=b"b" * 32)
    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 2
    assert second["unchanged"] == 1
    assert second["cached"] == 1
    assert second["skipped"] == 0
    assert second["failed"] == 0
    assert ("Beta", "movie", 2021) in stub_tmdb.search_calls
    assert (102, "movie") in stub_tmdb.detail_calls
    assert (101, "movie") not in stub_tmdb.detail_calls

    row = _read_row(run_db, source["id"], "Beta 2021")
    assert row is not None
    assert row["fingerprint"]
    assert row["entry_count"] == 1
    assert row["mapped_count"] == 2
    assert row["dir_mtime"] is None

    _reset_call_counts(stub_tmdb)
    third = _run_import(client, auth_headers)
    assert third["total"] == 2
    assert third["unchanged"] == 2
    assert third["cached"] == 0
    assert third["skipped"] == 0


def test_deleted_manual_match_invalidates_trust(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    _seed_item_with_file(tmp_path, "Alpha (2020)")
    _seed_item_with_file(tmp_path, "Beta 2021")
    source = source_factory(name="Intact Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["total"] == 2
    assert first["cached"] == 2

    async def delete_match(db):
        match = (
            await db.execute(
                select(ManualMatch).where(ManualMatch.source_id == source["id"])
            )
        ).scalars().first()
        await db.delete(match)
        await db.commit()

    run_db(delete_match)

    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 2
    # Hashes still match, but the intact guard fails: both items reprocess.
    assert second["unchanged"] == 0
    assert second["failed"] == 0
    assert second["skipped"] == 2
    assert stub_tmdb.search_calls
    assert stub_tmdb.detail_calls == []


def test_provider_failure_stores_nothing_for_failed_item(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(
        stub_tmdb,
        {101: {"title": "Alpha"}, 102: {"title": "Beta"}},
        failing_ids={102},
    )

    _seed_item_with_file(tmp_path, "Alpha (2020)")
    _seed_item_with_file(tmp_path, "Beta 2021")
    source = source_factory(name="Failure Fingerprint Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    status = _run_import(client, auth_headers)
    assert status["total"] == 2
    assert status["cached"] == 1
    assert status["failed"] == 1
    assert status["unchanged"] == 0
    assert status["skipped"] == 0
    assert "detail boom 102" in status["last_error"]

    alpha_row = _read_row(run_db, source["id"], "Alpha (2020)")
    assert alpha_row is not None
    assert alpha_row["fingerprint"]
    assert alpha_row["entry_count"] == 1
    assert alpha_row["mapped_count"] == 2
    assert alpha_row["dir_mtime"] is None
    assert _read_row(run_db, source["id"], "Beta 2021") is None

    _install_details(stub_tmdb, {102: {"title": "Beta"}})
    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 2
    assert second["unchanged"] == 1
    assert second["cached"] == 1
    assert second["failed"] == 0
    assert second["skipped"] == 0
    assert stub_tmdb.detail_calls == [(102, "movie")]

    beta_row = _read_row(run_db, source["id"], "Beta 2021")
    assert beta_row is not None
    assert beta_row["fingerprint"]
    assert beta_row["entry_count"] == 1
    assert beta_row["dir_mtime"] is None


def test_renamed_folder_orphans_old_row_and_processes_new_folder(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    stub_tmdb.search_results = [{"id": 202, "title": "Alpha Renamed", "release_date": "2020-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 202: {"title": "Alpha Renamed"}})

    alpha_dir = _seed_item_with_file(tmp_path, "Alpha (2020)")
    source = source_factory(name="Rename Import Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    first = _run_import(client, auth_headers)
    assert first["total"] == 1
    assert first["cached"] == 1
    assert first["failed"] == 0

    old_row = _read_row(run_db, source["id"], "Alpha (2020)")
    assert old_row is not None
    assert old_row["fingerprint"]

    # Rename the folder on disk. The old fingerprint row is orphaned (acceptable);
    # the new folder name is a fresh item with no stored row.
    os.rename(tmp_path / "Alpha (2020)", tmp_path / "Alpha Renamed (2020)")
    root_stat = tmp_path.stat()
    os.utime(tmp_path, ns=(root_stat.st_atime_ns, root_stat.st_mtime_ns + 1_000_000_000))

    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    # Old matched row is now DB-only (orphaned) but still a matched item in the
    # scan; the renamed folder is discovered as an unmatched new item. No crash.
    assert second["failed"] == 0
    assert second["total"] == 2
    # The renamed folder was processed (searched) as a new unmatched item.
    assert ("Alpha Renamed", "movie", 2020) in stub_tmdb.search_calls

    # Old row remains (orphaned) - acceptable per spec.
    orphaned = _read_row(run_db, source["id"], "Alpha (2020)")
    assert orphaned is not None
    assert orphaned["fingerprint"] == old_row["fingerprint"]

    # New folder got its own fingerprint row stored after successful processing.
    new_row = _read_row(run_db, source["id"], "Alpha Renamed (2020)")
    assert new_row is not None
    assert new_row["fingerprint"]
    assert new_row["entry_count"] == 1
    assert new_row["mapped_count"] == 2


def test_empty_source_folder_second_import_reports_unchanged_no_crash(
    client, auth_headers, run_db, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    _install_details(stub_tmdb, {})
    source = source_factory(name="Empty Import Source", base_path=str(tmp_path))

    first = _run_import(client, auth_headers)
    assert first["total"] == 0
    assert first["cached"] == 0
    assert first["unchanged"] == 0
    assert first["skipped"] == 0
    assert first["failed"] == 0
    assert first["state"] == "completed"

    # No per-item rows (there were no items). Root row may or may not exist; the
    # important contract is: no crash and stable empty outcome.
    _reset_call_counts(stub_tmdb)
    second = _run_import(client, auth_headers)
    assert second["total"] == 0
    assert second["cached"] == 0
    assert second["unchanged"] == 0
    assert second["skipped"] == 0
    assert second["failed"] == 0
    assert second["state"] == "completed"
    assert stub_tmdb.search_calls == []
    assert stub_tmdb.detail_calls == []

