"""Runtime coverage for source registration and item scanning."""

from datetime import datetime
from pathlib import Path

import pytest

from app.models import ManualMatch, RegisteredSource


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
