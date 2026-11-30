"""Runtime rate-limit tests: fixed-window 429s, CORS on 429, exemptions, proxy trust."""

import pytest

from app.services import rate_limit

ALLOWED_ORIGIN = "http://localhost:5253"


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    rate_limit.reset_rate_limit_store()
    yield
    rate_limit.reset_rate_limit_store()


def _set_limits(monkeypatch, max_requests=600, window_seconds=60, trust_proxy=False, enabled=True):
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_MAX_REQUESTS", max_requests)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_WINDOW_SECONDS", window_seconds)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_TRUST_PROXY", trust_proxy)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_ENABLED", enabled)


def test_under_threshold_returns_200_without_429(client, auth_headers, monkeypatch):
    _set_limits(monkeypatch, max_requests=600)

    for _ in range(20):
        response = client.get("/v1/settings", headers=auth_headers)
        assert response.status_code == 200
        assert response.status_code != 429


def test_over_threshold_returns_429_with_retry_after(client, auth_headers, monkeypatch):
    _set_limits(monkeypatch, max_requests=3)

    for _ in range(3):
        assert client.get("/v1/settings", headers=auth_headers).status_code == 200

    response = client.get("/v1/settings", headers=auth_headers)
    assert response.status_code == 429
    assert response.json()["detail"] == "Rate limit exceeded"
    retry_after = response.headers["Retry-After"]
    assert int(retry_after) >= 1


def test_429_response_carries_cors_header(client, auth_headers, monkeypatch):
    _set_limits(monkeypatch, max_requests=1)

    assert (
        client.get(
            "/v1/settings", headers={**auth_headers, "Origin": ALLOWED_ORIGIN}
        ).status_code
        == 200
    )

    response = client.get(
        "/v1/settings", headers={**auth_headers, "Origin": ALLOWED_ORIGIN}
    )
    assert response.status_code == 429
    assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


def test_health_is_exempt_while_limiter_saturated(client, auth_headers, monkeypatch):
    _set_limits(monkeypatch, max_requests=1)

    assert client.get("/v1/settings", headers=auth_headers).status_code == 200
    assert client.get("/v1/settings", headers=auth_headers).status_code == 429

    # /health must keep working even though the client bucket is exhausted.
    assert client.get("/health").status_code == 200


def test_disabled_limiter_never_returns_429(client, auth_headers, monkeypatch):
    _set_limits(monkeypatch, max_requests=1, enabled=False)

    for _ in range(10):
        assert client.get("/v1/settings", headers=auth_headers).status_code == 200


def test_trusted_proxy_controls_bucket_identity(client, auth_headers, monkeypatch):
    headers_a = {**auth_headers, "X-Forwarded-For": "10.0.0.1"}
    headers_b = {**auth_headers, "X-Forwarded-For": "10.0.0.2"}

    # Proxy trust off: differing X-Forwarded-For values share one bucket.
    _set_limits(monkeypatch, max_requests=2, trust_proxy=False)
    assert client.get("/v1/settings", headers=headers_a).status_code == 200
    assert client.get("/v1/settings", headers=headers_b).status_code == 200
    assert client.get("/v1/settings", headers=headers_a).status_code == 429

    # Proxy trust on: each forwarded client gets its own bucket.
    rate_limit.reset_rate_limit_store()
    _set_limits(monkeypatch, max_requests=2, trust_proxy=True)
    assert client.get("/v1/settings", headers=headers_a).status_code == 200
    assert client.get("/v1/settings", headers=headers_b).status_code == 200
    assert client.get("/v1/settings", headers=headers_a).status_code == 200
    assert client.get("/v1/settings", headers=headers_b).status_code == 200
    assert client.get("/v1/settings", headers=headers_a).status_code == 429
    assert client.get("/v1/settings", headers=headers_b).status_code == 429


def test_store_prunes_expired_and_stays_bounded(monkeypatch):
    _set_limits(monkeypatch, max_requests=1000, window_seconds=60)
    base = 1_000_000

    rate_limit.check_rate_limit("old-client", now=base)
    assert len(rate_limit._buckets) == 1

    # A request far in the future prunes the expired bucket.
    rate_limit.check_rate_limit("new-client", now=base + 120)
    assert "old-client" not in rate_limit._buckets
    assert len(rate_limit._buckets) == 1

    # Many distinct clients stay bounded by the hard cap.
    for index in range(rate_limit.MAX_BUCKETS + 50):
        rate_limit.check_rate_limit(f"client-{index}", now=base + 120)
    assert len(rate_limit._buckets) <= rate_limit.MAX_BUCKETS