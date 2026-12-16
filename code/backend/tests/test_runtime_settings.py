"""Runtime coverage for settings, cache TTL, cleanup, and purge behavior."""

import re
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import delete, select, update

from app.api.v1.settings import mask_api_key
from app.models import CachedImage, CachedMetadata, CachedMetadataAccess, CachedSearch
from app.services.cache_refresh import default_config as cache_refresh_defaults
from app.services.metadata import CacheService


def test_settings_defaults_and_masked_provider_key(client, auth_headers):
    response = client.get("/v1/settings", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["tmdb_api_key"] is None
    assert body["cache_ttl_days"] == 30
    assert body["image_cache_enabled"] is True
    assert body["enabled_providers"] == ["tmdb", "tvdb", "omdb", "anilist"]
    expected_refresh = cache_refresh_defaults()
    for key, value in expected_refresh.items():
        assert body[f"cache_refresh_{key}"] == value


def test_settings_patch_updates_masked_key_ttl_and_image_cache(client, auth_headers):
    patched = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={
            "tmdb_api_key": "tmdb_abcdefghijklmnop",
            "cache_ttl_days": 7,
            "image_cache_enabled": False,
            "cache_refresh_enabled": False,
            "cache_refresh_threshold": 9,
            "cache_refresh_window_minutes": 600,
            "cache_refresh_lead_minutes": 25,
            "cache_refresh_interval_minutes": 30,
            "cache_refresh_max_entries": 40,
            "cache_refresh_failure_cooldown_minutes": 120,
        },
    )

    assert patched.status_code == 200
    body = patched.json()
    assert body["tmdb_api_key"] == "tmdb*************mnop"
    assert body["cache_ttl_days"] == 7
    assert body["image_cache_enabled"] is False
    assert body["cache_refresh_enabled"] is False
    assert body["cache_refresh_threshold"] == 9
    assert body["cache_refresh_window_minutes"] == 600
    assert body["cache_refresh_lead_minutes"] == 25
    assert body["cache_refresh_interval_minutes"] == 30
    assert body["cache_refresh_max_entries"] == 40
    assert body["cache_refresh_failure_cooldown_minutes"] == 120

    current = client.get("/v1/settings", headers=auth_headers)
    assert current.status_code == 200
    assert current.json() == body


def test_settings_patch_persists_enabled_providers(client, auth_headers):
    patched = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"enabled_providers": ["anilist", "tmdb"]},
    )

    assert patched.status_code == 200
    assert patched.json()["enabled_providers"] == ["tmdb", "anilist"]

    current = client.get("/v1/settings", headers=auth_headers)
    assert current.status_code == 200
    assert current.json()["enabled_providers"] == ["tmdb", "anilist"]

    empty = client.patch(
        "/v1/settings", headers=auth_headers, json={"enabled_providers": []}
    )
    assert empty.status_code == 200
    assert empty.json()["enabled_providers"] == []
    assert (
        client.get("/v1/settings", headers=auth_headers).json()["enabled_providers"]
        == []
    )


