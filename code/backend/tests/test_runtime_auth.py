from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.api.v1.settings import mask_api_key
from app.core.security import _validate_and_enforce_key_quota
from app.core.session import COOKIE_NAME, hash_password
from app.services import rate_limit
from app.services.auth import AuthService, key_identity


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    rate_limit.reset_rate_limit_store()
    yield
    rate_limit.reset_rate_limit_store()


def _set_limits(monkeypatch, key_max=10, ip_max=1000, key_enabled=True):
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_PER_KEY_MAX_REQUESTS", key_max)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_PER_KEY_WINDOW_SECONDS", 60)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_PER_KEY_ENABLED", key_enabled)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_MAX_REQUESTS", ip_max)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_WINDOW_SECONDS", 60)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(rate_limit.settings, "RATE_LIMIT_TRUST_PROXY", False)


def test_missing_api_key_returns_401(client):
    response = client.get("/v1/auth/keys/status")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing Authorization header"
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert not any(bucket.startswith("key:") for bucket in rate_limit._buckets)


def test_invalid_api_key_returns_401(client):
    response = client.get(
        "/v1/auth/keys/status",
        headers={"Authorization": "Bearer not-a-valid-key"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or revoked API key"
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert not any(bucket.startswith("key:") for bucket in rate_limit._buckets)


def test_revoked_key_cannot_authenticate(client, auth_headers):
    revoke = client.delete("/v1/auth/keys", headers=auth_headers)
    assert revoke.status_code == 204

    response = client.get("/v1/auth/keys/status", headers=auth_headers)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or revoked API key"
    assert not any(bucket.startswith("key:") for bucket in rate_limit._buckets)


def test_key_quota_state_uses_integer_db_id(monkeypatch, run_db):
    _set_limits(monkeypatch)
    synthetic_key = "synthetic-key-for-state"

    async def fake_validate(db, provided_key):
        assert provided_key == synthetic_key
        return SimpleNamespace(id=7)

    monkeypatch.setattr(AuthService, "validate_key", staticmethod(fake_validate))
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [],
            "client": ("testclient", 50000),
        }
    )

    async def check(db):
        return await _validate_and_enforce_key_quota(request, synthetic_key, db, required=True)

    assert run_db(check) is True
    assert request.state.api_key_id == 7
    assert isinstance(request.state.api_key_id, int)
    assert request.state.api_key_identity == key_identity(synthetic_key)


