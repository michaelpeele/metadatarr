"""Offline coverage for the AniList adapter, provider dispatch, and cache isolation."""

import asyncio

import httpx
import pytest
from sqlalchemy import select

from app.api.v1.settings import mask_api_key
from app.core.crypto import decrypt_provider_key
from app.models import CachedMetadata, Setting
from app.services.providers import AniListProvider, BaseProvider, TMDBProvider


def run_async(coro):
    return asyncio.run(coro)


def mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _provider(handler, api_key=None):
    provider = AniListProvider(api_key)
    await provider.client.aclose()
    provider.client = mock_client(handler)
    return provider


def test_provider_contract_and_identity():
    assert issubclass(AniListProvider, BaseProvider)
    assert AniListProvider.provider == "anilist"


def test_search_posts_graphql_and_normalizes_tmdb_shaped_candidates():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["body"] = __import__("json").loads(request.content)
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200,
            json={
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 16498,
                                "idMal": 32281,
                                "title": {
                                    "english": "Attack on Titan",
                                    "romaji": "Shingeki no Kyojin",
                                    "native": "\u9032\u6483\u306e\u5de8\u4eba",
                                },
                                "description": "<b>Plot</b> here",
                                "format": "TV",
                                "startDate": {"year": 2013, "month": 4, "day": 7},
                                "coverImage": {
                                    "extraLarge": "https://img/anilist/extra.jpg",
                                    "large": "https://img/anilist/large.jpg",
                                },
                                "bannerImage": "https://img/anilist/banner.jpg",
                                "averageScore": 84,
                                "popularity": 12345,
                                "genres": ["Action"],
                            }
                        ]
                    }
                }
            },
        )

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.search("Attack", "tv", 2013)
        finally:
            await provider.close()

    result = run_async(exercise())
    assert seen["method"] == "POST"
    assert seen["url"] == "https://graphql.anilist.co"
    assert seen["body"]["variables"]["type"] == "ANIME"
    assert seen["body"]["variables"]["search"] == "Attack"
    assert seen["body"]["variables"]["page"] == 1
    assert "query" in seen["body"]
    assert seen["auth"] is None

    assert result == [
        {
            "id": 16498,
            "title": "Attack on Titan",
            "name": "Attack on Titan",
            "original_title": "\u9032\u6483\u306e\u5de8\u4eba",
            "original_name": "\u9032\u6483\u306e\u5de8\u4eba",
            "overview": "Plot here",
            "release_date": None,
            "first_air_date": "2013-04-07",
            "poster_path": "https://img/anilist/extra.jpg",
            "backdrop_path": "https://img/anilist/banner.jpg",
            "vote_average": 8.4,
            "vote_count": 12345,
            "genre_ids": [],
        }
    ]


def test_search_movie_format_maps_release_date_and_filters_year():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 1,
                                "title": {"english": "Movie Match", "romaji": "Movie Match"},
                                "format": "MOVIE",
                                "startDate": {"year": 2020, "month": 1, "day": 1},
                                "averageScore": 70,
                                "popularity": 100,
                            },
                            {
                                "id": 2,
                                "title": {"english": "Movie Mismatch", "romaji": "Movie Mismatch"},
                                "format": "MOVIE",
                                "startDate": {"year": 2019},
                                "averageScore": 60,
                            },
                            {
                                "id": 3,
                                "title": {"english": "A Series", "romaji": "A Series"},
                                "format": "TV",
                                "startDate": {"year": 2020},
                            },
                        ]
                    }
                }
            },
        )

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.search("Movie", "movie", 2020)
        finally:
            await provider.close()

    result = run_async(exercise())
    assert [item["id"] for item in result] == [1]
    assert result[0]["release_date"] == "2020-01-01"
    assert result[0]["first_air_date"] is None


def test_search_season_year_fallback_for_year_filter():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "Page": {
                        "media": [
                            {
                                "id": 5,
                                "title": {"romaji": "No Start"},
                                "format": "TV",
                                "seasonYear": 2021,
                            }
                        ]
                    }
                }
            },
        )

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.search("No Start", "tv", 2021)
        finally:
            await provider.close()

    assert [item["id"] for item in run_async(exercise())] == [5]


def test_graphql_errors_degrade_to_empty():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"errors": [{"message": "Not found."}]}
        )

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.search("Missing", "movie")
        finally:
            await provider.close()

    assert run_async(exercise()) == []


def test_sparse_media_does_not_raise_and_uses_integer_id():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"data": {"Page": {"media": [{"id": 42}]}}},
        )

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.search("Sparse", "tv")
        finally:
            await provider.close()

    result = run_async(exercise())
    assert len(result) == 1
    assert isinstance(result[0]["id"], int)
    assert result[0]["title"] == ""
    assert result[0]["poster_path"] is None
    assert result[0]["vote_average"] == 0.0
    assert result[0]["genre_ids"] == []


