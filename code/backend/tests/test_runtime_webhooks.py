"""Runtime coverage for outbound webhook subscriptions and delivery."""

import asyncio
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select

from app.core.crypto import decrypt_webhook_secret, encrypt_webhook_secret
from app.core.database import async_session_maker
from app.models import (
    CachedMetadata,
    CachedMetadataAccess,
    WebhookDelivery,
    WebhookSubscription,
)
from app.services import cache_refresh, import_service, webhooks
from app.services.metadata import CacheService
from app.services.webhooks import set_webhook_config


class StubProvider:
    async def get_details(self, tmdb_id, media_type):
        return {"tmdb_id": tmdb_id, "title": "Webhook Stub", "vote_average": 7.0}

    async def get_images(self, tmdb_id, media_type):
        return {"posters": [], "backdrops": [], "logos": []}


def _set_config(run_db, **updates):
    async def update(db):
        await set_webhook_config(db, updates)

    run_db(update)


def _create_subscription(
    run_db, url="http://127.0.0.1:9/hook", secret="webhook-secret-value-123", active=True
):
    async def create(db):
        subscription = WebhookSubscription(
            url=url,
            description="test subscription",
            signing_secret=encrypt_webhook_secret(secret),
            is_active=active,
        )
        db.add(subscription)
        await db.commit()
        await db.refresh(subscription)
        return subscription.id

    return run_db(create)


def _delivery_rows(run_db):
    async def read(db):
        rows = (
            await db.execute(select(WebhookDelivery).order_by(WebhookDelivery.created_at))
        ).scalars().all()
        return [
            {
                "id": row.id,
                "subscription_id": row.subscription_id,
                "status": row.status,
                "attempt_count": row.attempt_count,
                "response_status": row.response_status,
                "payload": json.loads(row.payload),
            }
            for row in rows
        ]

    return run_db(read)


def _subscription_raw_secret(run_db, subscription_id):
    async def read(db):
        row = (
            await db.execute(
                select(WebhookSubscription).where(WebhookSubscription.id == subscription_id)
            )
        ).scalar_one()
        return row.signing_secret

    return run_db(read)


def _capture_delivery_schedule(monkeypatch):
    scheduled = []

    def fake_schedule(delivery_id):
        scheduled.append(delivery_id)

    monkeypatch.setattr(webhooks, "schedule_delivery", fake_schedule)
    return scheduled


def test_webhook_routes_require_api_key(client):
    requests = [
        ("GET", "/v1/webhooks", {}),
        ("POST", "/v1/webhooks", {"json": {"url": "http://127.0.0.1/hook"}}),
        ("PATCH", "/v1/webhooks/1", {"json": {"is_active": False}}),
        ("DELETE", "/v1/webhooks/1", {}),
        ("POST", "/v1/webhooks/1/test", {}),
    ]

    for method, path, kwargs in requests:
        response = client.request(method, path, **kwargs)
        assert response.status_code == 401, (method, path, response.text)


def test_webhook_crud_round_trip(client, auth_headers, run_db):
    enabled = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"webhook_allow_private_targets": True},
    )
    assert enabled.status_code == 200
    assert enabled.json()["webhook_allow_private_targets"] is True

    secret = "webhook-secret-value-123"
    created = client.post(
        "/v1/webhooks",
        headers=auth_headers,
        json={
            "url": "http://127.0.0.1:9/hook",
            "description": "First hook",
            "signing_secret": secret,
            "is_active": True,
        },
    )
    assert created.status_code == 201
    body = created.json()
    webhook_id = body["id"]
    assert body["is_active"] is True
    assert body["signing_secret"] != secret
    assert "*" in body["signing_secret"]
    assert secret not in created.text

    listed = client.get("/v1/webhooks", headers=auth_headers)
    assert listed.status_code == 200
    assert [row["id"] for row in listed.json()] == [webhook_id]
    assert secret not in listed.text

    updated = client.patch(
        f"/v1/webhooks/{webhook_id}",
        headers=auth_headers,
        json={
            "url": "http://127.0.0.1:10/second",
            "description": "Updated hook",
            "is_active": False,
            "signing_secret": "another-secret-value-456",
        },
    )
    assert updated.status_code == 200
    updated_body = updated.json()
    assert updated_body["url"] == "http://127.0.0.1:10/second"
    assert updated_body["description"] == "Updated hook"
    assert updated_body["is_active"] is False
    assert "another-secret-value-456" not in updated.text
    assert decrypt_webhook_secret(
        _subscription_raw_secret(run_db, webhook_id)
    ) == "another-secret-value-456"

    deleted = client.delete(f"/v1/webhooks/{webhook_id}", headers=auth_headers)
    assert deleted.status_code == 204
    assert deleted.text == ""
    assert client.get("/v1/webhooks", headers=auth_headers).json() == []


