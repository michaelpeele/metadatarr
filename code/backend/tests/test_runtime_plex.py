import uuid

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import settings
from app.models import Setting
from app.services.plex import (
    CLIENT_IDENTIFIER_KEY,
    PLEX_PIN_CHECK_URL,
    PLEX_PIN_URL,
    PLEX_PRODUCT_NAME,
    PLEX_RESOURCES_URL,
    PLEX_TOKEN_KEY,
    PRODUCT_NAME_KEY,
    PlexService,
)


def _get_identity(db):
    return PlexService(db).get_client_identity()


async def _read_setting(db, key):
    result = await db.execute(select(Setting).where(Setting.key == key))
    return result.scalar_one_or_none()


async def _read_token_value(db):
    row = await _read_setting(db, PLEX_TOKEN_KEY)
    return row.value if row else None


async def _save_token(db, token):
    await PlexService(db).save_token(token)


async def _get_token(db):
    return await PlexService(db).get_token()


async def _has_token(db):
    return await PlexService(db).has_token()


async def _clear_token(db):
    await PlexService(db).clear_token()


class StubPlexPinResponse:
    def __init__(self, payload=None, status_code=201, text=None, json_error=None):
        self._payload = payload
        self.status_code = status_code
        self._text = text if text is not None else ""
        self._json_error = json_error
        self.is_error = status_code >= 400

    @property
    def text(self):
        return self._text

    def json(self):
        if self._json_error is not None:
            raise self._json_error
        return self._payload


def _install_plex_pin_stub(monkeypatch, response=None, exc=None):
    calls = []

    class StubAsyncClient:
        def __init__(self, *args, **kwargs):
            self.timeout = kwargs.get("timeout")
            self.closed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            self.closed = True

        async def post(self, url, headers=None, json=None, data=None):
            calls.append({"url": url, "headers": headers, "json": json, "data": data})
            if exc is not None:
                raise exc
            return response

        async def get(self, url, headers=None, params=None):
            calls.append({"url": url, "headers": headers, "params": params})
            if exc is not None:
                raise exc
            return response

    monkeypatch.setattr(httpx, "AsyncClient", StubAsyncClient)
    return calls


def test_first_access_creates_identifier_and_product(run_db):
    identity = run_db(_get_identity)

    assert identity.client_identifier
    uuid.UUID(identity.client_identifier)
    assert identity.product_name == "MetaDatarr"
    assert identity.product_name == PLEX_PRODUCT_NAME

    async def assert_rows(db):
        identifier = await _read_setting(db, CLIENT_IDENTIFIER_KEY)
        product = await _read_setting(db, PRODUCT_NAME_KEY)
        return identifier, product

    identifier, product = run_db(assert_rows)
    assert identifier is not None
    assert identifier.value == identity.client_identifier
    assert product is not None
    assert product.value == identity.product_name


def test_second_access_reuses_identical_values(run_db):
    first = run_db(_get_identity)
    second = run_db(_get_identity)

    assert second.client_identifier == first.client_identifier
    assert second.product_name == first.product_name


def test_startup_seed_persists_and_never_regenerates(client, run_db):
    first = run_db(_get_identity)
    second = run_db(_get_identity)

    assert second.client_identifier == first.client_identifier
    assert second.product_name == first.product_name


def test_existing_values_are_preserved(run_db):
    async def seed(db):
        db.add_all(
            [
                Setting(key=CLIENT_IDENTIFIER_KEY, value="known-client-id"),
                Setting(key=PRODUCT_NAME_KEY, value="KnownProduct"),
            ]
        )
        await db.commit()

    run_db(seed)

    identity = run_db(_get_identity)

    assert identity.client_identifier == "known-client-id"
    assert identity.product_name == "KnownProduct"