@pytest.mark.parametrize(
    "payload",
    [
        {"tmdb_api_key": ""},
        {"cache_ttl_days": 0},
        {"cache_ttl_days": 366},
        {"cache_refresh_threshold": 1},
        {"cache_refresh_window_minutes": 10081},
        {"cache_refresh_max_entries": 501},
        {"cache_refresh_failure_cooldown_minutes": 0},
        {"cache_refresh_window_minutes": 5, "cache_refresh_lead_minutes": 60},
    ],
)
def test_settings_patch_validation(client, auth_headers, payload):
    response = client.patch("/v1/settings", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_cache_cleanup_reports_deleted_expired_rows(client, auth_headers, run_db):
    now = datetime.utcnow()

    async def seed_cache(db):
        db.add_all(
            [
                CachedMetadata(
                    media_type="movie",
                    tmdb_id=1,
                    provider="tmdb",
                    raw_json='{"tmdb_id": 1, "title": "Old"}',
                    expires_at=now - timedelta(days=1),
                ),
                CachedMetadata(
                    media_type="movie",
                    tmdb_id=2,
                    provider="tmdb",
                    raw_json='{"tmdb_id": 2, "title": "Fresh"}',
                    expires_at=now + timedelta(days=1),
                ),
                CachedImage(
                    image_path="/old.jpg",
                    provider="tmdb",
                    content_type="image/jpeg",
                    file_size=3,
                    file_path="/tmp/old.jpg",
                    expires_at=now - timedelta(hours=1),
                ),
                CachedImage(
                    image_path="/fresh.jpg",
                    provider="tmdb",
                    content_type="image/jpeg",
                    file_size=4,
                    file_path="/tmp/fresh.jpg",
                    expires_at=now + timedelta(hours=1),
                ),
            ]
        )
        await db.commit()

    async def count_cache(db):
        metadata_count = len((await db.execute(select(CachedMetadata))).scalars().all())
        image_count = len((await db.execute(select(CachedImage))).scalars().all())
        return metadata_count, image_count

    run_db(seed_cache)
    assert run_db(count_cache) == (2, 2)

    response = client.post("/v1/settings/cache/cleanup", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["deleted_count"] == 2
    assert run_db(count_cache) == (1, 1)


def test_cache_cleanup_removes_stale_access_rows_without_changing_count(client, auth_headers, run_db):
    now = datetime.utcnow()

    async def seed(db):
        db.add_all(
            [
                CachedMetadata(
                    media_type="movie", tmdb_id=1, provider="tmdb", raw_json="{}",
                    expires_at=now - timedelta(days=1),
                ),
                CachedMetadata(
                    media_type="movie", tmdb_id=2, provider="tmdb", raw_json="{}",
                    expires_at=now + timedelta(days=1),
                ),
                CachedMetadataAccess(
                    media_type="movie", tmdb_id=1, provider="tmdb", access_count=4,
                    window_started_at=now, last_accessed_at=now,
                ),
                CachedMetadataAccess(
                    media_type="movie", tmdb_id=2, provider="tmdb", access_count=4,
                    window_started_at=now, last_accessed_at=now,
                ),
            ]
        )
        await db.commit()

    async def access_ids(db):
        rows = (await db.execute(select(CachedMetadataAccess))).scalars().all()
        return [row.tmdb_id for row in rows]

    run_db(seed)
    response = client.post("/v1/settings/cache/cleanup", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["deleted_count"] == 1
    assert run_db(access_ids) == [2]


def test_cache_ttl_expiry_and_hit_behavior(run_db):
    async def exercise_ttl(db):
        cache = CacheService(db)
        await cache.set_ttl_days(2)
        assert await cache.get_ttl_days() == 2

        payload = {"tmdb_id": 1, "title": "Cached", "vote_average": 7.0, "vote_count": 3}
        await cache.set_cached_metadata("movie", 1, "tmdb", payload)
        assert await cache.get_cached_metadata("movie", 1) == payload

        await db.execute(
            update(CachedMetadata)
            .where(
                CachedMetadata.media_type == "movie",
                CachedMetadata.tmdb_id == 1,
                CachedMetadata.provider == "tmdb",
            )
            .values(expires_at=datetime.utcnow() - timedelta(seconds=1))
        )
        await db.commit()

        assert await cache.get_cached_metadata("movie", 1) is None

    run_db(exercise_ttl)


def test_purge_clears_all_cached_metadata_and_images(run_db):
    async def seed_and_purge(db):
        db.add_all(
            [
                CachedMetadata(
                    media_type="movie",
                    tmdb_id=1,
                    provider="tmdb",
                    raw_json="{}",
                    expires_at=datetime.utcnow() + timedelta(days=1),
                ),
                CachedMetadata(
                    media_type="tv",
                    tmdb_id=2,
                    provider="tmdb",
                    raw_json="{}",
                    expires_at=datetime.utcnow() + timedelta(days=1),
                ),
                CachedImage(
                    image_path="/one.jpg",
                    provider="tmdb",
                    content_type="image/jpeg",
                    file_size=1,
                    file_path="/tmp/one.jpg",
                    expires_at=datetime.utcnow() + timedelta(days=1),
                ),
            ]
        )
        await db.commit()

        metadata_result = await db.execute(delete(CachedMetadata))
        image_result = await db.execute(delete(CachedImage))
        await db.commit()

        metadata_count = len((await db.execute(select(CachedMetadata))).scalars().all())
        image_count = len((await db.execute(select(CachedImage))).scalars().all())
        return metadata_result.rowcount, image_result.rowcount, metadata_count, image_count

    assert run_db(seed_and_purge) == (2, 1, 0, 0)


def test_purge_by_type_clears_only_selected_metadata(run_db):
    async def seed_and_purge_by_type(db):
        db.add_all(
            [
                CachedMetadata(
                    media_type="movie",
                    tmdb_id=1,
                    provider="tmdb",
                    raw_json="{}",
                    expires_at=datetime.utcnow() + timedelta(days=1),
                ),
                CachedMetadata(
                    media_type="tv",
                    tmdb_id=2,
                    provider="tmdb",
                    raw_json="{}",
                    expires_at=datetime.utcnow() + timedelta(days=1),
                ),
            ]
        )
        await db.commit()

        result = await db.execute(
            delete(CachedMetadata).where(CachedMetadata.media_type == "movie")
        )
        await db.commit()

        remaining = (await db.execute(select(CachedMetadata))).scalars().all()
        return result.rowcount, [(row.media_type, row.tmdb_id) for row in remaining]

    assert run_db(seed_and_purge_by_type) == (1, [("tv", 2)])


def test_provider_key_mask_short_values_are_unchanged():
    assert mask_api_key("tmdb_abcdefghijklmnop") == "tmdb*************mnop"
    assert mask_api_key("abcd1234") == "abcd1234"
    assert mask_api_key("short") == "short"
    assert mask_api_key(None) is None


def test_settings_ignore_deploy_only_names_and_example_is_placeholder_only(monkeypatch):
    from app.core.config import Settings

    deploy_only_names = [
        "TS_AUTHKEY",
        "TS_CERT_DOMAIN",
        "TS_DATA_DIR",
        "TS_STATE_DIR",
        "TS_EXTRA_ARGS",
        "TS_SERVE_CONFIG",
        "WEB_PORT",
        "DOCKER_GID",
        "CODEBASE_ROOT",
        "METADATARR_INITIAL_API_KEY",
        "COMPOSE_PROFILES",
        "COMPOSE_FILE",
    ]
    for name in deploy_only_names:
        monkeypatch.setenv(name, "not-a-real-secret")

    resolved = Settings()
    for name in deploy_only_names:
        assert not hasattr(resolved, name), f"{name} must not become a Settings field"
        assert name not in (resolved.model_extra or {}), f"{name} must be ignored"

    template_path = Path(__file__).resolve().parents[3] / "code" / ".env.example"
    template = template_path.read_text(encoding="utf-8")
    for name in Settings.model_fields:
        assert re.search(rf"^# {re.escape(name)}=", template, re.MULTILINE), (
            f"template missing Settings name {name}"
        )

    for line in template.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            assert not re.match(r"^[A-Z][A-Z0-9_]*\s*=", stripped), (
                f"active assignment in example template: {stripped}"
            )

    for pattern in [
        r"tskey-[A-Za-z0-9_-]{8,}",
        r"\bsk-[A-Za-z0-9]{16,}\b",
        r"\bghp_[A-Za-z0-9]{16,}\b",
        r"\bAKIA[A-Z0-9]{12,}\b",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"\bBearer\s+[A-Za-z0-9._-]{12,}",
        r"(?<!\w)[A-Fa-f0-9]{32,}(?!\w)",
        r"(?<![\w+/])[A-Za-z0-9+/]{40,}={0,2}(?![\w+/=])",
    ]:
        assert not re.search(pattern, template), f"example template resembles a live secret: {pattern}"

    for name in [
        "INITIAL_API_KEY",
        "METADATARR_INITIAL_API_KEY",
        "TS_AUTHKEY",
        "PLEX_TOKEN_ENCRYPTION_KEY",
        "PROVIDER_KEY_ENCRYPTION_KEY",
        "TVDB_API_KEY",
        "TVDB_PIN",
        "OMDB_API_KEY",
        "ANILIST_API_KEY",
    ]:
        value = re.search(rf"^# {name}=(.+)$", template, re.MULTILINE)
        assert value, f"template missing placeholder for {name}"
        assert "replace-with" in value.group(1), f"{name} is not a placeholder"


def test_cache_stats_reports_hit_count_increment(client, auth_headers, stub_tmdb, run_db):
    stub_tmdb.details = {
        "tmdb_id": 501,
        "title": "Stats Movie",
        "vote_average": 7.0,
        "vote_count": 5,
    }

    first = client.get(
        "/v1/metadata/501", params={"media_type": "movie"}, headers=auth_headers
    )
    second = client.get(
        "/v1/metadata/501", params={"media_type": "movie"}, headers=auth_headers
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert stub_tmdb.detail_calls == [(501, "movie")]

    stats = client.get("/v1/settings/cache/stats", headers=auth_headers)
    assert stats.status_code == 200
    body = stats.json()
    assert body["metadata_entries"] == 1
    assert body["hits"] == 1
    assert body["misses"] == 1
    assert body["hit_rate"] == 0.5
    assert body["db_size_bytes"] >= 0

    async def row(db):
        return (await db.execute(select(CachedMetadata))).scalar_one()

    assert run_db(row).hit_count == 1


def test_cache_purge_clears_all_cache_tables(client, auth_headers, run_db):
    now = datetime.utcnow()

    async def seed(db):
        db.add_all(
            [
                CachedMetadata(
                    media_type="movie",
                    tmdb_id=1,
                    provider="tmdb",
                    raw_json="{}",
                    expires_at=now + timedelta(days=1),
                ),
                CachedImage(
                    image_path="/x.jpg",
                    provider="tmdb",
                    content_type="image/jpeg",
                    file_size=1,
                    file_path="/tmp/x.jpg",
                    expires_at=now + timedelta(days=1),
                ),
                CachedSearch(
                    provider="tmdb",
                    query="Purge",
                    search_type="movie",
                    page=1,
                    year=0,
                    results_json="[]",
                    total_results=0,
                    expires_at=now + timedelta(days=1),
                ),
                CachedMetadataAccess(
                    media_type="movie",
                    tmdb_id=1,
                    provider="tmdb",
                    access_count=1,
                    window_started_at=now,
                    last_accessed_at=now,
                ),
            ]
        )
        await db.commit()

    run_db(seed)

    response = client.post("/v1/settings/cache/purge", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["deleted_metadata"] == 1
    assert body["deleted_images"] == 1
    assert body["deleted_searches"] == 1
    assert body["deleted_access"] == 1
    assert body["deleted_count"] == 4

    stats = client.get("/v1/settings/cache/stats", headers=auth_headers)
    assert stats.status_code == 200
    assert stats.json()["metadata_entries"] == 0
    assert stats.json()["search_entries"] == 0


def test_provider_connection_test_with_stub(client, auth_headers, stub_tmdb):
    stub_tmdb.search_results = [
        {"id": 1, "title": "ok", "vote_average": 0, "vote_count": 0}
    ]

    response = client.post("/v1/settings/providers/tmdb/test", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"provider": "tmdb", "ok": True}
    assert stub_tmdb.search_calls == [("test", "movie", None)]


def test_provider_connection_test_unknown_and_unconfigured(client, auth_headers):
    unknown = client.post("/v1/settings/providers/unknown/test", headers=auth_headers)
    assert unknown.status_code == 404

    unconfigured = client.post("/v1/settings/providers/tvdb/test", headers=auth_headers)
    assert unconfigured.status_code == 503


def test_provider_connection_test_maps_upstream_failure(
    client, auth_headers, stub_tmdb, monkeypatch
):
    async def fail(query, media_type, year=None):
        raise httpx.ConnectError("boom")

    monkeypatch.setattr(stub_tmdb, "search", fail)

    response = client.post("/v1/settings/providers/tmdb/test", headers=auth_headers)
    assert response.status_code == 502
    assert response.json()["detail"] == "TMDB connection failed"