def test_webhook_secret_is_encrypted_at_rest_and_masked(client, auth_headers, run_db):
    client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"webhook_allow_private_targets": True},
    )
    secret = "encrypted-webhook-secret-789"

    created = client.post(
        "/v1/webhooks",
        headers=auth_headers,
        json={"url": "http://127.0.0.1:9/hook", "signing_secret": secret},
    )
    assert created.status_code == 201
    webhook_id = created.json()["id"]

    raw = _subscription_raw_secret(run_db, webhook_id)
    assert raw != secret
    assert decrypt_webhook_secret(raw) == secret

    short_secret = "short"
    short_created = client.post(
        "/v1/webhooks",
        headers=auth_headers,
        json={"url": "http://127.0.0.1:10/hook", "signing_secret": short_secret},
    )
    assert short_created.status_code == 201
    assert short_secret not in short_created.text
    assert short_created.json()["signing_secret"] == "*****"

    response = client.get("/v1/webhooks", headers=auth_headers)
    assert secret not in response.text
    secrets = {row["signing_secret"] for row in response.json()}
    assert secret not in secrets
    assert short_secret not in secrets
    assert "*" in response.json()[0]["signing_secret"]


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/hook",
        "http://localhost/hook",
        "http://10.0.0.5/hook",
        "http://192.168.1.5/hook",
        "http://169.254.1.5/hook",
        "http://[::1]/hook",
        "http://[fe80::1]/hook",
        "ftp://127.0.0.1/hook",
        "file:///etc/passwd",
        "http://user:password@127.0.0.1/hook",
    ],
)
def test_webhook_url_validation_blocks_private_and_unsafe_targets(
    client, auth_headers, url
):
    response = client.post(
        "/v1/webhooks", headers=auth_headers, json={"url": url}
    )
    assert response.status_code == 422, (url, response.text)


def test_webhook_private_target_opt_in_allows_local_receiver(client, auth_headers):
    blocked = client.post(
        "/v1/webhooks",
        headers=auth_headers,
        json={"url": "http://127.0.0.1:9/hook"},
    )
    assert blocked.status_code == 422

    enabled = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"webhook_allow_private_targets": True},
    )
    assert enabled.status_code == 200

    allowed = client.post(
        "/v1/webhooks",
        headers=auth_headers,
        json={"url": "http://127.0.0.1:9/hook"},
    )
    assert allowed.status_code == 201


def test_webhooks_disabled_by_default_create_no_rows_or_network(
    run_db, monkeypatch
):
    scheduled = _capture_delivery_schedule(monkeypatch)
    _create_subscription(run_db)

    async def write(db):
        cache = CacheService(db)
        await cache.set_cached_metadata(
            "movie", 603, "tmdb", {"tmdb_id": 603, "title": "Matrix"}, ttl_days=30
        )

    run_db(write)

    assert scheduled == []
    assert _delivery_rows(run_db) == []