def test_token_round_trip(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"

    run_db(lambda db: _save_token(db, token))

    assert run_db(_get_token) == token


def test_token_is_ciphertext_at_rest(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"

    run_db(lambda db: _save_token(db, token))
    row = run_db(lambda db: _read_setting(db, PLEX_TOKEN_KEY))

    assert row is not None
    assert row.value != token
    assert token not in row.value
    assert Fernet(key).decrypt(row.value.encode()) == token.encode()


def test_token_lifecycle(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"

    assert run_db(_has_token) is False
    run_db(lambda db: _save_token(db, token))
    assert run_db(_has_token) is True
    run_db(_clear_token)
    assert run_db(_has_token) is False
    assert run_db(_get_token) is None


def test_save_token_fails_closed_without_key(run_db, monkeypatch):
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", None)

    with pytest.raises(RuntimeError, match="PLEX_TOKEN_ENCRYPTION_KEY is not configured"):
        run_db(lambda db: _save_token(db, "secret-plex-token"))

    assert run_db(_read_token_value) is None


def test_get_token_fails_closed_without_key(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"
    run_db(lambda db: _save_token(db, token))
    ciphertext = run_db(_read_token_value)

    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", None)

    with pytest.raises(RuntimeError, match="PLEX_TOKEN_ENCRYPTION_KEY is not configured"):
        run_db(_get_token)

    assert run_db(_read_token_value) == ciphertext


def test_save_token_fails_closed_with_invalid_key(run_db, monkeypatch):
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", "not-a-valid-fernet-key")

    with pytest.raises(RuntimeError, match="PLEX_TOKEN_ENCRYPTION_KEY is invalid"):
        run_db(lambda db: _save_token(db, "secret-plex-token"))

    assert run_db(_read_token_value) is None


def test_get_token_fails_closed_with_invalid_key(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"
    run_db(lambda db: _save_token(db, token))
    ciphertext = run_db(_read_token_value)

    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", "not-a-valid-fernet-key")

    with pytest.raises(RuntimeError, match="PLEX_TOKEN_ENCRYPTION_KEY is invalid"):
        run_db(_get_token)

    assert run_db(_read_token_value) == ciphertext


def test_token_is_not_exposed_to_browser(client, auth_headers, run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"

    run_db(lambda db: _save_token(db, token))

    openapi_response = client.get("/openapi.json")
    configured_openapi_response = client.get("/v1/openapi.json")
    settings_response = client.get("/v1/settings", headers=auth_headers)

    assert configured_openapi_response.status_code == 200
    assert settings_response.status_code == 200

    for body in (
        openapi_response.text,
        configured_openapi_response.text,
        settings_response.text,
    ):
        assert token not in body
        assert "plex_auth_token" not in body
        assert "plex_token" not in body


def test_plex_status_requires_api_key(client):
    response = client.get("/v1/plex/status")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_plex_status_reports_unlinked_on_fresh_db(client, auth_headers):
    response = client.get("/v1/plex/status", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body == {"linked": False}
    assert set(body.keys()) == {"linked"}


def test_plex_status_reports_linked_when_token_saved(
    client, auth_headers, run_db, monkeypatch
):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"

    run_db(lambda db: _save_token(db, token))

    response = client.get("/v1/plex/status", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body == {"linked": True}
    assert set(body.keys()) == {"linked"}
    assert token not in response.text
    assert "plex_auth_token" not in response.text
    assert "plex_client_identifier" not in response.text
    assert "client_identifier" not in response.text

    openapi_response = client.get("/v1/openapi.json")
    assert openapi_response.status_code == 200
    schema = openapi_response.json()
    status_schema = schema["paths"]["/v1/plex/status"]["get"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    ref = status_schema["$ref"].split("/")[-1]
    properties = schema["components"]["schemas"][ref]["properties"]
    assert set(properties.keys()) == {"linked"}


def test_plex_oauth_start_requires_api_key(client):
    response = client.post("/v1/plex/oauth/start")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_plex_oauth_start_returns_auth_url_and_pin_id_only(
    client, auth_headers, run_db, monkeypatch
):
    identity = run_db(_get_identity)
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 12345, "code": "ABCD"}),
    )

    response = client.post("/v1/plex/oauth/start", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {"auth_url", "pin_id"}
    assert body["pin_id"] == "12345"
    assert "ABCD" in body["auth_url"]
    assert body["auth_url"].startswith("https://app.plex.tv/auth")
    assert identity.client_identifier not in response.text
    assert "client_identifier" not in response.text
    assert "clientID" not in response.text
    assert len(calls) == 1
    assert calls[0]["url"] == PLEX_PIN_URL


def test_plex_oauth_start_sends_required_headers(client, auth_headers, run_db, monkeypatch):
    identity = run_db(_get_identity)
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 1, "code": "CODE"}),
    )

    response = client.post("/v1/plex/oauth/start", headers=auth_headers)

    assert response.status_code == 200
    assert len(calls) == 1
    headers = calls[0]["headers"]
    assert headers["X-Plex-Product"] == identity.product_name
    assert headers["X-Plex-Client-Identifier"] == identity.client_identifier
    assert headers["Accept"] == "application/json"


@pytest.mark.parametrize(
    "failure",
    [
        {"exc": httpx.TimeoutException("timeout")},
        {"response": StubPlexPinResponse(payload={"error": "no"}, status_code=500, text="bad")},
        {"response": StubPlexPinResponse(json_error=ValueError("bad json"))},
        {"response": StubPlexPinResponse(payload={"id": 1})},
    ],
)
def test_plex_oauth_start_controlled_failure_no_partial_state(
    client, auth_headers, run_db, monkeypatch, failure
):
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=failure.get("response"),
        exc=failure.get("exc"),
    )

    response = client.post("/v1/plex/oauth/start", headers=auth_headers)

    assert response.status_code in (502, 504)
    assert len(calls) == 1
    assert run_db(_has_token) is False
    assert run_db(_read_token_value) is None


def test_plex_oauth_start_openapi_exposes_only_expected_fields(client):
    response = client.get("/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    start_schema = schema["paths"]["/v1/plex/oauth/start"]["post"]["responses"]["200"]["content"][
        "application/json"
    ]["schema"]
    ref = start_schema["$ref"].split("/")[-1]
    properties = schema["components"]["schemas"][ref]["properties"]
    assert set(properties.keys()) == {"auth_url", "pin_id"}
    assert "client_identifier" not in str(schema["paths"]["/v1/plex/oauth/start"])
    assert "clientID" not in str(schema["paths"]["/v1/plex/oauth/start"])


def test_plex_oauth_poll_requires_api_key(client):
    response = client.get("/v1/plex/oauth/poll/12345")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_plex_oauth_poll_pending_returns_unlinked(
    client, auth_headers, run_db, monkeypatch
):
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 12345}),
    )

    response = client.get("/v1/plex/oauth/poll/12345", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body == {"linked": False}
    assert set(body.keys()) == {"linked"}
    assert len(calls) == 1
    assert calls[0]["url"] == PLEX_PIN_CHECK_URL.format(pin_id="12345")
    assert run_db(_has_token) is False
    assert run_db(_read_token_value) is None


def test_plex_oauth_poll_claimed_persists_token_encrypted(
    client, auth_headers, run_db, monkeypatch
):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 12345, "authToken": token}),
    )

    response = client.get("/v1/plex/oauth/poll/12345", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body == {"linked": True}
    assert set(body.keys()) == {"linked"}
    assert token not in response.text
    assert "plex_auth_token" not in response.text
    assert len(calls) == 1

    row = run_db(lambda db: _read_setting(db, PLEX_TOKEN_KEY))
    assert row is not None
    assert row.value != token
    assert token not in row.value
    assert Fernet(key).decrypt(row.value.encode()) == token.encode()
    assert run_db(_get_token) == token


def test_plex_oauth_poll_already_linked_is_idempotent(
    client, auth_headers, run_db, monkeypatch
):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"
    run_db(lambda db: _save_token(db, token))
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 12345, "authToken": token}),
    )

    response = client.get("/v1/plex/oauth/poll/12345", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {"linked": True}
    assert run_db(_get_token) == token


def test_plex_oauth_poll_pending_when_already_linked_stays_linked(
    client, auth_headers, run_db, monkeypatch
):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    token = "secret-plex-token"
    run_db(lambda db: _save_token(db, token))
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 12345}),
    )

    response = client.get("/v1/plex/oauth/poll/12345", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {"linked": True}
    assert run_db(_get_token) == token


@pytest.mark.parametrize(
    "failure",
    [
        {"exc": httpx.TimeoutException("timeout")},
        {"response": StubPlexPinResponse(payload={"error": "no"}, status_code=500, text="bad")},
        {"response": StubPlexPinResponse(json_error=ValueError("bad json"))},
    ],
)
def test_plex_oauth_poll_controlled_failure_no_partial_state(
    client, auth_headers, run_db, monkeypatch, failure
):
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=failure.get("response"),
        exc=failure.get("exc"),
    )

    response = client.get("/v1/plex/oauth/poll/12345", headers=auth_headers)

    assert response.status_code in (502, 504)
    assert len(calls) == 1
    assert run_db(_has_token) is False
    assert run_db(_read_token_value) is None


