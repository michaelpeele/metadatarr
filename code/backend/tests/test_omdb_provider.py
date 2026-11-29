"""Offline coverage for the OMDb adapter, provider dispatch, and cache isolation."""

import asyncio

import httpx
import pytest
from sqlalchemy import select

from app.api.v1.settings import mask_api_key
from app.core.crypto import decrypt_provider_key
from app.models import CachedMetadata, Setting
from app.services.providers import BaseProvider, OMDBProvider, TMDBProvider


def run_async(coro):
    return asyncio.run(coro)


def mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_provider_contract_and_identity():
    assert issubclass(OMDBProvider, BaseProvider)
    assert OMDBProvider.provider == "omdb"


def test_search_sends_apikey_and_normalizes_tmdb_shaped_candidates():
    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["apikey"] == "fake-omdb-key"
        assert params["s"] == "Sample"
        assert params["type"] == "movie"
        assert params["y"] == "2020"
        assert params["page"] == "1"
        return httpx.Response(
            200,
            json={
                "Search": [
                    {
                        "Title": "Sample Movie",
                        "Year": "2020",
                        "imdbID": "tt1234567",
                        "Poster": "https://m.media-amazon.com/poster.jpg",
                        "Type": "movie",
                    }
                ],
                "totalResults": "1",
                "Response": "True",
            },
        )

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Sample", "movie", 2020)
        finally:
            await provider.close()

    result = run_async(exercise())
    assert result == [
        {
            "id": 1234567,
            "title": "Sample Movie",
            "name": "Sample Movie",
            "original_title": None,
            "original_name": None,
            "overview": None,
            "release_date": "2020-01-01",
            "first_air_date": None,
            "poster_path": "https://m.media-amazon.com/poster.jpg",
            "backdrop_path": None,
            "vote_average": 0.0,
            "vote_count": 0,
            "genre_ids": [],
        }
    ]


def test_search_series_maps_first_air_date():
    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["type"] == "series"
        assert "y" not in params
        return httpx.Response(
            200,
            json={
                "Search": [
                    {
                        "Title": "Sample Series",
                        "Year": "2019-2021",
                        "imdbID": "tt7654321",
                        "Poster": "N/A",
                        "Type": "series",
                    }
                ]
            },
        )

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Sample Series", "tv")
        finally:
            await provider.close()

    result = run_async(exercise())
    assert result[0]["id"] == 7654321
    assert result[0]["release_date"] is None
    assert result[0]["first_air_date"] == "2019-2021"
    assert result[0]["poster_path"] is None
    assert result[0]["genre_ids"] == []


def test_search_error_payload_returns_empty():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"Response": "False", "Error": "Movie not found!", "totalResults": "0"},
        )

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Missing", "movie")
        finally:
            await provider.close()

    assert run_async(exercise()) == []


def test_search_missing_fields_do_not_raise():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"Search": [{"Title": "Sparse"}]})

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Sparse", "movie")
        finally:
            await provider.close()

    result = run_async(exercise())
    assert len(result) == 1
    assert isinstance(result[0]["id"], int)
    assert result[0]["poster_path"] is None
    assert result[0]["vote_average"] == 0.0
    assert result[0]["genre_ids"] == []


def test_year_filtering_keeps_match_and_drops_single_year_mismatch():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "Search": [
                    {"Title": "Match", "Year": "2020", "imdbID": "tt1"},
                    {"Title": "Mismatch", "Year": "2019", "imdbID": "tt2"},
                    {"Title": "Range", "Year": "2019-2021", "imdbID": "tt3"},
                    {"Title": "Unknown", "Year": "N/A", "imdbID": "tt4"},
                ]
            },
        )

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Filter", "movie", 2020)
        finally:
            await provider.close()

    titles = [item["title"] for item in run_async(exercise())]
    assert titles == ["Match", "Range", "Unknown"]


