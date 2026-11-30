"""Focused runtime tests for API input validation and sanitization."""

import pytest

INVALID_IDS = [0, -1, 10**20]
OVERSIZED_TEXT = "x" * 201
OVERSIZED_KEY = "k" * 513


@pytest.mark.parametrize("source_id", INVALID_IDS)
@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/v1/sources/{source_id}"),
        ("patch", "/v1/sources/{source_id}"),
        ("delete", "/v1/sources/{source_id}"),
        ("get", "/v1/sources/{source_id}/items"),
    ],
)
def test_invalid_source_ids_rejected(client, auth_headers, source_id, method, path):
    request = getattr(client, method)
    url = path.format(source_id=source_id)
    kwargs = {"headers": auth_headers}
    if method == "patch":
        kwargs["json"] = {}
    response = request(url, **kwargs)
    assert response.status_code == 422


@pytest.mark.parametrize("tmdb_id", [0, -1])
@pytest.mark.parametrize(
    "path", ["/v1/metadata/{tmdb_id}", "/v1/metadata/{tmdb_id}/images"]
)
def test_invalid_tmdb_ids_rejected(client, auth_headers, stub_tmdb, tmdb_id, path):
    response = client.get(
        path.format(tmdb_id=tmdb_id),
        params={"media_type": "movie"},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_invalid_match_id_rejected(client, auth_headers):
    response = client.delete("/v1/matches/0", headers=auth_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"tmdb_api_key": ""},
        {"tmdb_api_key": "   "},
        {"tvdb_api_key": ""},
        {"omdb_api_key": "  \t "},
        {"anilist_api_key": ""},
        {"tmdb_api_key": OVERSIZED_KEY},
        {"enabled_providers": ["tmdb", "unknown"]},
    ],
)
def test_invalid_settings_rejected(client, auth_headers, payload):
    response = client.patch("/v1/settings", json=payload, headers=auth_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "path", ["/v1/metadata/search", "/v1/matches/search"]
)
@pytest.mark.parametrize(
    "params",
    [
        {"q": "", "media_type": "movie"},
        {"q": "   ", "media_type": "movie"},
        {"q": OVERSIZED_TEXT, "media_type": "movie"},
        {"q": "Matrix", "media_type": "movie", "page": 0},
    ],
)
def test_invalid_search_params_rejected(client, auth_headers, stub_tmdb, path, params):
    response = client.get(path, params=params, headers=auth_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "path",
    [
        "/v1/images/not-a-size/poster.jpg",
        "/v1/images/w500/%2E%2E%2Fescape.jpg",
        "/v1/images/w500/%5Cescape.jpg",
    ],
)
def test_invalid_image_requests_rejected(client, auth_headers, path):
    response = client.get(path, headers=auth_headers)
    assert response.status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [
        {"source_id": 0},
        {"tmdb_id": 0},
        {"local_title": ""},
        {"local_title": "   "},
        {"local_folder_path": "../escape"},
        {"local_folder_path": "/absolute/path"},
    ],
)
def test_invalid_match_create_rejected(client, auth_headers, overrides):
    payload = {
        "source_id": 1,
        "media_type": "movie",
        "local_title": "Stub Title",
        "local_year": 2020,
        "local_folder_path": "Stub Title (2020)",
        "tmdb_id": 101,
    }
    payload.update(overrides)
    response = client.post("/v1/matches", json=payload, headers=auth_headers)
    assert response.status_code == 422


def test_invalid_unmatch_path_rejected(client, auth_headers):
    response = client.post(
        "/v1/matches/unmatch",
        params={
            "source_id": 1,
            "media_type": "movie",
            "local_folder_path": "../escape",
        },
        headers=auth_headers,
    )
    assert response.status_code == 422


@pytest.mark.parametrize("pin_id", ["a" * 65, "bad!id"])
def test_invalid_plex_pin_ids_rejected(client, auth_headers, pin_id):
    response = client.get(
        f"/v1/plex/oauth/poll/{pin_id}", headers=auth_headers
    )
    assert response.status_code == 422


def test_blank_plex_server_id_rejected(client, auth_headers):
    response = client.post(
        "/v1/plex/servers/select",
        json={"server_id": "   "},
        headers=auth_headers,
    )
    assert response.status_code == 422


def test_valid_requests_keep_existing_status(client, auth_headers, source_factory, match_factory):
    source = source_factory()
    match = match_factory(source_id=source["id"])

    assert client.get("/v1/sources", headers=auth_headers).status_code == 200
    assert client.get("/v1/settings", headers=auth_headers).status_code == 200
    assert client.get("/v1/plex/status", headers=auth_headers).status_code == 200

    assert (
        client.delete(f"/v1/matches/{match['id']}", headers=auth_headers).status_code
        == 204
    )
    assert (
        client.delete(f"/v1/sources/{source['id']}", headers=auth_headers).status_code
        == 204
    )