def test_enabled_cache_write_creates_one_delivery_per_active_subscription(
    run_db, monkeypatch
):
    _set_config(run_db, enabled=True)
    active_one = _create_subscription(run_db, url="http://127.0.0.1:9/one")
    active_two = _create_subscription(run_db, url="http://127.0.0.1:9/two")
    _create_subscription(run_db, url="http://127.0.0.1:9/inactive", active=False)
    scheduled = _capture_delivery_schedule(monkeypatch)

    async def write(db):
        cache = CacheService(db)
        cached = await cache.set_cached_metadata(
            "movie",
            603,
            "tmdb",
            {"tmdb_id": 603, "title": "The Matrix"},
            ttl_days=30,
        )
        rows = (
            await db.execute(select(WebhookDelivery).order_by(WebhookDelivery.id))
        ).scalars().all()
        return cached, rows

    cached, rows = run_db(write)

    assert len(rows) == 2
    assert {row.subscription_id for row in rows} == {active_one, active_two}
    assert {row.status for row in rows} == {"pending"}
    assert sorted(scheduled) == sorted(row.id for row in rows)
    assert all(str(uuid.UUID(row.id)) == row.id for row in rows)

    payload = json.loads(rows[0].payload)
    assert payload["event"] == "cache.updated"
    assert payload["delivery_id"] == rows[0].id
    assert payload["provider"] == "tmdb"
    assert payload["media_type"] == "movie"
    assert payload["provider_item_id"] == 603
    assert payload["fetched_at"] == cached.fetched_at.isoformat()
    assert payload["expires_at"] == cached.expires_at.isoformat()
    assert payload["occurred_at"]


def test_cache_reads_do_not_emit_deliveries(run_db, monkeypatch):
    _set_config(run_db, enabled=True)
    _create_subscription(run_db)
    scheduled = _capture_delivery_schedule(monkeypatch)

    async def write_then_read(db):
        cache = CacheService(db)
        await cache.set_cached_metadata(
            "movie", 603, "tmdb", {"tmdb_id": 603, "title": "Matrix"}, ttl_days=30
        )
        before = len(
            (await db.execute(select(WebhookDelivery))).scalars().all()
        )
        cached = await cache.get_cached_metadata("movie", 603)
        after = len(
            (await db.execute(select(WebhookDelivery))).scalars().all()
        )
        return cached, before, after

    cached, before, after = run_db(write_then_read)

    assert cached["title"] == "Matrix"
    assert (before, after) == (1, 1)
    assert len(scheduled) == 1


def test_all_write_entry_points_route_through_single_emitter(run_db, monkeypatch):
    _set_config(run_db, enabled=True)
    _create_subscription(run_db)
    _capture_delivery_schedule(monkeypatch)

    async def exercise(db):
        cache = CacheService(db)
        counts = []

        await cache.set_cached_metadata(
            "movie", 1, "tmdb", {"tmdb_id": 1, "title": "Direct"}, ttl_days=30
        )
        counts.append(len((await db.execute(select(WebhookDelivery))).scalars().all()))

        item = SimpleNamespace(
            matched=True, tmdb_id=2, media_type="movie", title="Imported", year=2024
        )
        outcome = await import_service._import_one(
            item, {"tmdb": StubProvider()}, ["tmdb"]
        )
        counts.append(len((await db.execute(select(WebhookDelivery))).scalars().all()))

        now = datetime.utcnow()
        db.add(
            CachedMetadata(
                media_type="movie",
                tmdb_id=3,
                provider="tmdb",
                raw_json='{"tmdb_id": 3, "title": "Popular"}',
                expires_at=now + timedelta(minutes=30),
            )
        )
        db.add(
            CachedMetadataAccess(
                media_type="movie",
                tmdb_id=3,
                provider="tmdb",
                access_count=5,
                window_started_at=now,
                last_accessed_at=now,
            )
        )
        await db.commit()

        config = {
            "threshold": 3,
            "window_minutes": 1440,
            "lead_minutes": 60,
            "failure_cooldown_minutes": 60,
        }
        refreshed = await cache_refresh._refresh_one(
            ("movie", 3, "tmdb"), {"tmdb": StubProvider()}, config
        )
        counts.append(len((await db.execute(select(WebhookDelivery))).scalars().all()))
        return outcome, refreshed, counts

    outcome, refreshed, counts = run_db(exercise)

    assert outcome == "cached"
    assert refreshed == "refreshed"
    assert counts == [1, 2, 3]
    assert len(_delivery_rows(run_db)) == 3


