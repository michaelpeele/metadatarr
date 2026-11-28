import uuid

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.core.config import settings
from app.models import Setting
from app.services.plex import (
    CLIENT_IDENTIFIER_KEY,
    PLEX_PRODUCT_NAME,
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