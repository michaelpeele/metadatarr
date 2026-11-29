"""Offline coverage for the TVDB adapter, provider dispatch, and cache isolation."""

import asyncio
import json

import httpx
import pytest
from sqlalchemy import select

from app.api.v1.settings import mask_api_key
from app.core.crypto import decrypt_provider_key
from app.models import CachedImage, CachedMetadata, Setting
from app.services.metadata import CacheService
from app.services.providers import BaseProvider, TMDBProvider, TVDBProvider


def run_async(coro):
    return asyncio.run(coro)


def mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_provider_contract_and_identity():
    assert issubclass(TMDBProvider, BaseProvider)
    assert issubclass(TVDBProvider, BaseProvider)
    assert TMDBProvider.provider == "tmdb"
    assert TVDBProvider.provider == "tvdb"


def test_login_uses_pin_and_search_sends_bearer():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("/login"):
            assert json.loads(request.content) == {
                "apikey": "fake-tvdb-key",
                "pin": "fake-tvdb-pin",
            }
            return httpx.Response(200, json={"data": {"token": "first-token"}})
        assert request.headers["Authorization"] == "Bearer first-token"
        return httpx.Response(200, json={"data": []})

    async def exercise():
        provider = TVDBProvider("fake-tvdb-key", pin="fake-tvdb-pin")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Matrix", "movie")
        finally:
            await provider.close()

    assert run_async(exercise()) == []
    assert [request.url.path for request in calls] == [
        "/v4/login",
        "/v4/search",
    ]


def test_search_normalizes_tmdb_shaped_candidates():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/login"):
            return httpx.Response(200, json={"data": {"token": "token"}})
        assert dict(request.url.params) == {"query": "Sample", "type": "movie", "year": "2020"}
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "tvdb_id": 123,
                        "title": "Sample Movie",
                        "year": 2020,
                        "overview": "Sample overview",
                        "image": "https://artworks.thetvdb.com/banners/sample.jpg",
                        "rating": 7.5,
                        "votes": 12,
                        "genres": [{"id": 18, "name": "Drama"}],
                    }
                ]
            },
        )

    async def exercise():
        provider = TVDBProvider("key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Sample", "movie", 2020)
        finally:
            await provider.close()

    result = run_async(exercise())
    assert result == [
        {
            "id": 123,
            "title": "Sample Movie",
            "name": "Sample Movie",
            "original_title": None,
            "original_name": None,
            "overview": "Sample overview",
            "release_date": "2020-01-01",
            "first_air_date": None,
            "poster_path": "https://artworks.thetvdb.com/banners/sample.jpg",
            "backdrop_path": None,
            "vote_average": 7.5,
            "vote_count": 12,
            "genre_ids": [18],
        }
    ]


def test_401_triggers_one_relogin_and_retry():
    tokens = iter(["stale-token", "fresh-token"])
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/login"):
            token = next(tokens)
            seen.append(("login", token))
            return httpx.Response(200, json={"data": {"token": token}})
        auth = request.headers["Authorization"]
        seen.append(("search", auth))
        if auth == "Bearer stale-token":
            return httpx.Response(401, json={"message": "expired"})
        return httpx.Response(200, json={"data": []})

    async def exercise():
        provider = TVDBProvider("key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Retry", "tv")
        finally:
            await provider.close()

    assert run_async(exercise()) == []
    assert seen == [
        ("login", "stale-token"),
        ("search", "Bearer stale-token"),
        ("login", "fresh-token"),
        ("search", "Bearer fresh-token"),
    ]