def test_plex_oauth_poll_fails_closed_without_encryption_key(
    client, auth_headers, run_db, monkeypatch
):
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", None)
    token = "secret-plex-token"
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(payload={"id": 12345, "authToken": token}),
    )

    response = client.get("/v1/plex/oauth/poll/12345", headers=auth_headers)

    assert response.status_code == 500
    assert run_db(_read_token_value) is None
    assert token not in response.text


def test_plex_oauth_poll_openapi_exposes_only_linked(client):
    response = client.get("/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    poll_schema = schema["paths"]["/v1/plex/oauth/poll/{pin_id}"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    ref = poll_schema["$ref"].split("/")[-1]
    properties = schema["components"]["schemas"][ref]["properties"]
    assert set(properties.keys()) == {"linked"}
    assert "plex_auth_token" not in str(schema["paths"]["/v1/plex/oauth/poll/{pin_id}"])
    assert "token" not in properties


DISTINCTIVE_TOKEN = "DISTINCTIVE_FAKE_PLEX_TOKEN_9f3a7c"


def _save_distinctive_token(run_db, monkeypatch, token=DISTINCTIVE_TOKEN):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    run_db(lambda db: _save_token(db, token))
    return key


def test_plex_servers_requires_api_key(client):
    response = client.get("/v1/plex/servers")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_plex_servers_without_token_returns_409_no_upstream(
    client, auth_headers, run_db, monkeypatch
):
    calls = _install_plex_pin_stub(monkeypatch)

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 409
    assert calls == []
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_servers_success_headers_and_fields(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    identity = run_db(_get_identity)
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {
                    "name": "Main",
                    "provides": ["server"],
                    "product": "Plex Media Server",
                    "connections": [
                        {"uri": "http://10.0.0.5:32400", "local": True},
                        {"uri": "https://remote.example:32400"},
                        {"uri": "http://relay.plex.direct:32400", "relay": True},
                    ],
                }
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    assert len(calls) == 1
    assert calls[0]["url"] == PLEX_RESOURCES_URL
    headers = calls[0]["headers"]
    assert headers["X-Plex-Token"] == DISTINCTIVE_TOKEN
    assert headers["X-Plex-Product"] == identity.product_name
    assert headers["X-Plex-Client-Identifier"] == identity.client_identifier
    assert headers["Accept"] == "application/json"

    body = response.json()
    assert set(body.keys()) == {"servers"}
    server = body["servers"][0]
    assert set(server.keys()) == {"name", "connections"}
    connection = server["connections"][0]
    assert set(connection.keys()) == {"uri", "local", "relay"}
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_servers_filters_non_server_resources(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {"name": "No Provides", "connections": [{"uri": "http://x:1"}]},
                {"name": "Web", "product": "Plex Web", "provides": ["client"]},
                {"name": "Product Server", "product": "plex media server"},
                {"name": "Provides Server", "provides": ["server"]},
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    servers = response.json()["servers"]
    assert len(servers) == 2
    assert servers[0]["name"] == "Product Server"
    assert servers[1]["name"] == "Provides Server"
    assert len(calls) == 1


def test_plex_servers_ignores_malformed_entries(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                "not-a-dict",
                123,
                {"name": "Bad Connections", "provides": ["server"], "connections": "nope"},
                {
                    "name": "Bad Uri",
                    "provides": ["server"],
                    "connections": [
                        "nope",
                        {"uri": 42},
                        {"uri": ""},
                        {},
                        {"uri": "http://ok:1"},
                    ],
                },
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    servers = response.json()["servers"]
    assert len(servers) == 2
    assert servers[0]["connections"] == []
    assert servers[1]["connections"] == [
        {"uri": "http://ok:1", "local": False, "relay": False}
    ]


def test_plex_servers_order_local_remote_relay(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {
                    "name": "Ordered",
                    "provides": ["server"],
                    "connections": [
                        {"uri": "relay-a", "relay": True},
                        {"uri": "remote-a"},
                        {"uri": "local-a", "local": True},
                        {"uri": "remote-b"},
                        {"uri": "local-b", "local": True},
                        {"uri": "relay-b", "relay": True},
                    ],
                }
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    connections = response.json()["servers"][0]["connections"]
    assert [c["uri"] for c in connections] == [
        "local-a",
        "local-b",
        "remote-a",
        "remote-b",
        "relay-a",
        "relay-b",
    ]


def test_plex_servers_deduplicates_connection_uris(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {
                    "name": "Dupes",
                    "provides": ["server"],
                    "connections": [
                        {"uri": "http://dup:1", "relay": True},
                        {"uri": "http://dup:1", "local": True},
                        {"uri": "http://dup:1", "relay": True},
                        {"uri": "http://other:1", "local": True},
                    ],
                }
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    connections = response.json()["servers"][0]["connections"]
    assert [c["uri"] for c in connections] == ["http://other:1", "http://dup:1"]
    dup = [c for c in connections if c["uri"] == "http://dup:1"][0]
    assert dup["relay"] is True
    assert dup["local"] is False


@pytest.mark.parametrize(
    "failure",
    [
        {"exc": httpx.TimeoutException("timeout"), "status": 504},
        {"response": StubPlexPinResponse(payload={"error": "no"}, status_code=500), "status": 502},
        {"response": StubPlexPinResponse(json_error=ValueError("bad json")), "status": 502},
        {"response": StubPlexPinResponse(payload={"not": "a list"}), "status": 502},
    ],
)
def test_plex_servers_controlled_failure_no_token_leak(
    client, auth_headers, run_db, monkeypatch, failure
):
    _save_distinctive_token(run_db, monkeypatch)
    calls = _install_plex_pin_stub(
        monkeypatch,
        response=failure.get("response"),
        exc=failure.get("exc"),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == failure["status"]
    assert len(calls) == 1
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_servers_fails_closed_without_encryption_key(
    client, auth_headers, run_db, monkeypatch
):
    key = _save_distinctive_token(run_db, monkeypatch)
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", None)
    calls = _install_plex_pin_stub(monkeypatch)

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 500
    assert calls == []
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_servers_openapi_exposes_only_expected_fields(client, run_db, monkeypatch):
    _save_distinctive_token(run_db, monkeypatch)

    response = client.get("/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    servers_schema = schema["paths"]["/v1/plex/servers"]["get"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    ref = servers_schema["$ref"].split("/")[-1]
    properties = schema["components"]["schemas"][ref]["properties"]
    assert set(properties.keys()) == {"servers"}

    server_ref = schema["components"]["schemas"][ref]["properties"]["servers"]["items"][
        "$ref"
    ].split("/")[-1]
    server_props = schema["components"]["schemas"][server_ref]["properties"]
    assert set(server_props.keys()) == {"name", "connections"}

    connection_ref = server_props["connections"]["items"]["$ref"].split("/")[-1]
    connection_props = schema["components"]["schemas"][connection_ref]["properties"]
    assert set(connection_props.keys()) == {"uri", "local", "relay"}

    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text