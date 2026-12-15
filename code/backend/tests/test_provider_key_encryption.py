"""Provider API keys are encrypted at rest and decrypted at use sites."""

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select

from app.api.v1 import matches as matches_api
from app.api.v1 import metadata as metadata_api
from app.api.v1.settings import mask_api_key
from app.core.config import settings
from app.core.crypto import (
    decrypt_provider_key,
    encrypt_provider_key,
    provider_key_cipher,
)
from app.models import Setting

PROVIDER_FIELDS = (
    "tmdb_api_key",
    "tvdb_api_key",
    "omdb_api_key",
    "anilist_api_key",
)


def _setting_value(run_db, key):
    async def read(db):
        row = (
            await db.execute(select(Setting).where(Setting.key == key))
        ).scalar_one_or_none()
        return row.value if row else None

    return run_db(read)


def _seed_setting(run_db, key, value):
    async def write(db):
        db.add(Setting(key=key, value=value))
        await db.commit()

    run_db(write)


@pytest.mark.parametrize("field", PROVIDER_FIELDS)
def test_patch_stores_ciphertext_and_returns_masked_value(
    client, auth_headers, run_db, field
):
    plaintext = f"secret-{field}-abcdefgh"

    response = client.patch(
        "/v1/settings", headers=auth_headers, json={field: plaintext}
    )

    assert response.status_code == 200
    stored = _setting_value(run_db, field)
    assert stored != plaintext
    assert plaintext not in stored
    assert provider_key_cipher().decrypt(stored.encode("utf-8")).decode() == plaintext
    assert response.json()[field] == mask_api_key(plaintext)