def test_second_401_propagates_http_status_error():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/login"):
            seen.append("login")
            return httpx.Response(200, json={"data": {"token": "token"}})
        seen.append("search")
        return httpx.Response(401, json={"message": "expired"})

    async def exercise():
        provider = TVDBProvider("key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            await provider.search("Denied", "movie")
        finally:
            await provider.close()

    with pytest.raises(httpx.HTTPStatusError) as excinfo:
        run_async(exercise())
    assert excinfo.value.response.status_code == 401
    assert seen == ["login", "search", "login", "search"]


def test_details_and_images_are_normalized():
    paths = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if request.url.path.endswith("/login"):
            return httpx.Response(200, json={"data": {"token": "token"}})
        if request.url.path.endswith("/images"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "posters": [
                            {
                                "id": 9,
                                "image": "https://artworks.thetvdb.com/banners/poster.jpg",
                            }
                        ],
                        "fanart": [
                            {
                                "image": "https://artworks.thetvdb.com/banners/fanart.jpg"
                            }
                        ],
                        "logos": [{"image": "/banners/logo.png"}],
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "data": {
                    "tvdb_id": 77,
                    "name": "Sample Series",
                    "firstAired": "2021-03-04",
                    "overview": "Series overview",
                    "genres": [{"id": 18, "name": "Drama"}],
                    "runtime": 45,
                    "seasons": [{"id": 1}, {"id": 2}],
                    "episodes": [{"id": 1}, {"id": 2}, {"id": 3}],
                    "status": {"id": 1, "name": "Continuing"},
                    "tagline": "Sample tagline",
                    "site": "https://example.test/show",
                    "companies": [{"name": "Studio"}],
                    "languages": [{"name": "English"}],
                    "externalIds": [{"sourceName": "IMDB", "id": "tt1234567"}],
                    "credits": {"cast": [{"name": "Actor"}]},
                    "keywords": ["drama"],
                }
            },
        )

    async def exercise():
        provider = TVDBProvider("key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.get_details(77, "tv")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert paths == ["/v4/login", "/v4/series/77", "/v4/series/77/images"]
    assert details["tmdb_id"] == 77
    assert details["provider"] == "tvdb"
    assert details["title"] == "Sample Series"
    assert details["first_air_date"] == "2021-03-04"
    assert details["release_date"] is None
    assert details["episode_run_time"] == [45]
    assert details["number_of_seasons"] == 2
    assert details["number_of_episodes"] == 3
    assert details["status"] == "Continuing"
    assert details["tagline"] == "Sample tagline"
    assert details["homepage"] == "https://example.test/show"
    assert details["genres"] == [{"id": 18, "name": "Drama"}]
    assert details["production_companies"] == [{"name": "Studio"}]
    assert details["spoken_languages"] == [{"name": "English"}]
    assert details["external_ids"] == {"IMDB": "tt1234567"}
    assert details["credits"] == {"cast": [{"name": "Actor"}]}
    assert details["keywords"] == {"results": ["drama"]}
    assert details["images"] == {
        "posters": [{"file_path": "https://artworks.thetvdb.com/banners/poster.jpg"}],
        "backdrops": [{"file_path": "https://artworks.thetvdb.com/banners/fanart.jpg"}],
        "logos": [{"file_path": "https://artworks.thetvdb.com/banners/logo.png"}],
    }


def test_api_search_uses_tvdb_stub(client, auth_headers, stub_tmdb, stub_tvdb):
    stub_tvdb.search_results = [
        {
            "id": 900,
            "name": "TVDB Series",
            "first_air_date": "2022-01-01",
            "vote_average": 8.0,
            "vote_count": 5,
        }
    ]

    response = client.get(
        "/v1/metadata/search",
        headers=auth_headers,
        params={"q": "TVDB Series", "media_type": "tv", "provider": "tvdb"},
    )
    assert response.status_code == 200
    candidate = response.json()["candidates"][0]
    assert candidate["tmdb_id"] == 900
    assert candidate["title"] == "TVDB Series"
    assert candidate["provider"] == "tvdb"
    assert stub_tvdb.search_calls == [("TVDB Series", "tv", None)]
    assert stub_tmdb.search_calls == []

    matches_response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "TVDB Series", "media_type": "tv", "provider": "tvdb"},
    )
    assert matches_response.status_code == 200
    assert matches_response.json()["candidates"][0]["provider"] == "tvdb"


