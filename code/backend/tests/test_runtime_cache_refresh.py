"""Runtime coverage for background refresh of frequently accessed cache entries."""

import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.main import app
from app.models import CachedImage, CachedMetadata, CachedMetadataAccess, Setting
from app.services import cache_refresh
from app.services.metadata import CacheService

ROOT = Path(__file__).resolve().parents[3]

CONFIG_FIELDS = (
    "cache_refresh_enabled",
    "cache_refresh_threshold",
    "cache_refresh_window_minutes",
    "cache_refresh_lead_minutes",
    "cache_refresh_interval_minutes",
    "cache_refresh_max_entries",
    "cache_refresh_failure_cooldown_minutes",
)


def _seed(db, entries, expires_at, count=5, window_started=None, last_accessed=None, attempt=None):
    for media_type, tmdb_id, provider in entries:
        db.add(
            CachedMetadata(
                media_type=media_type,
                tmdb_id=tmdb_id,
                provider=provider,
                raw_json=json.dumps(
                    {
                        "tmdb_id": tmdb_id,
                        "title": "Old title",
                        "images": {"posters": []},
                        "provider": provider,
                    }
                ),
                expires_at=expires_at,
            )
        )
        db.add(
            CachedMetadataAccess(
                media_type=media_type,
                tmdb_id=tmdb_id,
                provider=provider,
                access_count=count,
                window_started_at=window_started or datetime.utcnow(),
                last_accessed_at=last_accessed or datetime.utcnow(),
                last_refresh_attempt_at=attempt,
            )
        )


def _access_rows(run_db):
    async def read(db):
        rows = (
            await db.execute(
                select(CachedMetadataAccess).order_by(CachedMetadataAccess.tmdb_id)
            )
        ).scalars().all()
        return {
            row.tmdb_id: (
                row.access_count,
                row.window_started_at,
                row.last_accessed_at,
                row.last_refresh_attempt_at,
                row.last_refreshed_at,
            )
            for row in rows
        }

    return run_db(read)


def _cached_row(run_db, tmdb_id):
    async def read(db):
        row = (
            await db.execute(
                select(CachedMetadata).where(CachedMetadata.tmdb_id == tmdb_id)
            )
        ).scalar_one_or_none()
        return None if row is None else (row.raw_json, row.expires_at)

    return run_db(read)


def _setting(run_db, key):
    async def read(db):
        row = (
            await db.execute(select(Setting).where(Setting.key == key))
        ).scalar_one_or_none()
        return row.value if row else None

    return run_db(read)


def test_access_counting_tracks_detail_and_cached_images_only(
    client, auth_headers, run_db, stub_tmdb, image_cache_dir
):
    stub_tmdb.details = {"tmdb_id": 101, "title": "Movie", "vote_average": 7.0, "vote_count": 1}
    stub_tmdb.images = {"posters": [{"file_path": "/poster.jpg"}]}
    for path in ("/v1/metadata/101", "/v1/metadata/101", "/v1/metadata/101/images"):
        response = client.get(path, headers=auth_headers, params={"media_type": "movie"})
        assert response.status_code == 200

    rows = _access_rows(run_db)
    assert rows[101][0] == 3
    assert rows[101][4] is None

    # Search and image-proxy reads are explicitly not counted.
    stub_tmdb.search_results = []
    assert client.get(
        "/v1/metadata/search",
        params={"q": "Movie", "media_type": "movie"},
        headers=auth_headers,
    ).status_code == 200

    (image_cache_dir / "refresh-poster.jpg").write_bytes(b"bytes")
    async def seed_image(db):
        db.add(
            CachedImage(
                image_path="/refresh-poster.jpg",
                provider="tmdb",
                content_type="image/jpeg",
                file_size=5,
                file_path=str(image_cache_dir / "refresh-poster.jpg"),
                expires_at=datetime.utcnow() + timedelta(days=1),
            )
        )
        await db.commit()

    run_db(seed_image)
    proxied = client.get("/v1/images/w500/refresh-poster.jpg", headers=auth_headers)
    assert proxied.status_code == 200
    assert proxied.headers["X-Cache"] == "HIT"

    # The freshness check used by bulk import must not record an access either.
    async def freshness_check(db):
        return await CacheService(db).get_cached_metadata("movie", 101, "tmdb")

    assert run_db(freshness_check) is not None
    assert _access_rows(run_db)[101][0] == 3

    # An elapsed window resets the counter and starts a fresh window.
    stale = datetime.utcnow() - timedelta(days=2)
    async def age_window(db):
        await db.execute(
            update(CachedMetadataAccess)
            .where(CachedMetadataAccess.tmdb_id == 101)
            .values(window_started_at=stale, last_accessed_at=stale)
        )
        await db.commit()

    run_db(age_window)
    assert client.get(
        "/v1/metadata/101", headers=auth_headers, params={"media_type": "movie"}
    ).status_code == 200

    rows = _access_rows(run_db)
    assert rows[101][0] == 1
    assert rows[101][1] > stale
    assert rows[101][2] > stale


