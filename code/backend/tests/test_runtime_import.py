"""Runtime coverage for bulk metadata import (library-wide pre-cache)."""

import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import select

from app.api.v1 import metadata as metadata_api
from app.api.v1 import sources as sources_api
from app.models import CachedMetadata, ManualMatch, ScanFingerprint, Setting
from app.services import import_service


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


def _seed_cached(db, media_type, tmdb_id, provider="tmdb", title="Cached"):
    db.add(
        CachedMetadata(
            media_type=media_type,
            tmdb_id=tmdb_id,
            provider=provider,
            raw_json='{"title": "Cached", "images": {}, "provider": "tmdb"}',
            fetched_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(days=30),
        )
    )


def _set_flag(run_db, value):
    async def update(db):
        setting = (
            await db.execute(select(Setting).where(Setting.key == "bulk_import_running"))
        ).scalar_one_or_none()
        if setting:
            setting.value = value
        else:
            db.add(Setting(key="bulk_import_running", value=value))
        await db.commit()

    run_db(update)


def _read_flag(run_db):
    async def read(db):
        setting = (
            await db.execute(select(Setting).where(Setting.key == "bulk_import_running"))
        ).scalar_one_or_none()
        return setting.value if setting else None

    return run_db(read)


def _cached_rows(run_db):
    async def read(db):
        rows = (
            await db.execute(
                select(CachedMetadata).order_by(CachedMetadata.tmdb_id)
            )
        ).scalars().all()
        return [
            (row.media_type, row.tmdb_id, row.provider, row.raw_json)
            for row in rows
        ]

    return run_db(read)