def test_api_detail_and_images_use_tvdb_stub(client, auth_headers, stub_tvdb):
    stub_tvdb.details = {
        "tmdb_id": 555,
        "title": "TVDB Detail",
        "vote_average": 7.0,
        "vote_count": 3,
    }
    stub_tvdb.images = {
        "posters": [{"file_path": "https://artworks.thetvdb.com/banners/555.jpg"}]
    }

    detail = client.get(
        "/v1/metadata/555",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "tvdb"},
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["title"] == "TVDB Detail"
    assert body["provider"] == "tvdb"
    assert body["images"]["posters"][0]["file_path"].startswith("https://")
    assert stub_tvdb.detail_calls == [(555, "tv")]
    assert stub_tvdb.image_calls == [(555, "tv")]

    images = client.get(
        "/v1/metadata/555/images",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "tvdb"},
    )
    assert images.status_code == 200
    assert images.json() == body["images"]
    assert stub_tvdb.image_calls == [(555, "tv")]


def test_cache_rows_are_isolated_by_provider(
    client, auth_headers, stub_tmdb, stub_tvdb, run_db
):
    stub_tvdb.details = {"tmdb_id": 700, "title": "TVDB Copy", "vote_average": 1, "vote_count": 1}
    stub_tmdb.details = {"tmdb_id": 700, "title": "TMDB Copy", "vote_average": 2, "vote_count": 2}

    tvdb_response = client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "tvdb"},
    )
    tmdb_response = client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "tmdb"},
    )
    assert tvdb_response.json()["title"] == "TVDB Copy"
    assert tvdb_response.json()["provider"] == "tvdb"
    assert tmdb_response.json()["title"] == "TMDB Copy"
    assert tmdb_response.json()["provider"] == "tmdb"

    # A second TVDB read must hit the TVDB row, not the TMDB row.
    assert client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "tvdb"},
    ).json()["title"] == "TVDB Copy"
    assert stub_tvdb.detail_calls == [(700, "movie")]
    assert stub_tmdb.detail_calls == [(700, "movie")]

    async def inspect_cache(db):
        rows = (await db.execute(select(CachedMetadata))).scalars().all()
        return sorted((row.provider, row.tmdb_id, row.media_type) for row in rows)

    assert run_db(inspect_cache) == [
        ("tmdb", 700, "movie"),
        ("tvdb", 700, "movie"),
    ]


def test_cached_images_are_isolated_by_provider(run_db):
    image_url = "https://artworks.thetvdb.com/banners/isolated.jpg"

    async def exercise(db):
        cache = CacheService(db)
        await cache.set_cached_image(
            image_path=image_url,
            provider="tvdb",
            content_type="image/jpeg",
            file_size=10,
            file_path="/tmp/isolated.jpg",
        )
        tvdb_row = await cache.get_cached_image_info(image_url, "tvdb")
        tmdb_row = await cache.get_cached_image_info(image_url, "tmdb")
        rows = (await db.execute(select(CachedImage))).scalars().all()
        return tvdb_row is not None, tmdb_row is not None, [
            (row.image_path, row.provider) for row in rows
        ]

    assert run_db(exercise) == (
        True,
        False,
        [(image_url, "tvdb")],
    )


def test_settings_round_trip_masks_tvdb_key(client, auth_headers, run_db):
    response = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"tvdb_api_key": "tvdb_abcdefghijklmnop"},
    )
    assert response.status_code == 200
    assert response.json()["tvdb_api_key"] == "tvdb*************mnop"

    current = client.get("/v1/settings", headers=auth_headers)
    assert current.status_code == 200
    assert current.json()["tvdb_api_key"] == "tvdb*************mnop"

    async def stored_value(db):
        result = await db.execute(select(Setting).where(Setting.key == "tvdb_api_key"))
        setting = result.scalar_one_or_none()
        return setting.value if setting else None

    stored = run_db(stored_value)
    assert stored != "tvdb_abcdefghijklmnop"
    assert decrypt_provider_key(stored) == "tvdb_abcdefghijklmnop"
    assert mask_api_key(None) is None


def test_default_provider_stays_tmdb(client, auth_headers, stub_tmdb, stub_tvdb):
    stub_tmdb.search_results = [
        {"id": 1, "title": "Default", "vote_average": 5, "vote_count": 1}
    ]
    response = client.get(
        "/v1/metadata/search",
        headers=auth_headers,
        params={"q": "Default", "media_type": "movie"},
    )
    assert response.status_code == 200
    assert response.json()["candidates"][0]["provider"] == "tmdb"
    assert stub_tmdb.search_calls == [("Default", "movie", None)]
    assert stub_tvdb.search_calls == []
