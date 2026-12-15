"""Runtime coverage for source registration, item scanning, and the folder tree."""

import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.models import CachedMetadata, ManualMatch, RegisteredSource, ScanFingerprint


def test_source_crud(client, auth_headers, run_db):
    created = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Movies",
            "source_type": "manual",
            "base_path": "/media/movies",
            "host_path": "/host/movies",
        },
    )
    assert created.status_code == 201
    source = created.json()
    assert source["name"] == "Movies"
    assert source["source_type"] == "manual"
    assert source["base_path"] == "/media/movies"
    assert source["host_path"] == "/host/movies"

    listed = client.get("/v1/sources", headers=auth_headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [source["id"]]

    detail = client.get(f"/v1/sources/{source['id']}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["match_count"] == 0

    patched = client.patch(
        f"/v1/sources/{source['id']}",
        headers=auth_headers,
        json={"name": "Renamed", "is_active": False},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["is_active"] is False

    deleted = client.delete(f"/v1/sources/{source['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"/v1/sources/{source['id']}", headers=auth_headers).status_code == 404

    async def count_sources(db):
        from sqlalchemy import select

        result = await db.execute(select(RegisteredSource))
        return len(result.scalars().all())

    assert run_db(count_sources) == 0


def test_source_type_plex_accepted(client, auth_headers):
    created = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={"name": "Plex Movies", "source_type": "plex", "base_path": "/media/plex"},
    )
    assert created.status_code == 201
    source = created.json()
    assert source["source_type"] == "plex"

    listed = client.get("/v1/sources", headers=auth_headers)
    assert listed.status_code == 200
    persisted = next(item for item in listed.json() if item["id"] == source["id"])
    assert persisted["source_type"] == "plex"


def test_duplicate_source_name_rejected(client, auth_headers, source_factory):
    source_factory(name="Duplicate")
    duplicate = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={"name": "Duplicate", "source_type": "manual", "base_path": "/other"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Source with name 'Duplicate' already exists"


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "source_type": "manual", "base_path": "/media"},
        {"name": "Bad", "source_type": "unknown", "base_path": "/media"},
        {"name": "Missing", "source_type": "manual"},
    ],
)
def test_source_validation_errors(client, auth_headers, payload):
    response = client.post("/v1/sources", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_register_then_items_scan_and_filters(client, auth_headers, tmp_path):
    for name in ["Alpha (2020)", "Beta 2021", ".hidden"]:
        (tmp_path / name).mkdir()
    (tmp_path / "note.txt").write_text("not a directory", encoding="utf-8")

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Scan Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    match = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": "movie",
            "local_title": "Alpha",
            "local_year": 2020,
            "local_folder_path": "Alpha (2020)",
            "tmdb_id": 101,
        },
    )
    assert match.status_code == 201

    ghost = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": "movie",
            "local_title": "Ghost",
            "local_year": 1999,
            "local_folder_path": "Ghost (1999)",
            "tmdb_id": 202,
        },
    )
    assert ghost.status_code == 201

    response = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "all"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source_id"] == source_id
    assert payload["source_name"] == "Scan Source"
    titles = {item["title"] for item in payload["items"]}
    assert titles == {"Alpha (2020)", "Beta 2021", "Ghost"}
    alpha = next(item for item in payload["items"] if item["title"] == "Alpha (2020)")
    assert alpha["matched"] is True
    assert alpha["match_id"] == match.json()["id"]
    assert alpha["year"] == 2020
    beta = next(item for item in payload["items"] if item["title"] == "Beta 2021")
    assert beta["matched"] is False

    matched = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "matched"},
    )
    assert matched.status_code == 200
    matched_payload = matched.json()
    assert {item["title"] for item in matched_payload["items"]} == {
        "Alpha (2020)",
        "Ghost",
    }
    assert matched_payload["matched_count"] == 2
    assert matched_payload["unmatched_count"] == 0

    unmatched = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "unmatched"},
    )
    assert unmatched.status_code == 200
    unmatched_payload = unmatched.json()
    assert [item["title"] for item in unmatched_payload["items"]] == ["Beta 2021"]
    assert unmatched_payload["matched_count"] == 0
    assert unmatched_payload["unmatched_count"] == 1

    movies = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "movie", "filter": "all"},
    )
    assert movies.status_code == 200
    assert {item["title"] for item in movies.json()["items"]} == titles

    tv = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "tv", "filter": "all"},
    )
    assert tv.status_code == 200
    assert {item["title"] for item in tv.json()["items"]} == {"Beta 2021"}