def test_details_and_images_normalized_movie():
    media = {
        "id": 100,
        "idMal": 200,
        "title": {"english": "Anime Movie", "romaji": "Anime Movie", "native": "Anime"},
        "description": "<p>Movie overview</p>",
        "format": "MOVIE",
        "status": "FINISHED",
        "startDate": {"year": 2018, "month": 6, "day": 15},
        "coverImage": {
            "extraLarge": "https://img/anilist/movie-extra.jpg",
            "large": "https://img/anilist/movie-large.jpg",
        },
        "bannerImage": "https://img/anilist/movie-banner.jpg",
        "averageScore": 90,
        "popularity": 5000,
        "genres": ["Drama", "Fantasy"],
        "episodes": None,
        "duration": 110,
        "siteUrl": "https://anilist.co/anime/100",
        "countryOfOrigin": "JP",
        "studios": {"nodes": [{"name": "Studio One"}]},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        body = __import__("json").loads(request.content)
        assert body["variables"]["id"] == 100
        return httpx.Response(200, json={"data": {"Media": media}})

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.get_details(100, "movie")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert details["tmdb_id"] == 100
    assert details["provider"] == "anilist"
    assert details["title"] == "Anime Movie"
    assert details["original_title"] == "Anime"
    assert details["overview"] == "Movie overview"
    assert details["release_date"] == "2018-06-15"
    assert details["first_air_date"] is None
    assert details["poster_path"] == "https://img/anilist/movie-extra.jpg"
    assert details["backdrop_path"] == "https://img/anilist/movie-banner.jpg"
    assert details["vote_average"] == 9.0
    assert details["vote_count"] == 5000
    assert details["genres"] == [{"name": "Drama"}, {"name": "Fantasy"}]
    assert details["runtime"] == 110
    assert details["episode_run_time"] == []
    assert details["number_of_seasons"] is None
    assert details["number_of_episodes"] is None
    assert details["status"] == "FINISHED"
    assert details["homepage"] == "https://anilist.co/anime/100"
    assert details["production_companies"] == [{"name": "Studio One"}]
    assert details["production_countries"] == [{"name": "JP"}]
    assert details["external_ids"] == {"ANILIST": 100, "MAL": 200}
    assert details["credits"] == {}
    assert details["videos"] == {}
    assert details["keywords"] == {}
    assert details["images"] == {
        "posters": [{"file_path": "https://img/anilist/movie-extra.jpg"}],
        "backdrops": [{"file_path": "https://img/anilist/movie-banner.jpg"}],
        "logos": [],
    }


def test_details_and_images_normalized_tv():
    media = {
        "id": 300,
        "title": {"english": "Anime Series", "romaji": "Anime Series"},
        "description": "Series overview",
        "format": "TV",
        "status": "RELEASING",
        "startDate": {"year": 2022, "month": 10, "day": 1},
        "coverImage": {"large": "https://img/anilist/tv-large.jpg"},
        "bannerImage": None,
        "averageScore": 75,
        "popularity": 900,
        "genres": ["Action"],
        "episodes": 24,
        "duration": 24,
        "siteUrl": "https://anilist.co/anime/300",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"Media": media}})

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.get_details(300, "tv")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert details["release_date"] is None
    assert details["first_air_date"] == "2022-10-01"
    assert details["runtime"] is None
    assert details["episode_run_time"] == [24]
    assert details["number_of_episodes"] == 24
    assert details["number_of_seasons"] is None
    assert details["external_ids"] == {"ANILIST": 300}
    assert details["poster_path"] == "https://img/anilist/tv-large.jpg"
    assert details["images"] == {
        "posters": [{"file_path": "https://img/anilist/tv-large.jpg"}],
        "backdrops": [],
        "logos": [],
    }


def test_details_sparse_media_returns_defaults():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"Media": {"id": 7}}})

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.get_details(7, "tv")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert details["tmdb_id"] == 7
    assert details["provider"] == "anilist"
    assert details["images"] == {"posters": [], "backdrops": [], "logos": []}


def test_token_configured_sends_bearer_header():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(
            200, json={"data": {"Page": {"media": []}}}
        )

    async def exercise():
        provider = await _provider(handler, api_key="fake-anilist-token")
        try:
            return await provider.search("Any", "tv")
        finally:
            await provider.close()

    run_async(exercise())
    assert seen["auth"] == "Bearer fake-anilist-token"


def test_token_absent_sends_no_auth_header():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return httpx.Response(200, json={"data": {"Page": {"media": []}}})

    async def exercise():
        provider = await _provider(handler)
        try:
            return await provider.search("Any", "tv")
        finally:
            await provider.close()

    run_async(exercise())
    assert seen["auth"] is None


def test_http_429_raises_status_error_without_token():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"errors": [{"message": "Too Many Requests"}]})

    async def exercise():
        provider = await _provider(handler, api_key="super-secret-token-value")
        try:
            await provider.search("Rate", "tv")
        finally:
            await provider.close()

    with pytest.raises(httpx.HTTPStatusError) as excinfo:
        run_async(exercise())
    assert excinfo.value.response.status_code == 429
    assert "super-secret-token-value" not in str(excinfo.value)