def test_delivery_signs_exact_body_and_sends_expected_headers(run_db, monkeypatch):
    _set_config(run_db, enabled=True, allow_private_targets=True)
    secret = "hmac-signing-secret-123"
    _create_subscription(run_db, url="http://127.0.0.1:9/hook", secret=secret)
    scheduled = _capture_delivery_schedule(monkeypatch)

    async def write(db):
        await CacheService(db).set_cached_metadata(
            "movie", 603, "tmdb", {"tmdb_id": 603, "title": "Matrix"}, ttl_days=30
        )

    run_db(write)
    delivery_id = scheduled[0]

    captured = []

    def handler(request):
        captured.append(request)
        return httpx.Response(200, json={"ok": True})

    async def deliver():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await webhooks.deliver_delivery(delivery_id, client=client)

    result = asyncio.run(deliver())

    assert result["status"] == "success"
    assert result["attempt_count"] == 1
    assert len(captured) == 1

    request = captured[0]
    body = request.content.decode("utf-8")
    headers = {key.lower(): value for key, value in request.headers.items()}
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"), body.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    assert headers["content-type"] == "application/json"
    assert headers["x-metadatarr-signature"] == expected
    assert headers["x-metadatarr-event"] == "cache.updated"
    assert headers["x-metadatarr-delivery"] == delivery_id

    payload = json.loads(body)
    assert payload["event"] == "cache.updated"
    assert payload["delivery_id"] == delivery_id
    assert payload["provider"] == "tmdb"
    assert payload["media_type"] == "movie"
    assert payload["provider_item_id"] == 603
    assert payload["fetched_at"]
    assert payload["expires_at"]
    assert payload["occurred_at"]


def test_delivery_retries_are_bounded_and_recorded(run_db, monkeypatch):
    _set_config(
        run_db,
        enabled=True,
        allow_private_targets=True,
        max_attempts=2,
        retry_backoff_seconds=1,
    )
    _create_subscription(run_db, url="http://127.0.0.1:9/hook")
    scheduled = _capture_delivery_schedule(monkeypatch)

    async def write(db):
        await CacheService(db).set_cached_metadata(
            "movie", 603, "tmdb", {"tmdb_id": 603, "title": "Matrix"}, ttl_days=30
        )

    run_db(write)
    delivery_id = scheduled[0]
    attempts = []

    def handler(request):
        attempts.append(request)
        return httpx.Response(500, json={"error": "boom"})

    async def no_sleep(_seconds):
        return None

    async def deliver():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await webhooks.deliver_delivery(
                delivery_id, client=client, sleep=no_sleep
            )

    result = asyncio.run(deliver())
    rows = _delivery_rows(run_db)

    assert len(attempts) == 2
    assert result["status"] == "failed"
    assert result["attempt_count"] == 2
    assert result["response_status"] == 500
    assert rows[0]["status"] == "failed"
    assert rows[0]["attempt_count"] == 2
    assert rows[0]["response_status"] == 500


def test_test_send_endpoint_returns_delivery_id_and_status_without_secret(
    client, auth_headers, run_db, monkeypatch
):
    client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"webhook_allow_private_targets": True},
    )
    secret = "test-send-secret-123"
    created = client.post(
        "/v1/webhooks",
        headers=auth_headers,
        json={"url": "http://127.0.0.1:9/hook", "signing_secret": secret},
    )
    webhook_id = created.json()["id"]

    async def fake_deliver(delivery_id, **kwargs):
        async with async_session_maker() as db:
            row = (
                await db.execute(
                    select(WebhookDelivery).where(WebhookDelivery.id == delivery_id)
                )
            ).scalar_one()
            row.status = "success"
            row.attempt_count = 1
            row.response_status = 200
            row.completed_at = datetime.utcnow()
            await db.commit()
        return {"id": delivery_id, "status": "success"}

    monkeypatch.setattr(webhooks, "deliver_delivery", fake_deliver)

    response = client.post(
        f"/v1/webhooks/{webhook_id}/test", headers=auth_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"delivery_id", "status"}
    assert body["status"] == "success"
    assert str(uuid.UUID(body["delivery_id"])) == body["delivery_id"]
    assert secret not in response.text

    rows = _delivery_rows(run_db)
    assert len(rows) == 1
    assert rows[0]["id"] == body["delivery_id"]
    assert rows[0]["subscription_id"] == webhook_id
    assert rows[0]["status"] == "success"