def test_get_never_returns_plaintext_and_masking_is_unchanged(
    client, auth_headers, run_db
):
    long_key = "tmdb_abcdefghijklmnop"
    short_key = "short"

    client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"tmdb_api_key": long_key, "tvdb_api_key": short_key},
    )
    response = client.get("/v1/settings", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["tmdb_api_key"] == "tmdb*************mnop"
    assert body["tvdb_api_key"] == short_key
    assert body["anilist_api_key"] is None
    assert long_key not in str(body)


def test_decrypt_then_mask_round_trip():
    plaintext = "provider-key-abcdefgh"

    ciphertext = encrypt_provider_key(plaintext)

    assert ciphertext != plaintext
    assert decrypt_provider_key(ciphertext) == plaintext
    assert mask_api_key(decrypt_provider_key(ciphertext)) == mask_api_key(plaintext)
    assert decrypt_provider_key(None) is None


def test_provider_factories_receive_decrypted_stored_keys(run_db, monkeypatch):
    captured = {}

    class CaptureTVDB:
        def __init__(self, api_key, pin=None):
            captured["tvdb"] = api_key

    class CaptureOMDB:
        def __init__(self, api_key):
            captured["omdb"] = api_key

    class CaptureAniList:
        def __init__(self, api_key):
            captured["anilist"] = api_key

    tvdb_key = "stored-tvdb-abcdefgh"
    omdb_key = "stored-omdb-abcdefgh"
    anilist_key = "stored-anilist-abcdefgh"
    for key, value in (
        ("tvdb_api_key", tvdb_key),
        ("omdb_api_key", omdb_key),
        ("anilist_api_key", anilist_key),
    ):
        _seed_setting(run_db, key, encrypt_provider_key(value))

    monkeypatch.setattr(settings, "TVDB_API_KEY", None)
    monkeypatch.setattr(settings, "OMDB_API_KEY", None)
    monkeypatch.setattr(settings, "ANILIST_API_KEY", None)
    monkeypatch.setattr(metadata_api, "TVDBProvider", CaptureTVDB)
    monkeypatch.setattr(metadata_api, "OMDBProvider", CaptureOMDB)
    monkeypatch.setattr(metadata_api, "AniListProvider", CaptureAniList)
    monkeypatch.setattr(matches_api, "TVDBProvider", CaptureTVDB)
    monkeypatch.setattr(matches_api, "OMDBProvider", CaptureOMDB)
    monkeypatch.setattr(matches_api, "AniListProvider", CaptureAniList)

    async def build_in_metadata(db):
        await metadata_api.get_tvdb_provider(db)
        await metadata_api.get_omdb_provider(db)
        await metadata_api.get_anilist_provider(db)

    async def build_in_matches(db):
        await matches_api.get_tvdb_provider(db)
        await matches_api.get_omdb_provider(db)
        await matches_api.get_anilist_provider(db)

    run_db(build_in_metadata)
    assert captured["tvdb"] == tvdb_key
    assert captured["omdb"] == omdb_key
    assert captured["anilist"] == anilist_key

    captured.clear()
    run_db(build_in_matches)
    assert captured["tvdb"] == tvdb_key
    assert captured["omdb"] == omdb_key
    assert captured["anilist"] == anilist_key


def test_tmdb_factories_receive_decrypted_stored_key(run_db, monkeypatch):
    captured = {}

    class CaptureTMDB:
        def __init__(self, api_key):
            captured.setdefault("keys", []).append(api_key)

    tmdb_key = "stored-tmdb-abcdefgh"
    _seed_setting(run_db, "tmdb_api_key", encrypt_provider_key(tmdb_key))
    monkeypatch.setattr(settings, "TMDB_API_KEY", None)
    monkeypatch.setattr(metadata_api, "TMDBProvider", CaptureTMDB)
    monkeypatch.setattr(matches_api, "TMDBProvider", CaptureTMDB)

    async def build_in_metadata(db):
        await metadata_api.get_tmdb_provider(db)

    async def build_in_matches(db):
        await matches_api.get_tmdb_provider(db)

    run_db(build_in_metadata)
    run_db(build_in_matches)
    assert captured["keys"] == [tmdb_key, tmdb_key]


def test_tmdb_env_key_used_when_no_stored_key(run_db, monkeypatch):
    captured = {}

    class CaptureTMDB:
        def __init__(self, api_key):
            captured["api_key"] = api_key

    monkeypatch.setattr(settings, "TMDB_API_KEY", "env-tmdb-abcdefgh")
    monkeypatch.setattr(metadata_api, "TMDBProvider", CaptureTMDB)

    async def build(db):
        await metadata_api.get_tmdb_provider(db)

    run_db(build)
    assert captured["api_key"] == "env-tmdb-abcdefgh"


def test_tmdb_missing_key_is_503(run_db, monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(settings, "TMDB_API_KEY", None)

    async def build(db):
        await metadata_api.get_tmdb_provider(db)

    with pytest.raises(HTTPException) as excinfo:
        run_db(build)
    assert excinfo.value.status_code == 503
    assert excinfo.value.detail == "TMDB API key not configured"


def test_env_keys_win_over_encrypted_stored_keys(run_db, monkeypatch):
    captured = {}

    class CaptureTVDB:
        def __init__(self, api_key, pin=None):
            captured["api_key"] = api_key

    _seed_setting(
        run_db, "tvdb_api_key", encrypt_provider_key("stored-tvdb-abcdefgh")
    )
    env_key = "environment-tvdb-abcdefgh"
    monkeypatch.setattr(settings, "TVDB_API_KEY", env_key)
    monkeypatch.setattr(metadata_api, "TVDBProvider", CaptureTVDB)

    async def build(db):
        await metadata_api.get_tvdb_provider(db)

    run_db(build)

    assert captured["api_key"] == env_key


def test_legacy_plaintext_rows_are_readable_and_reencrypted_on_save(
    client, auth_headers, run_db, monkeypatch
):
    legacy_key = "legacy-omdb-abcdefgh"
    _seed_setting(run_db, "omdb_api_key", legacy_key)
    monkeypatch.setattr(settings, "OMDB_API_KEY", None)

    assert decrypt_provider_key(legacy_key) == legacy_key

    captured = {}

    class CaptureOMDB:
        def __init__(self, api_key):
            captured["api_key"] = api_key

    monkeypatch.setattr(metadata_api, "OMDBProvider", CaptureOMDB)

    async def build(db):
        await metadata_api.get_omdb_provider(db)

    run_db(build)
    assert captured["api_key"] == legacy_key

    listing = client.get("/v1/settings", headers=auth_headers)
    assert listing.status_code == 200
    assert listing.json()["omdb_api_key"] == mask_api_key(legacy_key)

    replacement = "replacement-abcdefgh"
    patched = client.patch(
        "/v1/settings", headers=auth_headers, json={"omdb_api_key": replacement}
    )
    assert patched.status_code == 200
    stored = _setting_value(run_db, "omdb_api_key")
    assert stored != replacement
    assert stored != legacy_key
    assert decrypt_provider_key(stored) == replacement


@pytest.mark.parametrize(
    ("bad_key", "message"),
    [
        (None, "PROVIDER_KEY_ENCRYPTION_KEY is not configured"),
        ("not-a-valid-fernet-key", "PROVIDER_KEY_ENCRYPTION_KEY is invalid"),
    ],
)
def test_missing_or_invalid_key_fails_closed_on_patch(
    client, auth_headers, run_db, monkeypatch, bad_key, message
):
    monkeypatch.setattr(settings, "PROVIDER_KEY_ENCRYPTION_KEY", bad_key)

    with pytest.raises(RuntimeError, match=message):
        client.patch(
            "/v1/settings",
            headers=auth_headers,
            json={
                "tmdb_api_key": "blocked-tmdb-abcdefgh",
                "tvdb_api_key": "blocked-tvdb-abcdefgh",
            },
        )

    assert _setting_value(run_db, "tmdb_api_key") is None
    assert _setting_value(run_db, "tvdb_api_key") is None


def test_missing_key_fails_closed_on_read(run_db, monkeypatch):
    _seed_setting(run_db, "tmdb_api_key", encrypt_provider_key("stored-key-abcdefgh"))
    monkeypatch.setattr(settings, "PROVIDER_KEY_ENCRYPTION_KEY", None)

    with pytest.raises(
        RuntimeError, match="PROVIDER_KEY_ENCRYPTION_KEY is not configured"
    ):
        decrypt_provider_key(_setting_value(run_db, "tmdb_api_key"))


def test_wrong_key_does_not_leak_ciphertext_as_plaintext(run_db, monkeypatch):
    ciphertext = encrypt_provider_key("stored-key-abcdefgh")
    rotated_key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "PROVIDER_KEY_ENCRYPTION_KEY", rotated_key)

    with pytest.raises(RuntimeError, match="PROVIDER_KEY_ENCRYPTION_KEY is invalid"):
        decrypt_provider_key(ciphertext)