def test_api_search_uses_anilist_stub(client, auth_headers, stub_tmdb, stub_anilist):
    stub_anilist.search_results = [
        {
            "id": 900,
            "name": "Anime Series",
            "first_air_date": "2022-01-01",
            "vote_average": 8.0,
            "vote_count": 5,
        }
    ]

    response = client.get(
        "/v1/metadata/search",
        headers=auth_headers,
        params={"q": "Anime Series", "media_type": "tv", "provider": "anilist"},
    )
    assert response.status_code == 200
    candidate = response.json()["candidates"][0]
    assert candidate["tmdb_id"] == 900
    assert candidate["title"] == "Anime Series"
    assert candidate["provider"] == "anilist"
    assert stub_anilist.search_calls == [("Anime Series", "tv", None)]
    assert stub_tmdb.search_calls == []

    matches_response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Anime Series", "media_type": "tv", "provider": "anilist"},
    )
    assert matches_response.status_code == 200
    assert matches_response.json()["candidates"][0]["provider"] == "anilist"


def test_api_detail_and_images_use_anilist_stub(client, auth_headers, stub_anilist):
    stub_anilist.details = {
        "tmdb_id": 555,
        "title": "Anime Detail",
        "vote_average": 7.0,
        "vote_count": 3,
    }
    stub_anilist.images = {
        "posters": [{"file_path": "https://img/anilist/poster.jpg"}]
    }

    detail = client.get(
        "/v1/metadata/555",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "anilist"},
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["title"] == "Anime Detail"
    assert body["provider"] == "anilist"
    assert body["images"]["posters"][0]["file_path"].startswith("https://")
    assert stub_anilist.detail_calls == [(555, "tv")]
    assert stub_anilist.image_calls == [(555, "tv")]

    images = client.get(
        "/v1/metadata/555/images",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "anilist"},
    )
    assert images.status_code == 200
    assert images.json() == body["images"]
    assert stub_anilist.image_calls == [(555, "tv")]


def test_cache_rows_are_isolated_by_provider(
    client, auth_headers, stub_tmdb, stub_anilist, run_db
):
    stub_anilist.details = {"tmdb_id": 700, "title": "AniList Copy", "vote_average": 1, "vote_count": 1}
    stub_tmdb.details = {"tmdb_id": 700, "title": "TMDB Copy", "vote_average": 2, "vote_count": 2}

    anilist_response = client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "anilist"},
    )
    tmdb_response = client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "tmdb"},
    )
    assert anilist_response.json()["title"] == "AniList Copy"
    assert anilist_response.json()["provider"] == "anilist"
    assert tmdb_response.json()["title"] == "TMDB Copy"
    assert tmdb_response.json()["provider"] == "tmdb"

    assert client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "anilist"},
    ).json()["title"] == "AniList Copy"
    assert stub_anilist.detail_calls == [(700, "movie")]
    assert stub_tmdb.detail_calls == [(700, "movie")]

    async def inspect_cache(db):
        rows = (await db.execute(select(CachedMetadata))).scalars().all()
        return sorted((row.provider, row.tmdb_id, row.media_type) for row in rows)

    assert run_db(inspect_cache) == [
        ("anilist", 700, "movie"),
        ("tmdb", 700, "movie"),
    ]


def test_settings_round_trip_masks_anilist_key(client, auth_headers, run_db):
    response = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"anilist_api_key": "anilist_abcdefghijklmnop"},
    )
    assert response.status_code == 200
    assert response.json()["anilist_api_key"] == "anil****************mnop"

    current = client.get("/v1/settings", headers=auth_headers)
    assert current.status_code == 200
    assert current.json()["anilist_api_key"] == "anil****************mnop"

    async def stored_value(db):
        result = await db.execute(select(Setting).where(Setting.key == "anilist_api_key"))
        setting = result.scalar_one_or_none()
        return setting.value if setting else None

    stored = run_db(stored_value)
    assert stored != "anilist_abcdefghijklmnop"
    assert decrypt_provider_key(stored) == "anilist_abcdefghijklmnop"
    assert mask_api_key(None) is None


def test_default_provider_stays_tmdb(client, auth_headers, stub_tmdb, stub_anilist):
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
    assert stub_anilist.search_calls == []


def test_anilist_works_without_configured_key(client, auth_headers, stub_anilist):
    stub_anilist.search_results = [
        {"id": 42, "title": "No Key", "vote_average": 6, "vote_count": 2}
    ]
    response = client.get(
        "/v1/metadata/search",
        headers=auth_headers,
        params={"q": "No Key", "media_type": "tv", "provider": "anilist"},
    )
    assert response.status_code == 200
    assert response.json()["candidates"][0]["provider"] == "anilist"
    assert stub_anilist.search_calls == [("No Key", "tv", None)]