def test_candidate_selection_filters_expiry_threshold_window_cooldown_and_max(run_db):
    now = datetime.utcnow()
    near = now + timedelta(minutes=20)
    slightly_later = now + timedelta(minutes=30)
    fresh_window = now - timedelta(minutes=30)
    old_window = now - timedelta(days=2)
    recent_attempt = now - timedelta(minutes=5)

    async def seed(db):
        _seed(db, [("movie", 1, "tmdb")], near, window_started=fresh_window)
        _seed(db, [("movie", 2, "tmdb")], now + timedelta(days=2), window_started=fresh_window)
        _seed(db, [("movie", 3, "tmdb")], now - timedelta(minutes=5), window_started=fresh_window)
        _seed(db, [("movie", 4, "tmdb")], slightly_later, count=2, window_started=fresh_window)
        _seed(db, [("movie", 5, "tmdb")], slightly_later, window_started=old_window)
        _seed(db, [("movie", 6, "tmdb")], slightly_later, last_accessed=old_window)
        _seed(db, [("movie", 7, "tmdb")], slightly_later, attempt=recent_attempt)
        _seed(db, [("movie", 8, "tmdb")], slightly_later, window_started=fresh_window)
        await db.commit()

    run_db(seed)
    config = cache_refresh.default_config()

    async def select(db, cfg):
        return await cache_refresh.select_refresh_candidates(db, cfg)

    assert run_db(lambda db: select(db, {**config, "max_entries": 1})) == [
        ("movie", 1, "tmdb")
    ]
    assert sorted(
        run_db(lambda db: select(db, config)),
        key=lambda entry: entry[1],
    ) == [("movie", 1, "tmdb"), ("movie", 8, "tmdb")]


def test_refresh_extends_expiry_and_resets_access_counter(run_db, stub_tmdb):
    old_expiry = datetime.utcnow() + timedelta(minutes=20)

    async def seed(db):
        _seed(db, [("movie", 101, "tmdb")], old_expiry)
        await db.commit()

    run_db(seed)
    stub_tmdb.details = {"tmdb_id": 101, "title": "Fresh title", "vote_average": 9.0, "vote_count": 12}
    stub_tmdb.images = {"posters": [{"file_path": "/fresh.jpg"}]}

    status = asyncio.run(cache_refresh.run_refresh_cycle("job-refresh", {"tmdb": stub_tmdb}))
    assert status["job_id"] == "job-refresh"
    assert status["state"] == "completed"
    assert status["phase"] == "complete"
    assert status["running"] is False
    assert status["total"] == 1
    assert status["refreshed"] == 1
    assert status["skipped"] == 0
    assert status["failed"] == 0
    assert status["last_error"] is None
    assert status["started_at"] and status["finished_at"]

    raw_json, new_expiry = _cached_row(run_db, 101)
    payload = json.loads(raw_json)
    assert payload["title"] == "Fresh title"
    assert payload["images"] == {"posters": [{"file_path": "/fresh.jpg"}]}
    assert payload["provider"] == "tmdb"
    assert new_expiry > old_expiry + timedelta(days=1)

    count, window_started, _, attempt, refreshed_at = _access_rows(run_db)[101]
    assert count == 1
    assert window_started > datetime.utcnow() - timedelta(minutes=5)
    assert refreshed_at is not None
    assert attempt is None
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "0"


class _FailingProvider:
    provider = "tmdb"

    async def get_details(self, tmdb_id, media_type):
        raise RuntimeError("secret-token-abcdef")

    async def get_images(self, tmdb_id, media_type):
        raise AssertionError("should not be reached")


def test_provider_failure_keeps_cache_and_applies_cooldown(run_db, caplog):
    expiry = datetime.utcnow() + timedelta(minutes=20)

    async def seed(db):
        _seed(db, [("movie", 55, "tmdb")], expiry)
        await db.commit()

    run_db(seed)
    original_json, original_expiry = _cached_row(run_db, 55)

    with caplog.at_level("WARNING"):
        status = asyncio.run(
            cache_refresh.run_refresh_cycle("job-failure", {"tmdb": _FailingProvider()})
        )

    assert status["state"] == "completed"
    assert status["failed"] == 1
    assert status["refreshed"] == 0
    assert status["last_error"] == "RuntimeError: provider refresh failed"
    assert "secret-token-abcdef" not in json.dumps(status)
    assert "secret-token-abcdef" not in caplog.text
    assert _cached_row(run_db, 55) == (original_json, original_expiry)

    count, _, _, attempt, refreshed_at = _access_rows(run_db)[55]
    assert count == 5
    assert attempt is not None
    assert refreshed_at is None
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "0"

    async def select(db):
        return await cache_refresh.select_refresh_candidates(db, cache_refresh.default_config())

    assert run_db(select) == []