def test_bulk_import_populates_cache_for_matched_and_unmatched_items(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    for name in ("Alpha (2020)", "Beta 2021", "Mystery 2023"):
        (tmp_path / name).mkdir()
    source = source_factory(name="Import Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )
    stub_tmdb.search_results = [
        {"id": 102, "title": "Beta", "release_date": "2021-05-01"}
    ]
    _install_details(stub_tmdb, {101: {"title": "Alpha", "vote_average": 7}, 102: {"title": "Beta"}})

    started = client.post("/v1/import/start", headers=auth_headers)
    assert started.status_code == 202
    body = started.json()
    assert body["job_id"]
    assert body["state"] == "running"
    assert body["running"] is True

    reported = client.get("/v1/import/status", headers=auth_headers)
    assert reported.status_code == 200
    status = reported.json()
    assert status["job_id"] == body["job_id"]
    assert status["state"] == "completed"
    assert status["phase"] == "complete"
    assert status["running"] is False
    assert status["total"] == 3
    assert status["cached"] == 2
    assert status["skipped"] == 1
    assert status["failed"] == 0
    assert status["started_at"] and status["finished_at"]
    assert status["last_error"] is None

    rows = _cached_rows(run_db)
    assert [(row[0], row[1], row[2]) for row in rows] == [
        ("movie", 101, "tmdb"),
        ("movie", 102, "tmdb"),
    ]
    assert '"images"' in rows[1][3]
    assert '"provider": "tmdb"' in rows[1][3]
    assert (101, "movie") in stub_tmdb.detail_calls
    assert (102, "movie") in stub_tmdb.detail_calls
    assert ("Beta", "movie", 2021) in stub_tmdb.search_calls
    assert _read_flag(run_db) == "0"


def test_bulk_import_skips_fresh_cache_and_skips_everything_on_second_run(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    for name in ("Alpha (2020)", "Beta 2021"):
        (tmp_path / name).mkdir()
    source = source_factory(name="Cache Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
        local_title="Alpha",
        local_year=2020,
    )
    stub_tmdb.search_results = [{"id": 102, "title": "Beta", "release_date": "2021-01-01"}]
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})

    async def seed(db):
        _seed_cached(db, "movie", 102)
        await db.commit()

    run_db(seed)

    first = client.post("/v1/import/start", headers=auth_headers)
    assert first.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 2
    assert status["cached"] == 1
    assert status["skipped"] == 1
    assert stub_tmdb.detail_calls == [(101, "movie")]
    assert len(_cached_rows(run_db)) == 2

    second = client.post("/v1/import/start", headers=auth_headers)
    assert second.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 2
    assert status["cached"] == 0
    # Run 1 auto-matched Beta, so run 2 hits fingerprint trust for both.
    assert status["unchanged"] == 2
    assert status["skipped"] == 0
    assert stub_tmdb.detail_calls == [(101, "movie")]


def test_bulk_import_auto_matches_confident_unmatched_items(
    client, auth_headers, run_db, set_enabled_providers, source_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Beta 2021").mkdir()
    source = source_factory(name="Auto Match Source", base_path=str(tmp_path))
    stub_tmdb.search_results = [
        {"id": 102, "title": "Beta", "release_date": "2021-01-01"}
    ]
    _install_details(stub_tmdb, {102: {"title": "Beta", "poster_path": "/beta.jpg"}})

    started = client.post("/v1/import/start", headers=auth_headers)
    assert started.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["cached"] == 1
    assert status["processed"] == 1

    async def read_matches(db):
        rows = (
            await db.execute(select(ManualMatch).order_by(ManualMatch.tmdb_id))
        ).scalars().all()
        return [
            (r.source_id, r.media_type, r.local_folder_path, r.tmdb_id, r.matched_by)
            for r in rows
        ]

    assert run_db(read_matches) == [
        (source["id"], "movie", "Beta 2021", 102, "bulk_import")
    ]

    items = client.get(
        f"/v1/sources/{source['id']}/items",
        headers=auth_headers,
        params={"media_type": "movie", "filter": "matched"},
    ).json()
    assert items["matched_count"] == 1
    assert items["items"][0]["poster_path"] == "https://image.tmdb.org/t/p/w500/beta.jpg"


def test_bulk_import_conflict_while_running_then_flag_clears(
    client, auth_headers, run_db, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Alpha (2020)").mkdir()
    source_factory(name="Guard Source", base_path=str(tmp_path))
    _set_flag(run_db, "1")

    blocked = client.post("/v1/import/start", headers=auth_headers)
    assert blocked.status_code == 409
    assert "already running" in blocked.json()["detail"]
    assert _read_flag(run_db) == "1"

    _set_flag(run_db, "0")
    _install_details(stub_tmdb, {})
    allowed = client.post("/v1/import/start", headers=auth_headers)
    assert allowed.status_code == 202
    assert client.get("/v1/import/status", headers=auth_headers).json()["state"] == "completed"
    assert _read_flag(run_db) == "0"


def test_bulk_import_skips_items_without_confident_match(
    client, auth_headers, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    for name in ("Almost Beta (2021)", "Beta 2021"):
        (tmp_path / name).mkdir()
    source_factory(name="No Match Source", base_path=str(tmp_path))
    stub_tmdb.search_results = [
        {"id": 102, "title": "Different Title", "release_date": "2021-01-01"},
        {"id": 103, "title": "Beta", "release_date": "2019-01-01"},
    ]
    _install_details(stub_tmdb, {})

    started = client.post("/v1/import/start", headers=auth_headers)
    assert started.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 2
    assert status["cached"] == 0
    assert status["skipped"] == 2
    assert status["failed"] == 0
    assert stub_tmdb.detail_calls == []


def test_bulk_import_resolver_503_degrades_to_skips(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Alpha (2020)").mkdir()
    source = source_factory(name="Unavailable Source", base_path=str(tmp_path))
    match_factory(source_id=source["id"], local_folder_path="Alpha (2020)", tmdb_id=101)

    async def unavailable():
        raise HTTPException(status_code=503, detail="TMDB temporarily unavailable")

    app = client.app
    app.dependency_overrides[metadata_api.get_tmdb_provider] = unavailable
    try:
        started = client.post("/v1/import/start", headers=auth_headers)
        assert started.status_code == 202
        status = client.get("/v1/import/status", headers=auth_headers).json()
        assert status["state"] == "completed"
        assert status["total"] == 1
        assert status["skipped"] == 1
        assert status["failed"] == 0
        assert _read_flag(run_db) == "0"
    finally:
        app.dependency_overrides.clear()


def test_bulk_import_continues_after_item_failure_and_allows_later_run(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Alpha (2020)").mkdir()
    (tmp_path / "Beta (2021)").mkdir()
    source = source_factory(name="Failure Source", base_path=str(tmp_path))
    for tmdb_id, folder in ((101, "Alpha (2020)"), (102, "Beta (2021)")):
        match_factory(
            source_id=source["id"],
            local_folder_path=folder,
            tmdb_id=tmdb_id,
            media_type="movie",
        )
    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}}, failing_ids={102})

    first = client.post("/v1/import/start", headers=auth_headers)
    assert first.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 2
    assert status["cached"] == 1
    assert status["failed"] == 1
    assert "detail boom 102" in status["last_error"]
    assert status["phase"] == "complete"
    assert _read_flag(run_db) == "0"
    assert [row[1] for row in _cached_rows(run_db)] == [101]

    _install_details(stub_tmdb, {101: {"title": "Alpha"}, 102: {"title": "Beta"}})
    second = client.post("/v1/import/start", headers=auth_headers)
    assert second.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    # Alpha trusted-unchanged; Beta failed in run 1 (no row stored) so it is
    # reprocessed and now cached.
    assert status["unchanged"] == 1
    assert status["cached"] == 1
    assert status["skipped"] == 0
    assert status["failed"] == 0
    assert [row[1] for row in _cached_rows(run_db)] == [101, 102]


def test_source_items_scan_helper_still_serves_endpoint_filters(
    client, auth_headers, run_db, source_factory, match_factory, tmp_path,
):
    for name in ("Alpha (2020)", "Beta 2021", ".hidden"):
        (tmp_path / name).mkdir()
    (tmp_path / "note.txt").write_text("skip me", encoding="utf-8")
    source = source_factory(name="Scan Helper Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
    )

    all_items = client.get(
        f"/v1/sources/{source['id']}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "all"},
    )
    assert all_items.status_code == 200
    assert all_items.json()["items"] == [
        {
            "id": "Alpha (2020)", "title": "Alpha (2020)", "folder_path": "Alpha (2020)",
            "year": 2020, "matched": True, "match_id": 1, "tmdb_id": 101,
            "poster_path": None, "media_type": "movie",
        },
        {
            "id": "Beta 2021", "title": "Beta 2021", "folder_path": "Beta 2021",
            "year": 2021, "matched": False, "match_id": None, "tmdb_id": None,
            "poster_path": None, "media_type": None,
        },
    ]

    async def direct_scan(db):
        return await sources_api.scan_source_items(
            source["id"], media_type="all", filter="all", db=db
        )

    direct = run_db(direct_scan)
    assert direct.model_dump() == all_items.json()

    matched = client.get(
        f"/v1/sources/{source['id']}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "matched"},
    ).json()
    unmatched = client.get(
        f"/v1/sources/{source['id']}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "unmatched"},
    ).json()
    movies = client.get(
        f"/v1/sources/{source['id']}/items",
        headers=auth_headers,
        params={"media_type": "movie", "filter": "all"},
    ).json()
    shows = client.get(
        f"/v1/sources/{source['id']}/items",
        headers=auth_headers,
        params={"media_type": "tv", "filter": "all"},
    ).json()
    assert [item["id"] for item in matched["items"]] == ["Alpha (2020)"]
    assert [item["id"] for item in unmatched["items"]] == ["Beta 2021"]
    assert [item["id"] for item in movies["items"]] == ["Alpha (2020)", "Beta 2021"]
    assert [item["id"] for item in shows["items"]] == ["Beta 2021"]
    assert matched["matched_count"] == 1 and matched["unmatched_count"] == 0
    assert unmatched["matched_count"] == 0 and unmatched["unmatched_count"] == 1


def test_import_status_defaults_unchanged_zero_for_old_stored_row(
    client, auth_headers, run_db,
):
    async def seed(db):
        value = json.dumps({"state": "completed", "total": 7, "cached": 3})
        setting = (
            await db.execute(select(Setting).where(Setting.key == "bulk_import_status"))
        ).scalar_one_or_none()
        if setting:
            setting.value = value
        else:
            db.add(Setting(key="bulk_import_status", value=value))
        await db.commit()

    run_db(seed)

    reported = client.get("/v1/import/status", headers=auth_headers)
    assert reported.status_code == 200
    status = reported.json()
    assert status["unchanged"] == 0
    assert status["state"] == "completed"
    assert status["total"] == 7
    assert status["cached"] == 3


def test_bulk_import_threads_source_id_into_import_one(
    client, auth_headers, set_enabled_providers, source_factory, tmp_path, monkeypatch
):
    set_enabled_providers(["tmdb"])
    for name in ("Alpha (2020)", "Beta 2021"):
        (tmp_path / name).mkdir()
    source = source_factory(name="Import Source", base_path=str(tmp_path))

    captured = []

    async def fake_import_one(
        item, providers, available, source_id=None, full=False, source_base_path=None
    ):
        captured.append((source_id, item.folder_path, source_base_path))
        return "skipped"

    monkeypatch.setattr(import_service, "_import_one", fake_import_one)

    started = client.post("/v1/import/start", headers=auth_headers)
    assert started.status_code == 202

    assert sorted(captured) == sorted(
        [
            (source["id"], "Alpha (2020)", str(tmp_path)),
            (source["id"], "Beta 2021", str(tmp_path)),
        ]
    )


def _read_fingerprint(run_db, source_id, folder_key):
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


def test_bulk_import_failed_search_cooldown_skips_second_run(
    client, auth_headers, run_db, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Mystery 2023").mkdir()
    source = source_factory(name="Cooldown Source", base_path=str(tmp_path))
    stub_tmdb.search_results = [
        {"id": 999, "title": "Different", "release_date": "2001-01-01"}
    ]
    _install_details(stub_tmdb, {})

    first = client.post("/v1/import/start", headers=auth_headers)
    assert first.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["skipped"] == 1
    assert status["failed"] == 0
    searches_after_first = len(stub_tmdb.search_calls)
    assert searches_after_first > 0

    stamp = _read_fingerprint(run_db, source["id"], "Mystery 2023")
    assert stamp is not None
    assert stamp["fingerprint"] is None
    assert stamp["entry_count"] is None
    assert stamp["mapped_count"] is None
    assert stamp["dir_mtime"] is None
    assert stamp["last_attempt_at"] is not None

    second = client.post("/v1/import/start", headers=auth_headers)
    assert second.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["skipped"] == 1
    assert status["failed"] == 0
    assert len(stub_tmdb.search_calls) == searches_after_first


def test_bulk_import_full_true_bypasses_cooldown(
    client, auth_headers, run_db, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Mystery 2023").mkdir()
    source = source_factory(name="Full Import Source", base_path=str(tmp_path))
    stub_tmdb.search_results = [
        {"id": 999, "title": "Different", "release_date": "2001-01-01"}
    ]
    _install_details(stub_tmdb, {})

    first = client.post("/v1/import/start", headers=auth_headers)
    assert first.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["skipped"] == 1
    assert status["failed"] == 0
    searches_after_first = len(stub_tmdb.search_calls)
    assert searches_after_first > 0

    stamp = _read_fingerprint(run_db, source["id"], "Mystery 2023")
    assert stamp is not None
    assert stamp["fingerprint"] is None
    assert stamp["last_attempt_at"] is not None

    second = client.post("/v1/import/start", headers=auth_headers)
    assert second.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["skipped"] == 1
    assert status["failed"] == 0
    assert len(stub_tmdb.search_calls) == searches_after_first

    full_run = client.post("/v1/import/start?full=true", headers=auth_headers)
    assert full_run.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["skipped"] == 1
    assert status["failed"] == 0
    assert len(stub_tmdb.search_calls) > searches_after_first


def test_bulk_import_aged_failed_stamp_retries_search(
    client, auth_headers, run_db, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Mystery 2023").mkdir()
    source = source_factory(name="Aged Stamp Source", base_path=str(tmp_path))
    stub_tmdb.search_results = [
        {"id": 999, "title": "Different", "release_date": "2001-01-01"}
    ]
    _install_details(stub_tmdb, {})

    first = client.post("/v1/import/start", headers=auth_headers)
    assert first.status_code == 202
    client.get("/v1/import/status", headers=auth_headers)
    searches_after_first = len(stub_tmdb.search_calls)
    assert searches_after_first > 0

    async def backdate(db):
        row = (
            await db.execute(
                select(ScanFingerprint).where(
                    ScanFingerprint.source_id == source["id"],
                    ScanFingerprint.folder_key == "Mystery 2023",
                )
            )
        ).scalar_one_or_none()
        assert row is not None
        row.last_attempt_at = datetime.utcnow() - timedelta(hours=25)
        await db.commit()

    run_db(backdate)

    second = client.post("/v1/import/start", headers=auth_headers)
    assert second.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["skipped"] == 1
    assert status["failed"] == 0
    assert len(stub_tmdb.search_calls) > searches_after_first


def test_import_one_full_bypasses_cooldown_and_still_stamps(
    run_db, set_enabled_providers, source_factory, stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    source = source_factory(name="Full Override Source", base_path=str(tmp_path))
    stub_tmdb.search_results = [
        {"id": 999, "title": "Different", "release_date": "2001-01-01"}
    ]
    _install_details(stub_tmdb, {})

    async def seed(db):
        db.add(
            ScanFingerprint(
                source_id=source["id"],
                folder_key="Mystery 2023",
                fingerprint="deadbeef",
                entry_count=3,
                mapped_count=1,
                dir_mtime=123.0,
                last_attempt_at=datetime.utcnow() - timedelta(hours=1),
            )
        )
        await db.commit()

    run_db(seed)

    item = SimpleNamespace(
        matched=False,
        tmdb_id=None,
        media_type=None,
        title="Mystery 2023",
        year=2023,
        folder_path="Mystery 2023",
    )

    searches_before = len(stub_tmdb.search_calls)
    outcome = asyncio.run(
        import_service._import_one(
            item,
            {"tmdb": stub_tmdb},
            ["tmdb"],
            source_id=source["id"],
            full=True,
        )
    )

    assert outcome == "skipped"
    assert len(stub_tmdb.search_calls) > searches_before

    stamp = _read_fingerprint(run_db, source["id"], "Mystery 2023")
    assert stamp is not None
    assert stamp["fingerprint"] == "deadbeef"
    assert stamp["entry_count"] == 3
    assert stamp["mapped_count"] == 1
    assert stamp["dir_mtime"] == 123.0
    assert stamp["last_attempt_at"] is not None
    assert stamp["last_attempt_at"] > datetime.utcnow() - timedelta(minutes=10)


def test_bulk_import_matched_item_ignores_fresh_failed_stamp(
    client, auth_headers, run_db, set_enabled_providers, source_factory, match_factory,
    stub_tmdb, tmp_path,
):
    set_enabled_providers(["tmdb"])
    (tmp_path / "Alpha (2020)").mkdir()
    source = source_factory(name="Matched Cooldown Source", base_path=str(tmp_path))
    match_factory(
        source_id=source["id"],
        media_type="movie",
        local_title="Alpha",
        local_year=2020,
        local_folder_path="Alpha (2020)",
        tmdb_id=101,
    )

    async def seed(db):
        db.add(
            ScanFingerprint(
                source_id=source["id"],
                folder_key="Alpha (2020)",
                fingerprint=None,
                entry_count=None,
                mapped_count=None,
                dir_mtime=None,
                last_attempt_at=datetime.utcnow(),
            )
        )
        await db.commit()

    run_db(seed)
    stub_tmdb.search_results = []
    _install_details(stub_tmdb, {101: {"title": "Alpha"}})

    started = client.post("/v1/import/start", headers=auth_headers)
    assert started.status_code == 202
    status = client.get("/v1/import/status", headers=auth_headers).json()
    assert status["total"] == 1
    assert status["cached"] == 1
    assert status["skipped"] == 0
    assert status["failed"] == 0
    assert stub_tmdb.search_calls == []
    assert (101, "movie") in stub_tmdb.detail_calls

    stamp = _read_fingerprint(run_db, source["id"], "Alpha (2020)")
    assert stamp is not None
    # Successful import stores a per-item fingerprint (dir_mtime=None) and
    # preserves the pre-existing cooldown stamp.
    assert stamp["fingerprint"] is not None
    assert stamp["entry_count"] == 0
    assert stamp["mapped_count"] == 1
    assert stamp["dir_mtime"] is None
    assert stamp["last_attempt_at"] is not None
    assert stamp["last_attempt_at"] > datetime.utcnow() - timedelta(hours=1)