def test_scan_fills_poster_path_from_cached_metadata(client, auth_headers, tmp_path, run_db):
    import json

    (tmp_path / "Alpha (2020)").mkdir()
    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={"name": "Poster Source", "source_type": "manual", "base_path": str(tmp_path)},
    )
    assert source.status_code == 201
    source_id = source.json()["id"]
    match = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": "movie",
            "local_title": "Alpha",
            "local_year": 2020,
            "local_folder_path": "Alpha (2020)",
            "tmdb_id": 101,
        },
    )
    assert match.status_code == 201

    async def seed_cache(db):
        db.add(
            CachedMetadata(
                media_type="movie",
                tmdb_id=101,
                provider="tmdb",
                raw_json=json.dumps({"poster_path": "/alpha.jpg"}),
                expires_at=datetime.utcnow() + timedelta(days=30),
            )
        )
        await db.commit()

    run_db(seed_cache)

    response = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "movie", "filter": "all"},
    )
    assert response.status_code == 200
    alpha = next(item for item in response.json()["items"] if item["title"] == "Alpha (2020)")
    assert alpha["poster_path"] == "https://image.tmdb.org/t/p/w500/alpha.jpg"


def test_scan_stamps_last_scanned_at(client, auth_headers, tmp_path, run_db):
    (tmp_path / "Alpha (2020)").mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Stamp Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    assert source.json()["last_scanned_at"] is None
    source_id = source.json()["id"]

    async def fetch_last_scanned_at(db):
        from sqlalchemy import select

        result = await db.execute(
            select(RegisteredSource).where(RegisteredSource.id == source_id)
        )
        return result.scalar_one().last_scanned_at

    # SQLite timestamps may be second-resolution, so compare at that grain.
    scan_start = datetime.utcnow().replace(microsecond=0)
    scanned = client.get(f"/v1/sources/{source_id}/items", headers=auth_headers)
    assert scanned.status_code == 200

    detail = client.get(f"/v1/sources/{source_id}", headers=auth_headers)
    assert detail.status_code == 200
    first_raw = detail.json()["last_scanned_at"]
    assert first_raw is not None
    first_stamp = datetime.fromisoformat(first_raw)
    assert first_stamp >= scan_start

    db_stamp = run_db(fetch_last_scanned_at)
    assert db_stamp is not None
    assert db_stamp >= scan_start

    second = client.get(f"/v1/sources/{source_id}/items", headers=auth_headers)
    assert second.status_code == 200

    detail_after_second = client.get(
        f"/v1/sources/{source_id}", headers=auth_headers
    )
    assert detail_after_second.status_code == 200
    second_raw = detail_after_second.json()["last_scanned_at"]
    assert second_raw is not None
    second_stamp = datetime.fromisoformat(second_raw)
    assert second_stamp >= first_stamp


def test_source_items_requires_existing_source(client, auth_headers):
    response = client.get("/v1/sources/999/items", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "Source not found"


def test_stale_match_row_is_counted_after_source_delete(client, auth_headers, source_factory, run_db):
    source = source_factory(name="Cascade")
    match = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source["id"],
            "media_type": "movie",
            "local_title": "Stale",
            "local_folder_path": "Stale (2001)",
            "tmdb_id": 303,
        },
    )
    assert match.status_code == 201

    async def count_matches(db):
        from sqlalchemy import select

        result = await db.execute(select(ManualMatch))
        return len(result.scalars().all())

    assert run_db(count_matches) == 1
    assert client.delete(f"/v1/sources/{source['id']}", headers=auth_headers).status_code == 204
    assert run_db(count_matches) == 0


def test_untouched_dir_second_scan_skips_listdir(
    client, auth_headers, tmp_path, monkeypatch
):
    # ``local_title`` equals the folder name so the disk construction (first
    # scan) and the DB-only construction (fast-path second scan) agree.
    folders = [("Alpha (2020)", 2020, 101), ("Beta 2021", 2021, 102)]
    for folder_name, _year, _tmdb_id in folders:
        (tmp_path / folder_name).mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Fast Path Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    for folder_name, year, tmdb_id in folders:
        match = client.post(
            "/v1/matches",
            headers=auth_headers,
            json={
                "source_id": source_id,
                "media_type": "movie",
                "local_title": folder_name,
                "local_year": year,
                "local_folder_path": folder_name,
                "tmdb_id": tmdb_id,
            },
        )
        assert match.status_code == 201

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    first_payload = first.json()
    assert {item["title"] for item in first_payload["items"]} == {
        "Alpha (2020)",
        "Beta 2021",
    }

    listdir_calls = []
    real_listdir = os.listdir

    def counting_listdir(path="."):
        listdir_calls.append(path)
        return real_listdir(path)

    monkeypatch.setattr(os, "listdir", counting_listdir)

    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    assert listdir_calls == []
    assert second.json() == first_payload