def test_duplicate_start_is_blocked_and_guard_always_clears(client, auth_headers, run_db, stub_tmdb):
    async def guard_twice():
        first = await cache_refresh.try_start_refresh()
        second = await cache_refresh.try_start_refresh()
        return first, second

    first, second = asyncio.run(guard_twice())
    assert first and second is None
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "1"
    asyncio.run(cache_refresh._clear_running_flag())

    async def set_guard(db):
        row = (
            await db.execute(
                select(Setting).where(Setting.key == cache_refresh.RUNNING_KEY)
            )
        ).scalar_one_or_none()
        if row:
            row.value = "1"
        else:
            db.add(Setting(key=cache_refresh.RUNNING_KEY, value="1"))
        await db.commit()

    run_db(set_guard)
    blocked = client.post("/v1/cache-refresh/start", headers=auth_headers)
    assert blocked.status_code == 409
    assert "already running" in blocked.json()["detail"]
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "1"

    async def clear_guard(db):
        row = (
            await db.execute(
                select(Setting).where(Setting.key == cache_refresh.RUNNING_KEY)
            )
        ).scalar_one()
        row.value = "0"
        await db.commit()

    run_db(clear_guard)
    started = client.post("/v1/cache-refresh/start", headers=auth_headers)
    assert started.status_code == 202
    assert started.json()["job_id"]
    assert started.json()["state"] in {"running", "completed"}
    assert client.get("/v1/cache-refresh/status", headers=auth_headers).status_code == 200
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "0"

    # A failing cycle also clears the guard.
    expiry = datetime.utcnow() + timedelta(minutes=20)
    async def seed(db):
        _seed(db, [("movie", 77, "tmdb")], expiry)
        await db.commit()

    run_db(seed)
    stub_tmdb.get_details = _FailingProvider().get_details
    failed = client.post("/v1/cache-refresh/start", headers=auth_headers)
    assert failed.status_code == 202
    assert client.get("/v1/cache-refresh/status", headers=auth_headers).json()["failed"] == 1
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "0"


def test_settings_defaults_round_trip_and_validation(client, auth_headers, run_db):
    defaults = client.get("/v1/settings", headers=auth_headers)
    assert defaults.status_code == 200
    body = defaults.json()
    expected = cache_refresh.default_config()
    for field in CONFIG_FIELDS:
        assert body[field] == expected[field.split("cache_refresh_", 1)[1]]

    payload = {
        "cache_refresh_enabled": False,
        "cache_refresh_threshold": 7,
        "cache_refresh_window_minutes": 720,
        "cache_refresh_lead_minutes": 30,
        "cache_refresh_interval_minutes": 5,
        "cache_refresh_max_entries": 12,
        "cache_refresh_failure_cooldown_minutes": 90,
    }
    patched = client.patch("/v1/settings", headers=auth_headers, json=payload)
    assert patched.status_code == 200
    assert all(patched.json()[key] == value for key, value in payload.items())
    assert client.get("/v1/settings", headers=auth_headers).json() == patched.json()

    async def stored(db):
        rows = (
            await db.execute(select(Setting).where(Setting.key.in_(cache_refresh.CONFIG_KEYS)))
        ).scalars().all()
        return {row.key: row.value for row in rows}

    values = run_db(stored)
    assert values["cache_refresh_threshold"] == "7"
    assert values["cache_refresh_enabled"] == "false"