def test_details_and_images_are_normalized():
    details_payload = {
        "Title": "Sample Movie",
        "Year": "2020",
        "Released": "04 Mar 2020",
        "Runtime": "120 min",
        "Genre": "Action, Drama",
        "Actors": "Actor One, Actor Two",
        "Plot": "A sample plot.",
        "imdbRating": "7.5",
        "imdbVotes": "1,234",
        "imdbID": "tt1234567",
        "Type": "movie",
        "Production": "Studio One",
        "Country": "USA",
        "Language": "English",
        "Website": "https://example.test/movie",
        "totalSeasons": "N/A",
        "Poster": "https://m.media-amazon.com/poster.jpg",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        assert params["apikey"] == "fake-omdb-key"
        assert params["i"] == "tt1234567"
        return httpx.Response(200, json=details_payload)

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.get_details(1234567, "movie")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert details["tmdb_id"] == 1234567
    assert details["provider"] == "omdb"
    assert details["title"] == "Sample Movie"
    assert details["original_title"] == "Sample Movie"
    assert details["overview"] == "A sample plot."
    assert details["release_date"] == "2020-03-04"
    assert details["first_air_date"] is None
    assert details["poster_path"] == "https://m.media-amazon.com/poster.jpg"
    assert details["backdrop_path"] is None
    assert details["vote_average"] == 7.5
    assert details["vote_count"] == 1234
    assert details["genres"] == [{"name": "Action"}, {"name": "Drama"}]
    assert details["runtime"] == 120
    assert details["episode_run_time"] == []
    assert details["number_of_seasons"] is None
    assert details["number_of_episodes"] is None
    assert details["status"] is None
    assert details["tagline"] is None
    assert details["homepage"] == "https://example.test/movie"
    assert details["production_companies"] == [{"name": "Studio One"}]
    assert details["production_countries"] == [{"name": "USA"}]
    assert details["spoken_languages"] == [{"name": "English"}]
    assert details["external_ids"] == {"IMDB": "tt1234567"}
    assert details["credits"] == {"cast": [{"name": "Actor One"}, {"name": "Actor Two"}]}
    assert details["videos"] == {}
    assert details["keywords"] == {}
    assert details["images"] == {
        "posters": [{"file_path": "https://m.media-amazon.com/poster.jpg"}],
        "backdrops": [],
        "logos": [],
    }


def test_series_details_map_runtime_and_seasons():
    details_payload = {
        "Title": "Sample Series",
        "Year": "2019-2021",
        "Released": "04 Mar 2019",
        "Runtime": "45 min",
        "Genre": "Drama",
        "Actors": "Actor One",
        "Plot": "Series plot",
        "imdbRating": "8.1",
        "imdbVotes": "5,000",
        "imdbID": "tt7654321",
        "Type": "series",
        "totalSeasons": "2",
        "Poster": "https://m.media-amazon.com/series.jpg",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=details_payload)

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.get_details(7654321, "tv")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert details["tmdb_id"] == 7654321
    assert details["release_date"] is None
    assert details["first_air_date"] == "2019-03-04"
    assert details["runtime"] is None
    assert details["episode_run_time"] == [45]
    assert details["number_of_seasons"] == 2
    assert details["vote_average"] == 8.1
    assert details["vote_count"] == 5000


def test_details_poster_na_yields_empty_artwork():
    details_payload = {
        "Title": "No Art",
        "Year": "2020",
        "Poster": "N/A",
        "imdbID": "tt1",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=details_payload)

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.get_details(1, "movie")
        finally:
            await provider.close()

    details = run_async(exercise())
    assert details["poster_path"] is None
    assert details["images"] == {"posters": [], "backdrops": [], "logos": []}


def test_http_401_raises_status_error_without_key():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"Error": "Invalid API key!"})

    async def exercise():
        provider = OMDBProvider("fake-omdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            await provider.search("Denied", "movie")
        finally:
            await provider.close()

    with pytest.raises(httpx.HTTPStatusError) as excinfo:
        run_async(exercise())
    assert excinfo.value.response.status_code == 401
    assert "fake-omdb-key" not in str(excinfo.value)


def test_api_search_uses_omdb_stub(client, auth_headers, stub_tmdb, stub_omdb):
    stub_omdb.search_results = [
        {
            "id": 900,
            "name": "OMDb Series",
            "first_air_date": "2022-01-01",
            "vote_average": 8.0,
            "vote_count": 5,
        }
    ]

    response = client.get(
        "/v1/metadata/search",
        headers=auth_headers,
        params={"q": "OMDb Series", "media_type": "tv", "provider": "omdb"},
    )
    assert response.status_code == 200
    candidate = response.json()["candidates"][0]
    assert candidate["tmdb_id"] == 900
    assert candidate["title"] == "OMDb Series"
    assert candidate["provider"] == "omdb"
    assert stub_omdb.search_calls == [("OMDb Series", "tv", None)]
    assert stub_tmdb.search_calls == []

    matches_response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "OMDb Series", "media_type": "tv", "provider": "omdb"},
    )
    assert matches_response.status_code == 200
    assert matches_response.json()["candidates"][0]["provider"] == "omdb"