def test_full_true_bypasses_fast_path_and_refreshes_root_row(
    client, auth_headers, tmp_path, monkeypatch, run_db
):
    # Same reconstructable matched setup as the fast-path test above:
    # ``local_title`` equals the folder name so disk and DB-only item
    # construction agree.
    folders = [("Alpha (2020)", 2020, 101), ("Beta 2021", 2021, 102)]
    for folder_name, _year, _tmdb_id in folders:
        (tmp_path / folder_name).mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Full Override Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    for folder_name, year, tmdb_id in folders:
        match = client.post(
            "/v1/matches",
            headers=auth_headers,
            json={
                "source_id": source_id,
                "media_type": "movie",
                "local_title": folder_name,
                "local_year": year,
                "local_folder_path": folder_name,
                "tmdb_id": tmdb_id,
            },
        )
        assert match.status_code == 201

    async def read_root_rows(db):
        from sqlalchemy import select

        result = await db.execute(
            select(ScanFingerprint).where(
                ScanFingerprint.source_id == source_id,
                ScanFingerprint.folder_key == "",
            )
        )
        return [(row.id, row.updated_at) for row in result.scalars().all()]

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    first_payload = first.json()
    assert {item["title"] for item in first_payload["items"]} == {
        "Alpha (2020)",
        "Beta 2021",
    }

    root_rows = run_db(read_root_rows)
    assert len(root_rows) == 1
    root_id, first_updated_at = root_rows[0]
    assert first_updated_at is not None

    listdir_calls = []
    real_listdir = os.listdir

    def counting_listdir(path="."):
        listdir_calls.append(path)
        return real_listdir(path)

    monkeypatch.setattr(os, "listdir", counting_listdir)

    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    assert listdir_calls == []
    assert second.json() == first_payload

    # Backdate the root row so the refresh assertion below does not depend
    # on timestamps differing within the same second.
    backdated = datetime.utcnow() - timedelta(days=1)

    async def backdate_root(db):
        from sqlalchemy import select

        result = await db.execute(
            select(ScanFingerprint).where(
                ScanFingerprint.source_id == source_id,
                ScanFingerprint.folder_key == "",
            )
        )
        row = result.scalar_one()
        row.updated_at = backdated
        await db.commit()

    run_db(backdate_root)
    listdir_calls.clear()

    third = client.get(
        f"/v1/sources/{source_id}/items",
        headers=auth_headers,
        params={"media_type": "all", "filter": "all", "full": "true"},
    )
    assert third.status_code == 200
    assert len(listdir_calls) >= 1
    assert third.json() == first_payload

    root_rows_after = run_db(read_root_rows)
    assert len(root_rows_after) == 1
    assert root_rows_after[0][0] == root_id
    assert root_rows_after[0][1] > backdated
    assert root_rows_after[0][1] >= first_updated_at


def test_new_folder_appears_despite_stored_root_row(
    client, auth_headers, tmp_path
):
    (tmp_path / "Alpha (2020)").mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "New Folder Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    match = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": "movie",
            "local_title": "Alpha (2020)",
            "local_year": 2020,
            "local_folder_path": "Alpha (2020)",
            "tmdb_id": 101,
        },
    )
    assert match.status_code == 201

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    assert {item["title"] for item in first.json()["items"]} == {"Alpha (2020)"}

    (tmp_path / "Gamma 2022").mkdir()
    # Bump the root mtime so the change is visible regardless of filesystem
    # mtime granularity.
    root_stat = tmp_path.stat()
    os.utime(tmp_path, (root_stat.st_atime, root_stat.st_mtime + 10))

    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    payload = second.json()
    assert {item["title"] for item in payload["items"]} == {
        "Alpha (2020)",
        "Gamma 2022",
    }
    gamma = next(item for item in payload["items"] if item["title"] == "Gamma 2022")
    assert gamma["matched"] is False
    assert gamma["match_id"] is None