@pytest.mark.parametrize(
    "payload",
    [
        {"cache_refresh_threshold": 1},
        {"cache_refresh_threshold": 1001},
        {"cache_refresh_window_minutes": 0},
        {"cache_refresh_window_minutes": 10081},
        {"cache_refresh_lead_minutes": 0},
        {"cache_refresh_lead_minutes": 1441},
        {"cache_refresh_interval_minutes": 0},
        {"cache_refresh_interval_minutes": 10081},
        {"cache_refresh_max_entries": 0},
        {"cache_refresh_max_entries": 501},
        {"cache_refresh_failure_cooldown_minutes": 0},
        {"cache_refresh_failure_cooldown_minutes": 10081},
        {"cache_refresh_window_minutes": 10, "cache_refresh_lead_minutes": 60},
    ],
)
def test_settings_reject_invalid_cache_refresh_values(client, auth_headers, payload):
    response = client.patch("/v1/settings", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_cache_refresh_api_contract_and_router_registration():
    router_source = (ROOT / "code/backend/app/api/v1/cache_refresh.py").read_text()
    init_source = (ROOT / "code/backend/app/api/v1/__init__.py").read_text()
    config_source = (ROOT / "code/backend/app/core/config.py").read_text()
    settings_source = (ROOT / "code/backend/app/api/v1/settings.py").read_text()
    service_source = (ROOT / "code/backend/app/services/cache_refresh.py").read_text()

    assert '@router.get("/status", response_model=CacheRefreshStatusResponse)' in router_source
    assert '@router.post(' in router_source
    assert 'status_code=status.HTTP_202_ACCEPTED' in router_source
    assert 'include_router(cache_refresh.router, prefix="/cache-refresh"' in init_source
    assert 'RUNNING_KEY = "cache_refresh_running"' in service_source
    assert 'STATUS_KEY = "cache_refresh_status"' in service_source

    for field in CONFIG_FIELDS:
        assert field in settings_source
    assert "CACHE_REFRESH_ENABLED" in config_source
    assert "CACHE_REFRESH_MAX_ENTRIES" in config_source


def test_scheduled_cycle_refreshes_with_real_provider_resolution(run_db, monkeypatch):
    """With no overrides, the background tick resolves real providers and refreshes."""
    from app.api.v1 import metadata as metadata_api

    class _FakeProvider:
        provider = "tmdb"

        async def get_details(self, tmdb_id, media_type):
            return {"tmdb_id": tmdb_id, "title": "Scheduled title"}

        async def get_images(self, tmdb_id, media_type):
            return {"posters": [{"file_path": "/scheduled.jpg"}]}

    fake = _FakeProvider()

    async def fake_tmdb(*args, **kwargs):
        return fake

    async def unavailable(*args, **kwargs):
        raise HTTPException(status_code=503, detail="not configured")

    app.dependency_overrides.clear()
    monkeypatch.setattr(metadata_api, "get_tmdb_provider", fake_tmdb)
    monkeypatch.setattr(metadata_api, "get_tvdb_provider", unavailable)
    monkeypatch.setattr(metadata_api, "get_omdb_provider", unavailable)

    old_expiry = datetime.utcnow() + timedelta(minutes=20)

    async def seed(db):
        _seed(db, [("movie", 202, "tmdb")], old_expiry)
        await db.commit()

    run_db(seed)

    status = asyncio.run(cache_refresh.run_scheduled_cycle())
    assert status is not None
    assert status["state"] == "completed"
    assert status["phase"] == "complete"
    assert status["total"] == 1
    assert status["refreshed"] == 1
    assert status["failed"] == 0
    assert status["last_error"] is None

    raw_json, new_expiry = _cached_row(run_db, 202)
    payload = json.loads(raw_json)
    assert payload["title"] == "Scheduled title"
    assert payload["images"] == {"posters": [{"file_path": "/scheduled.jpg"}]}
    assert payload["provider"] == "tmdb"
    assert new_expiry > old_expiry + timedelta(days=1)

    count, window_started, _, attempt, refreshed_at = _access_rows(run_db)[202]
    assert count == 1
    assert window_started > datetime.utcnow() - timedelta(minutes=5)
    assert attempt is None
    assert refreshed_at is not None
    assert _setting(run_db, cache_refresh.RUNNING_KEY) == "0"


def test_scheduled_cycle_defers_without_touching_bulk_import_state(run_db):
    async def seed(db):
        db.add_all(
            [
                Setting(key="bulk_import_running", value="1"),
                Setting(key="bulk_import_status", value='{"phase": "importing"}'),
            ]
        )
        await db.commit()

    run_db(seed)
    asyncio.run(cache_refresh.run_scheduled_cycle())
    assert _setting(run_db, "bulk_import_running") == "1"
    assert _setting(run_db, "bulk_import_status") == '{"phase": "importing"}'
    assert _setting(run_db, cache_refresh.STATUS_KEY) is not None

    async def status(db):
        return await cache_refresh.get_status(db)

    deferred = run_db(status)
    assert deferred["state"] == "skipped"
    assert deferred["phase"] == "deferred"
    assert deferred["running"] is False
    assert _setting(run_db, cache_refresh.RUNNING_KEY) is None


def test_scheduler_start_stop_cancels_and_awaits_task():
    with TestClient(app) as test_client:
        task = test_client.app.state.cache_refresh_task
        assert task is not None
        assert not task.done()
        assert test_client.app.state.cache_refresh_stop is not None

    assert task.done()
    assert task.cancelled()
    assert app.state.cache_refresh_task is None
    assert app.state.cache_refresh_stop is None


def test_scheduler_interval_is_injectable(monkeypatch):
    ticks = []

    async def fake_cycle():
        ticks.append(True)

    monkeypatch.setattr(cache_refresh, "run_scheduled_cycle", fake_cycle)

    async def exercise():
        task = cache_refresh.start_scheduler(app, tick_seconds=0.01)
        await asyncio.sleep(0.06)
        await cache_refresh.stop_scheduler(app)
        return task

    task = asyncio.run(exercise())
    assert ticks
    assert task.cancelled()