def test_rotate_invalidates_old_key(client, auth_headers, api_key, run_db):
    response = client.post("/v1/auth/keys/rotate", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["key"] != api_key
    assert body["prefix"] == body["key"][:16]

    async def rotate(db):
        full_key, _ = await AuthService.rotate_key(db)
        await db.commit()
        return full_key

    rotated_key = run_db(rotate)

    old_key_response = client.get("/v1/auth/keys/status", headers=auth_headers)
    assert old_key_response.status_code == 401

    new_headers = {"Authorization": f"Bearer {rotated_key}"}
    new_key_response = client.get("/v1/auth/keys/status", headers=new_headers)
    assert new_key_response.status_code == 200
    assert new_key_response.json()["active"] is True
    assert new_key_response.json()["prefix"] == rotated_key[:16]


def test_generate_new_key_invalidates_previous_key(client, auth_headers, api_key, run_db):
    response = client.post("/v1/auth/keys", headers=auth_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["key"] != api_key
    assert body["prefix"] == body["key"][:16]

    async def generate(db):
        full_key, _ = await AuthService.create_api_key(db)
        await db.commit()
        return full_key

    generated_key = run_db(generate)

    old_key_response = client.get("/v1/auth/keys/status", headers=auth_headers)
    assert old_key_response.status_code == 401

    new_headers = {"Authorization": f"Bearer {generated_key}"}
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 200


def test_rotate_clears_old_key_bucket(client, auth_headers, api_key, monkeypatch, run_db):
    _set_limits(monkeypatch, key_max=5)

    assert client.get("/v1/auth/keys/status", headers=auth_headers).status_code == 200
    old_bucket = f"key:{key_identity(api_key)}"
    assert old_bucket in rate_limit._buckets

    response = client.post("/v1/auth/keys/rotate", headers=auth_headers)
    assert response.status_code == 200

    async def rotate(db):
        full_key, _ = await AuthService.rotate_key(db)
        await db.commit()
        return full_key

    new_key = run_db(rotate)
    new_bucket = f"key:{key_identity(new_key)}"

    assert old_bucket not in rate_limit._buckets
    assert new_bucket not in rate_limit._buckets

    _set_limits(monkeypatch, key_max=1)
    new_headers = {"Authorization": f"Bearer {new_key}"}
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 200
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 429
    assert all(api_key not in bucket and new_key not in bucket for bucket in rate_limit._buckets)


def test_revoke_clears_old_key_bucket(client, auth_headers, api_key, run_db, monkeypatch):
    _set_limits(monkeypatch, key_max=5)

    assert client.get("/v1/auth/keys/status", headers=auth_headers).status_code == 200
    old_bucket = f"key:{key_identity(api_key)}"
    assert old_bucket in rate_limit._buckets

    revoke = client.delete("/v1/auth/keys", headers=auth_headers)
    assert revoke.status_code == 204
    assert old_bucket not in rate_limit._buckets

    async def generate(db):
        full_key, _ = await AuthService.create_api_key(db)
        await db.commit()
        return full_key

    new_key = run_db(generate)
    new_bucket = f"key:{key_identity(new_key)}"
    assert new_bucket not in rate_limit._buckets

    _set_limits(monkeypatch, key_max=1)
    new_headers = {"Authorization": f"Bearer {new_key}"}
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 200
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 429
    assert all(api_key not in bucket and new_key not in bucket for bucket in rate_limit._buckets)


def test_generate_clears_old_key_bucket(client, auth_headers, api_key, monkeypatch, run_db):
    _set_limits(monkeypatch, key_max=5)

    assert client.get("/v1/auth/keys/status", headers=auth_headers).status_code == 200
    old_bucket = f"key:{key_identity(api_key)}"
    assert old_bucket in rate_limit._buckets

    response = client.post("/v1/auth/keys", headers=auth_headers)
    assert response.status_code == 201

    async def generate(db):
        full_key, _ = await AuthService.create_api_key(db)
        await db.commit()
        return full_key

    new_key = run_db(generate)
    new_bucket = f"key:{key_identity(new_key)}"

    assert old_bucket not in rate_limit._buckets
    assert new_bucket not in rate_limit._buckets

    _set_limits(monkeypatch, key_max=1)
    new_headers = {"Authorization": f"Bearer {new_key}"}
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 200
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 429
    assert all(api_key not in bucket and new_key not in bucket for bucket in rate_limit._buckets)


def test_key_status_reports_active_key_and_last_use(client, auth_headers, api_key):
    response = client.get("/v1/auth/keys/status", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["active"] is True
    assert body["prefix"] == api_key[:16]
    assert body["created_at"] is not None
    assert body["last_used_at"] is not None


def test_api_key_masking_hides_middle_characters():
    key = "tmdb_abcdefghijklmnop"

    assert mask_api_key(key) == "tmdb*************mnop"
    assert mask_api_key("short") == "short"
    assert mask_api_key("") == ""


def test_auth_status_reports_required_when_auth_enabled(monkeypatch, client):
    monkeypatch.setattr("app.core.config.settings.AUTH_DISABLED", False)
    monkeypatch.setattr("app.core.security.settings.AUTH_DISABLED", False)

    response = client.get("/v1/auth/status")

    assert response.status_code == 200
    assert response.json() == {
        "auth_required": True,
        "api_required": True,
        "login_required": False,
        "authenticated": False,
    }


def test_auth_status_reports_not_required_when_auth_disabled(monkeypatch, client):
    monkeypatch.setattr("app.core.config.settings.AUTH_DISABLED", True)
    monkeypatch.setattr("app.core.security.settings.AUTH_DISABLED", True)

    response = client.get("/v1/auth/status")

    assert response.status_code == 200
    assert response.json() == {
        "auth_required": False,
        "api_required": False,
        "login_required": False,
        "authenticated": False,
    }


def test_auth_disabled_allows_requests_without_authorization(monkeypatch, client):
    _set_limits(monkeypatch, key_max=1, key_enabled=True)
    monkeypatch.setattr("app.core.config.settings.AUTH_DISABLED", True)
    monkeypatch.setattr("app.core.security.settings.AUTH_DISABLED", True)

    response = client.get("/v1/auth/keys/status")

    assert response.status_code == 200
    assert not any(bucket.startswith("key:") for bucket in rate_limit._buckets)


LOGIN_USERNAME = "admin"
LOGIN_PASSWORD = "correct horse battery staple"


@pytest.fixture
def login_configured(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.AUTH_DISABLED", False)
    monkeypatch.setattr("app.core.security.settings.AUTH_DISABLED", False)
    monkeypatch.setattr("app.core.config.settings.ADMIN_USERNAME", LOGIN_USERNAME)
    monkeypatch.setattr(
        "app.core.config.settings.ADMIN_PASSWORD_HASH", hash_password(LOGIN_PASSWORD)
    )
    monkeypatch.setattr("app.core.config.settings.SESSION_SECRET", "test-session-secret")
    return LOGIN_PASSWORD


def test_auth_status_without_login_configured(monkeypatch, client):
    monkeypatch.setattr("app.core.config.settings.AUTH_DISABLED", False)
    monkeypatch.setattr("app.core.security.settings.AUTH_DISABLED", False)

    response = client.get("/v1/auth/status")

    assert response.status_code == 200
    assert response.json() == {
        "auth_required": True,
        "api_required": True,
        "login_required": False,
        "authenticated": False,
    }


def test_login_rejects_wrong_password(login_configured, client):
    response = client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": "wrong-password"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password"
    assert COOKIE_NAME not in response.cookies


def test_login_rejects_unknown_username(login_configured, client):
    response = client.post(
        "/v1/auth/login",
        json={"username": "someone-else", "password": LOGIN_PASSWORD},
    )

    assert response.status_code == 401


def test_login_sets_httponly_cookie_and_unlocks_api(login_configured, client):
    response = client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": LOGIN_PASSWORD},
    )

    assert response.status_code == 200
    assert response.cookies.get(COOKIE_NAME)
    assert "httponly" in response.headers["set-cookie"].lower()

    status = client.get("/v1/auth/status").json()
    assert status == {
        "auth_required": False,
        "api_required": True,
        "login_required": True,
        "authenticated": True,
    }
    assert client.get("/v1/auth/keys/status").status_code == 200


def test_login_is_rejected_when_not_configured(client, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.ADMIN_USERNAME", None)
    monkeypatch.setattr("app.core.config.settings.ADMIN_PASSWORD_HASH", None)

    response = client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": LOGIN_PASSWORD},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "UI login is not configured"


def test_tampered_session_cookie_is_rejected(login_configured, client):
    client.cookies.set(COOKIE_NAME, "not-a-real-session")

    assert client.get("/v1/auth/keys/status").status_code == 401
    assert client.get("/v1/auth/status").json()["authenticated"] is False


def test_expired_session_is_rejected(login_configured, client, monkeypatch):
    assert client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": LOGIN_PASSWORD},
    ).status_code == 200

    monkeypatch.setattr("app.core.config.settings.SESSION_TTL_DAYS", 0)

    assert client.get("/v1/auth/keys/status").status_code == 401
    assert client.get("/v1/auth/status").json()["authenticated"] is False


def test_logout_clears_the_session(login_configured, client):
    assert client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": LOGIN_PASSWORD},
    ).status_code == 200
    assert client.get("/v1/auth/keys/status").status_code == 200

    assert client.post("/v1/auth/logout").status_code == 204

    assert client.get("/v1/auth/keys/status").status_code == 401


def test_api_callers_still_require_a_key_with_login_enabled(login_configured, client):
    assert client.get("/v1/auth/keys/status").status_code == 401


def test_session_does_not_charge_per_key_quota(login_configured, client, monkeypatch):
    _set_limits(monkeypatch, key_max=1, key_enabled=True)
    assert client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": LOGIN_PASSWORD},
    ).status_code == 200

    assert client.get("/v1/auth/keys/status").status_code == 200
    assert client.get("/v1/auth/keys/status").status_code == 200
    assert not any(bucket.startswith("key:") for bucket in rate_limit._buckets)


def test_auth_disabled_skips_per_key_quota(monkeypatch, client):
    _set_limits(monkeypatch, key_max=1, key_enabled=True)
    monkeypatch.setattr("app.core.config.settings.AUTH_DISABLED", True)
    monkeypatch.setattr("app.core.security.settings.AUTH_DISABLED", True)

    first = client.get("/v1/auth/keys/status")
    second = client.get("/v1/auth/keys/status")

    assert first.status_code == 200
    assert second.status_code == 200
    assert not any(bucket.startswith("key:") for bucket in rate_limit._buckets)


def _attempt_login(client, password):
    return client.post(
        "/v1/auth/login",
        json={"username": LOGIN_USERNAME, "password": password},
    )


def test_login_locks_out_after_repeated_attempts(login_configured, client, monkeypatch):
    monkeypatch.setattr(rate_limit.settings, "LOGIN_MAX_ATTEMPTS", 3)
    monkeypatch.setattr(rate_limit.settings, "LOGIN_LOCKOUT_WINDOW_SECONDS", 900)

    for _ in range(3):
        assert _attempt_login(client, "wrong-password").status_code == 401

    locked = _attempt_login(client, "wrong-password")
    assert locked.status_code == 429
    assert locked.json()["detail"] == "Too many login attempts"
    assert int(locked.headers["Retry-After"]) >= 1
    assert COOKIE_NAME not in locked.cookies

    # The correct password is refused too while the client is locked out.
    assert _attempt_login(client, login_configured).status_code == 429


def test_successful_login_clears_the_attempt_counter(login_configured, client, monkeypatch):
    monkeypatch.setattr(rate_limit.settings, "LOGIN_MAX_ATTEMPTS", 3)
    monkeypatch.setattr(rate_limit.settings, "LOGIN_LOCKOUT_WINDOW_SECONDS", 900)

    assert _attempt_login(client, "wrong-password").status_code == 401
    assert _attempt_login(client, "wrong-password").status_code == 401
    assert _attempt_login(client, login_configured).status_code == 200

    # The counter reset, so the same client gets its full budget again.
    assert _attempt_login(client, "wrong-password").status_code == 401
    assert _attempt_login(client, "wrong-password").status_code == 401
    assert _attempt_login(client, "wrong-password").status_code == 401
    assert _attempt_login(client, "wrong-password").status_code == 429