def test_deleted_match_reflected_despite_unchanged_root_mtime(
    client, auth_headers, tmp_path, run_db
):
    for folder_name in ["Alpha (2020)", "Beta 2021"]:
        (tmp_path / folder_name).mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Deleted Match Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    for folder_name, year, tmdb_id in [
        ("Alpha (2020)", 2020, 101),
        ("Beta 2021", 2021, 102),
    ]:
        match = client.post(
            "/v1/matches",
            headers=auth_headers,
            json={
                "source_id": source_id,
                "media_type": "movie",
                "local_title": folder_name,
                "local_year": year,
                "local_folder_path": folder_name,
                "tmdb_id": tmdb_id,
            },
        )
        assert match.status_code == 201

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    first_beta = next(
        item for item in first.json()["items"] if item["title"] == "Beta 2021"
    )
    assert first_beta["matched"] is True

    async def delete_beta_match(db):
        from sqlalchemy import select

        result = await db.execute(
            select(ManualMatch).where(
                ManualMatch.local_folder_path == "Beta 2021"
            )
        )
        beta = result.scalar_one()
        beta_id = beta.id
        await db.delete(beta)
        await db.commit()
        return beta_id

    run_db(delete_beta_match)

    # No filesystem writes since the first scan, so the root mtime is
    # unchanged; the intact guard must force the full path and reflect the
    # deletion.
    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    payload = second.json()
    assert payload["total_items"] == 2
    assert payload["matched_count"] == 1
    assert payload["unmatched_count"] == 1
    beta = next(item for item in payload["items"] if item["title"] == "Beta 2021")
    assert beta["matched"] is False
    assert beta["match_id"] is None
    alpha = next(
        item for item in payload["items"] if item["title"] == "Alpha (2020)"
    )
    assert alpha["matched"] is True

def test_inserted_match_reflected_despite_unchanged_root_mtime(
    client, auth_headers, tmp_path, run_db
):
    for folder_name in ["Alpha (2020)", "Beta 2021"]:
        (tmp_path / folder_name).mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Inserted Match Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    # Only Alpha is matched initially.
    match = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": "movie",
            "local_title": "Alpha (2020)",
            "local_year": 2020,
            "local_folder_path": "Alpha (2020)",
            "tmdb_id": 101,
        },
    )
    assert match.status_code == 201

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    first_beta = next(
        item for item in first.json()["items"] if item["title"] == "Beta 2021"
    )
    assert first_beta["matched"] is False

    # Insert a match row directly (no filesystem change, root mtime unchanged).
    async def insert_beta_match(db):
        db.add(
            ManualMatch(
                source_id=source_id,
                media_type="movie",
                local_title="Beta 2021",
                local_year=2021,
                local_folder_path="Beta 2021",
                tmdb_id=102,
            )
        )
        await db.commit()

    run_db(insert_beta_match)

    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    payload = second.json()
    assert payload["matched_count"] == 2
    assert payload["unmatched_count"] == 0
    beta = next(item for item in payload["items"] if item["title"] == "Beta 2021")
    assert beta["matched"] is True
    assert beta["tmdb_id"] == 102


def test_scan_404_does_not_stamp_last_scanned_at(client, auth_headers, tmp_path, run_db):
    (tmp_path / "Alpha (2020)").mkdir()
    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Untouched Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]
    assert source.json()["last_scanned_at"] is None

    missing = client.get("/v1/sources/999999/items", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Source not found"

    # Existing source must remain unstamped; the 404 must not have side effects.
    detail = client.get(f"/v1/sources/{source_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["last_scanned_at"] is None

    async def fetch_last_scanned_at(db):
        from sqlalchemy import select
        result = await db.execute(
            select(RegisteredSource).where(RegisteredSource.id == source_id)
        )
        return result.scalar_one().last_scanned_at

    assert run_db(fetch_last_scanned_at) is None


def test_renamed_folder_orphans_old_row_and_processes_new_folder(
    client, auth_headers, tmp_path
):
    (tmp_path / "Alpha (2020)").mkdir()

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Rename Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    match = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": "movie",
            "local_title": "Alpha (2020)",
            "local_year": 2020,
            "local_folder_path": "Alpha (2020)",
            "tmdb_id": 101,
        },
    )
    assert match.status_code == 201
    match_id = match.json()["id"]

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    assert [item["title"] for item in first.json()["items"]] == ["Alpha (2020)"]
    assert first.json()["items"][0]["matched"] is True

    # Rename the folder on disk (no delete+recreate of match row).
    os.rename(tmp_path / "Alpha (2020)", tmp_path / "Alpha Renamed (2020)")
    root_stat = tmp_path.stat()
    os.utime(tmp_path, ns=(root_stat.st_atime_ns, root_stat.st_mtime_ns + 1_000_000_000))

    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    payload = second.json()
    titles = [item["title"] for item in payload["items"]]
    # Renamed folder is discovered as a new unmatched item; the old match row is
    # orphaned (still points at the old folder_path) and appears as a DB-only item.
    assert "Alpha Renamed (2020)" in titles
    renamed = next(item for item in payload["items"] if item["title"] == "Alpha Renamed (2020)")
    assert renamed["matched"] is False
    assert renamed["match_id"] is None

    orphan = next(item for item in payload["items"] if item["folder_path"] == "Alpha (2020)")
    assert orphan["matched"] is True
    assert orphan["match_id"] == match_id
    assert orphan["tmdb_id"] == 101