def test_api_detail_and_images_use_omdb_stub(client, auth_headers, stub_omdb):
    stub_omdb.details = {
        "tmdb_id": 555,
        "title": "OMDb Detail",
        "vote_average": 7.0,
        "vote_count": 3,
    }
    stub_omdb.images = {
        "posters": [{"file_path": "https://m.media-amazon.com/poster.jpg"}]
    }

    detail = client.get(
        "/v1/metadata/555",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "omdb"},
    )
    assert detail.status_code == 200
    body = detail.json()
    assert body["title"] == "OMDb Detail"
    assert body["provider"] == "omdb"
    assert body["images"]["posters"][0]["file_path"].startswith("https://")
    assert stub_omdb.detail_calls == [(555, "tv")]
    assert stub_omdb.image_calls == [(555, "tv")]

    images = client.get(
        "/v1/metadata/555/images",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "omdb"},
    )
    assert images.status_code == 200
    assert images.json() == body["images"]
    assert stub_omdb.image_calls == [(555, "tv")]


def test_cache_rows_are_isolated_by_provider(
    client, auth_headers, stub_tmdb, stub_omdb, run_db
):
    stub_omdb.details = {"tmdb_id": 700, "title": "OMDb Copy", "vote_average": 1, "vote_count": 1}
    stub_tmdb.details = {"tmdb_id": 700, "title": "TMDB Copy", "vote_average": 2, "vote_count": 2}

    omdb_response = client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "omdb"},
    )
    tmdb_response = client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "tmdb"},
    )
    assert omdb_response.json()["title"] == "OMDb Copy"
    assert omdb_response.json()["provider"] == "omdb"
    assert tmdb_response.json()["title"] == "TMDB Copy"
    assert tmdb_response.json()["provider"] == "tmdb"

    assert client.get(
        "/v1/metadata/700",
        headers=auth_headers,
        params={"media_type": "movie", "provider": "omdb"},
    ).json()["title"] == "OMDb Copy"
    assert stub_omdb.detail_calls == [(700, "movie")]
    assert stub_tmdb.detail_calls == [(700, "movie")]

    async def inspect_cache(db):
        rows = (await db.execute(select(CachedMetadata))).scalars().all()
        return sorted((row.provider, row.tmdb_id, row.media_type) for row in rows)

    assert run_db(inspect_cache) == [
        ("omdb", 700, "movie"),
        ("tmdb", 700, "movie"),
    ]


def test_settings_round_trip_masks_omdb_key(client, auth_headers, run_db):
    response = client.patch(
        "/v1/settings",
        headers=auth_headers,
        json={"omdb_api_key": "omdb_abcdefghijklmnop"},
    )
    assert response.status_code == 200
    assert response.json()["omdb_api_key"] == "omdb*************mnop"

    current = client.get("/v1/settings", headers=auth_headers)
    assert current.status_code == 200
    assert current.json()["omdb_api_key"] == "omdb*************mnop"

    async def stored_value(db):
        result = await db.execute(select(Setting).where(Setting.key == "omdb_api_key"))
        setting = result.scalar_one_or_none()
        return setting.value if setting else None

    stored = run_db(stored_value)
    assert stored != "omdb_abcdefghijklmnop"
    assert decrypt_provider_key(stored) == "omdb_abcdefghijklmnop"
    assert mask_api_key(None) is None


def test_default_provider_stays_tmdb(client, auth_headers, stub_tmdb, stub_omdb):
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
    assert stub_omdb.search_calls == []


def test_omdb_without_key_returns_503(client, auth_headers):
    response = client.get(
        "/v1/metadata/search",
        headers=auth_headers,
        params={"q": "Any", "media_type": "movie", "provider": "omdb"},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "OMDb API key not configured"