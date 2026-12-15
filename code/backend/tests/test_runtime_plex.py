import uuid
from urllib.parse import parse_qsl

import httpx
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import settings
from app.models import Setting
from app.services.plex import (
    CLIENT_IDENTIFIER_KEY,
    PLEX_PIN_CHECK_URL,
    PLEX_PIN_CREATE_URL,
    PLEX_PRODUCT_NAME,
    PLEX_RESOURCES_URL,
    PLEX_TOKEN_KEY,
    PRODUCT_NAME_KEY,
    SELECTED_SERVER_KEY,
    PlexRescanResult,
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
    assert body == {"linked": False, "selected_server": None}
    assert set(body.keys()) == {"linked", "selected_server"}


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
    assert body == {"linked": True, "selected_server": None}
    assert set(body.keys()) == {"linked", "selected_server"}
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
    assert set(properties.keys()) == {"linked", "selected_server"}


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
    auth_url = body["auth_url"]
    assert auth_url.startswith("https://app.plex.tv/auth#?")
    params = dict(parse_qsl(auth_url.split("#?", 1)[1]))
    assert params["code"] == "ABCD"
    assert params["clientID"] == identity.client_identifier
    assert params["context[device][product]"] == identity.product_name
    assert "authToken" not in response.text
    assert "plex_auth_token" not in response.text
    assert len(calls) == 1
    assert calls[0]["url"] == PLEX_PIN_CREATE_URL
    assert calls[0]["url"].endswith("?strong=true")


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
    assert set(server.keys()) == {"server_id", "name", "connections"}
    connection = server["connections"][0]
    assert set(connection.keys()) == {"uri", "local", "relay"}
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text
    assert "plex_client_identifier" not in response.text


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
    assert set(server_props.keys()) == {"server_id", "name", "connections"}

    connection_ref = server_props["connections"]["items"]["$ref"].split("/")[-1]
    connection_props = schema["components"]["schemas"][connection_ref]["properties"]
    assert set(connection_props.keys()) == {"uri", "local", "relay"}

    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text
    assert "plex_client_identifier" not in response.text


SELECTED_SERVER_ID = "client-abc"


def _server_payload():
    return [
        {
            "name": "Main",
            "provides": ["server"],
            "clientIdentifier": SELECTED_SERVER_ID,
            "connections": [
                {"uri": "http://10.0.0.5:32400", "local": True},
                {"uri": "https://remote.example:32400"},
            ],
        }
    ]


def test_plex_select_requires_api_key(client):
    response = client.post(
        "/v1/plex/servers/select", json={"server_id": SELECTED_SERVER_ID}
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_plex_select_without_token_returns_409_no_upstream(
    client, auth_headers, run_db, monkeypatch
):
    calls = _install_plex_pin_stub(monkeypatch)

    response = client.post(
        "/v1/plex/servers/select",
        json={"server_id": SELECTED_SERVER_ID},
        headers=auth_headers,
    )

    assert response.status_code == 409
    assert calls == []
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_select_rejects_blank_id(client, auth_headers, run_db, monkeypatch):
    _save_distinctive_token(run_db, monkeypatch)
    calls = _install_plex_pin_stub(
        monkeypatch, response=StubPlexPinResponse(payload=_server_payload())
    )

    empty = client.post(
        "/v1/plex/servers/select", json={"server_id": ""}, headers=auth_headers
    )
    whitespace = client.post(
        "/v1/plex/servers/select", json={"server_id": "   "}, headers=auth_headers
    )

    assert empty.status_code == 422
    assert whitespace.status_code == 422
    assert calls == []


def test_plex_select_unknown_id_returns_404(client, auth_headers, run_db, monkeypatch):
    _save_distinctive_token(run_db, monkeypatch)
    calls = _install_plex_pin_stub(
        monkeypatch, response=StubPlexPinResponse(payload=_server_payload())
    )

    response = client.post(
        "/v1/plex/servers/select",
        json={"server_id": "does-not-exist"},
        headers=auth_headers,
    )

    assert response.status_code == 404
    assert len(calls) == 1
    assert DISTINCTIVE_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_select_persists_and_status_reports(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch, response=StubPlexPinResponse(payload=_server_payload())
    )

    response = client.post(
        "/v1/plex/servers/select",
        json={"server_id": SELECTED_SERVER_ID},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {"selected_server": SELECTED_SERVER_ID}

    row = run_db(lambda db: _read_setting(db, SELECTED_SERVER_KEY))
    assert row is not None
    assert row.value == SELECTED_SERVER_ID

    status = client.get("/v1/plex/status", headers=auth_headers)
    assert status.status_code == 200
    assert status.json() == {"linked": True, "selected_server": SELECTED_SERVER_ID}

    for body in (response.text, status.text):
        assert DISTINCTIVE_TOKEN not in body
        assert "plex_auth_token" not in body
        assert "plex_client_identifier" not in body
        assert "client_identifier" not in body


def test_plex_servers_duplicate_names_disambiguated_by_stable_id(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {
                    "name": "Dup",
                    "provides": ["server"],
                    "clientIdentifier": "id-one",
                    "connections": [{"uri": "http://one:1"}],
                },
                {
                    "name": "Dup",
                    "provides": ["server"],
                    "clientIdentifier": "id-two",
                    "connections": [{"uri": "http://two:1"}],
                },
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    servers = response.json()["servers"]
    assert [s["name"] for s in servers] == ["Dup", "Dup"]
    assert [s["server_id"] for s in servers] == ["id-one", "id-two"]


def test_plex_servers_deduplicates_by_stable_id(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {
                    "name": "Once",
                    "provides": ["server"],
                    "clientIdentifier": "same-id",
                    "connections": [{"uri": "http://first:1"}],
                },
                {
                    "name": "Twice",
                    "provides": ["server"],
                    "clientIdentifier": "same-id",
                    "connections": [{"uri": "http://second:1"}],
                },
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    servers = response.json()["servers"]
    assert len(servers) == 1
    assert servers[0]["name"] == "Once"
    assert servers[0]["server_id"] == "same-id"


def test_plex_servers_fallback_id_uses_name_and_preferred_uri(
    client, auth_headers, run_db, monkeypatch
):
    _save_distinctive_token(run_db, monkeypatch)
    _install_plex_pin_stub(
        monkeypatch,
        response=StubPlexPinResponse(
            payload=[
                {
                    "name": "No Ids",
                    "provides": ["server"],
                    "connections": [
                        {"uri": "relay-only", "relay": True},
                        {"uri": "local-pref", "local": True},
                    ],
                }
            ]
        ),
    )

    response = client.get("/v1/plex/servers", headers=auth_headers)

    assert response.status_code == 200
    server = response.json()["servers"][0]
    assert server["server_id"] == "No Ids@local-pref"


def test_clear_token_clears_selection(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)

    async def seed(db):
        await PlexService(db).save_token("secret-plex-token")
        db.add(Setting(key=SELECTED_SERVER_KEY, value=SELECTED_SERVER_ID))
        await db.commit()

    run_db(seed)

    assert run_db(lambda db: PlexService(db).get_selected_server()) == SELECTED_SERVER_ID

    run_db(_clear_token)

    assert run_db(lambda db: PlexService(db).get_selected_server()) is None
    assert run_db(lambda db: _read_setting(db, SELECTED_SERVER_KEY)) is None


def test_plex_select_openapi_exposes_only_selected_server(client):
    response = client.get("/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    select_schema = schema["paths"]["/v1/plex/servers/select"]["post"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    ref = select_schema["$ref"].split("/")[-1]
    properties = schema["components"]["schemas"][ref]["properties"]
    assert set(properties.keys()) == {"selected_server"}

    select_path = str(schema["paths"]["/v1/plex/servers/select"])
    assert "plex_auth_token" not in select_path
    assert "client_identifier" not in select_path
    assert "plex_client_identifier" not in select_path


RESCAN_TOKEN = "rescan-secret-token"
RESCAN_REFRESH_SUFFIX = "/library/sections/all/refresh"


def _install_plex_rescan_stub(
    monkeypatch,
    resources_payload=None,
    resources_exc=None,
    refresh_response=None,
    refresh_exc=None,
):
    calls = []

    class StubAsyncClient:
        def __init__(self, *args, **kwargs):
            self.timeout = kwargs.get("timeout")

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def get(self, url, headers=None, params=None):
            calls.append({"method": "GET", "url": url, "headers": headers})
            if resources_exc is not None:
                raise resources_exc
            return StubPlexPinResponse(payload=resources_payload)

        async def post(self, url, headers=None, json=None, data=None):
            calls.append({"method": "POST", "url": url, "headers": headers})
            if refresh_exc is not None:
                raise refresh_exc
            return refresh_response

    monkeypatch.setattr(httpx, "AsyncClient", StubAsyncClient)
    return calls


async def _seed_linked_selected(db, token=RESCAN_TOKEN):
    await PlexService(db).save_token(token)
    db.add(Setting(key=SELECTED_SERVER_KEY, value=SELECTED_SERVER_ID))
    await db.commit()


def _refresh_calls(calls):
    return [call for call in calls if call["method"] == "POST"]


def test_rescan_success_triggers_refresh_with_headers(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    run_db(lambda db: _seed_linked_selected(db))
    identity = run_db(_get_identity)
    calls = _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=StubPlexPinResponse(payload={}, status_code=200),
    )

    result = run_db(lambda db: PlexService(db).trigger_rescan())

    assert isinstance(result, PlexRescanResult)
    assert result.triggered is True
    assert result.skipped is False
    posts = _refresh_calls(calls)
    assert len(posts) == 1
    assert posts[0]["url"].endswith(RESCAN_REFRESH_SUFFIX)
    assert posts[0]["url"] == f"http://10.0.0.5:32400{RESCAN_REFRESH_SUFFIX}"
    headers = posts[0]["headers"]
    assert headers["X-Plex-Token"] == RESCAN_TOKEN
    assert headers["X-Plex-Product"] == identity.product_name
    assert headers["X-Plex-Client-Identifier"] == identity.client_identifier
    assert headers["Accept"] == "application/json"


def test_rescan_skips_without_token(run_db, monkeypatch):
    calls = _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=StubPlexPinResponse(payload={}, status_code=200),
    )

    result = run_db(lambda db: PlexService(db).trigger_rescan())

    assert result.triggered is False
    assert result.skipped is True
    assert result.reason
    assert calls == []


def test_rescan_skips_without_selected_server(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)

    async def seed(db):
        await PlexService(db).save_token(RESCAN_TOKEN)

    run_db(seed)
    calls = _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=StubPlexPinResponse(payload={}, status_code=200),
    )

    result = run_db(lambda db: PlexService(db).trigger_rescan())

    assert result.triggered is False
    assert result.skipped is True
    assert result.reason
    assert _refresh_calls(calls) == []
    assert calls == []


def test_rescan_skips_when_selected_server_missing(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)

    async def seed(db):
        await PlexService(db).save_token(RESCAN_TOKEN)
        db.add(Setting(key=SELECTED_SERVER_KEY, value="does-not-exist"))
        await db.commit()

    run_db(seed)
    calls = _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=StubPlexPinResponse(payload={}, status_code=200),
    )

    result = run_db(lambda db: PlexService(db).trigger_rescan())

    assert result.triggered is False
    assert result.skipped is True
    assert result.reason
    assert _refresh_calls(calls) == []
    assert [call for call in calls if call["method"] == "GET"]


def test_rescan_discovery_error_is_non_raising_failure(run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    run_db(lambda db: _seed_linked_selected(db))
    calls = _install_plex_rescan_stub(
        monkeypatch,
        resources_exc=httpx.ConnectError("boom"),
        refresh_response=StubPlexPinResponse(payload={}, status_code=200),
    )

    result = run_db(lambda db: PlexService(db).trigger_rescan())

    assert result.triggered is False
    assert result.skipped is False
    assert result.reason
    assert _refresh_calls(calls) == []


@pytest.mark.parametrize(
    "failure",
    [
        {"refresh_response": StubPlexPinResponse(payload={}, status_code=500)},
        {"refresh_exc": httpx.ReadTimeout("slow")},
    ],
)
def test_rescan_refresh_failure_is_non_raising(run_db, monkeypatch, failure):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    run_db(lambda db: _seed_linked_selected(db))
    calls = _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=failure.get("refresh_response"),
        refresh_exc=failure.get("refresh_exc"),
    )

    result = run_db(lambda db: PlexService(db).trigger_rescan())

    assert result.triggered is False
    assert result.skipped is False
    assert result.reason
    assert len(_refresh_calls(calls)) == 2


def test_plex_rescan_requires_api_key(client):
    response = client.post("/v1/plex/rescan")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_plex_rescan_success_returns_200(client, auth_headers, run_db, monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    run_db(lambda db: _seed_linked_selected(db))
    _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=StubPlexPinResponse(payload={}, status_code=200),
    )

    response = client.post("/v1/plex/rescan", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body == {"triggered": True, "skipped": False, "reason": None}
    assert set(body.keys()) == {"triggered", "skipped", "reason"}
    assert RESCAN_TOKEN not in response.text
    assert "plex_auth_token" not in response.text


def test_plex_rescan_skip_without_token_returns_200(client, auth_headers, monkeypatch):
    calls = _install_plex_rescan_stub(monkeypatch)

    response = client.post("/v1/plex/rescan", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["triggered"] is False
    assert body["skipped"] is True
    assert body["reason"]
    assert set(body.keys()) == {"triggered", "skipped", "reason"}
    assert _refresh_calls(calls) == []


def test_plex_rescan_upstream_failure_returns_200(
    client, auth_headers, run_db, monkeypatch
):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PLEX_TOKEN_ENCRYPTION_KEY", key)
    run_db(lambda db: _seed_linked_selected(db))
    _install_plex_rescan_stub(
        monkeypatch,
        resources_payload=_server_payload(),
        refresh_response=StubPlexPinResponse(payload={}, status_code=500),
    )

    response = client.post("/v1/plex/rescan", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["triggered"] is False
    assert body["skipped"] is False
    assert body["reason"]
    assert RESCAN_TOKEN not in response.text


def test_plex_rescan_openapi_exposes_expected_fields(client):
    response = client.get("/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    rescan_schema = schema["paths"]["/v1/plex/rescan"]["post"]["responses"]["200"][
        "content"
    ]["application/json"]["schema"]
    ref = rescan_schema["$ref"].split("/")[-1]
    properties = schema["components"]["schemas"][ref]["properties"]
    assert set(properties.keys()) == {"triggered", "skipped", "reason"}


def _stub_rescan(monkeypatch, mode):
    async def _skip(self):
        return PlexRescanResult(triggered=False, skipped=True, reason="stub-skip")

    async def _error(self):
        raise RuntimeError("plex unavailable")

    if mode == "error":
        monkeypatch.setattr(PlexService, "trigger_rescan", _error)
    else:
        monkeypatch.setattr(PlexService, "trigger_rescan", _skip)


def test_match_mutations_keep_status_when_plex_errors(
    client, auth_headers, source_factory, monkeypatch
):
    _stub_rescan(monkeypatch, "error")
    source = source_factory(name="Plex Error Source")

    created = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source["id"],
            "media_type": "movie",
            "local_title": "Err",
            "local_year": 2020,
            "local_folder_path": "Err (2020)",
            "tmdb_id": 101,
        },
    )
    assert created.status_code == 201
    match_id = created.json()["id"]

    duplicate = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source["id"],
            "media_type": "movie",
            "local_title": "Err",
            "local_year": 2020,
            "local_folder_path": "Err (2020)",
            "tmdb_id": 999,
        },
    )
    assert duplicate.status_code == 409

    deleted = client.delete(f"/v1/matches/{match_id}", headers=auth_headers)
    assert deleted.status_code == 204

    created_again = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source["id"],
            "media_type": "movie",
            "local_title": "Err2",
            "local_year": 2020,
            "local_folder_path": "Err2 (2020)",
            "tmdb_id": 102,
        },
    )
    assert created_again.status_code == 201

    params = {
        "source_id": source["id"],
        "media_type": "movie",
        "local_folder_path": "Err2 (2020)",
    }
    unmatched = client.post("/v1/matches/unmatch", headers=auth_headers, params=params)
    assert unmatched.status_code == 204
    second = client.post("/v1/matches/unmatch", headers=auth_headers, params=params)
    assert second.status_code == 404

    invalid = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source["id"],
            "media_type": "book",
            "local_title": "X",
            "local_folder_path": "X",
            "tmdb_id": 1,
        },
    )
    assert invalid.status_code == 422


def test_match_mutations_keep_status_when_plex_unlinked(
    client, auth_headers, source_factory, monkeypatch
):
    _stub_rescan(monkeypatch, "skip")
    source = source_factory(name="Plex Unlinked Source")

    created = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source["id"],
            "media_type": "movie",
            "local_title": "Unlinked",
            "local_year": 2020,
            "local_folder_path": "Unlinked (2020)",
            "tmdb_id": 201,
        },
    )
    assert created.status_code == 201

    deleted = client.delete(f"/v1/matches/{created.json()['id']}", headers=auth_headers)
    assert deleted.status_code == 204