def test_empty_source_folder_scan_is_stable_and_no_crash(client, auth_headers, tmp_path):
    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Empty Source",
            "source_type": "manual",
            "base_path": str(tmp_path),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    params = {"media_type": "all", "filter": "all"}
    first = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert first.status_code == 200
    payload = first.json()
    assert payload["total_items"] == 0
    assert payload["matched_count"] == 0
    assert payload["unmatched_count"] == 0
    assert payload["items"] == []

    # Second scan should also be clean/stable (no crash, same empty result).
    second = client.get(
        f"/v1/sources/{source_id}/items", headers=auth_headers, params=params
    )
    assert second.status_code == 200
    assert second.json() == payload



def test_source_folders_lists_one_level_with_relative_paths(
    client, auth_headers, tmp_path
):
    library = tmp_path / "movies"
    (library / "Alpha (2020)" / "extras").mkdir(parents=True)
    (library / "beta 2021" / "featurettes").mkdir(parents=True)
    (library / ".hidden").mkdir()
    (library / "note.txt").write_text("not a directory", encoding="utf-8")

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={
            "name": "Tree Source",
            "source_type": "manual",
            "base_path": str(library),
        },
    )
    assert source.status_code == 201
    source_id = source.json()["id"]

    root = client.get(f"/v1/sources/{source_id}/folders", headers=auth_headers)
    assert root.status_code == 200
    root_payload = root.json()
    assert root_payload["source_id"] == source_id
    assert root_payload["path"] == ""
    assert [folder["name"] for folder in root_payload["folders"]] == [
        "Alpha (2020)",
        "beta 2021",
    ]
    assert [folder["path"] for folder in root_payload["folders"]] == [
        "Alpha (2020)",
        "beta 2021",
    ]

    nested = client.get(
        f"/v1/sources/{source_id}/folders",
        headers=auth_headers,
        params={"path": "Alpha (2020)"},
    )
    assert nested.status_code == 200
    nested_payload = nested.json()
    assert nested_payload["path"] == "Alpha (2020)"
    assert nested_payload["folders"] == [
        {"name": "extras", "path": "Alpha (2020)/extras"}
    ]


@pytest.mark.parametrize("path", ["..", "../sibling", "/etc", "Alpha (2020)/../.."])
def test_source_folders_rejects_paths_outside_the_source(
    client, auth_headers, tmp_path, path
):
    library = tmp_path / "library"
    (library / "Alpha (2020)").mkdir(parents=True)

    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={"name": "Escape Source", "source_type": "manual", "base_path": str(library)},
    )
    source_id = source.json()["id"]

    response = client.get(
        f"/v1/sources/{source_id}/folders",
        headers=auth_headers,
        params={"path": path},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Folder path must stay inside the source root"


def test_source_folders_missing_source_and_folder(client, auth_headers, tmp_path):
    assert client.get("/v1/sources/999/folders", headers=auth_headers).status_code == 404

    library = tmp_path / "library"
    library.mkdir()
    source = client.post(
        "/v1/sources",
        headers=auth_headers,
        json={"name": "Missing Folder", "source_type": "manual", "base_path": str(library)},
    )
    source_id = source.json()["id"]

    missing = client.get(
        f"/v1/sources/{source_id}/folders",
        headers=auth_headers,
        params={"path": "Nope"},
    )
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Folder not found"


def test_source_folders_requires_api_key(client, tmp_path):
    response = client.get("/v1/sources/1/folders")
    assert response.status_code in (401, 403)
