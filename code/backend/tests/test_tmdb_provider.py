"""Offline coverage for TMDBProvider.get_season and the BaseProvider default."""

import asyncio

import httpx
import pytest

from app.services.providers import BaseProvider, TMDBProvider


def run_async(coro):
    return asyncio.run(coro)


def mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_get_season_requests_correct_path_and_returns_payload():
    payload = {
        "season_number": 2,
        "episodes": [
            {
                "id": 999,
                "episode_number": 1,
                "name": "Ep 1",
                "overview": "o",
                "runtime": 42,
                "air_date": "2020-01-01",
                "extra": "drop-me-later",
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/3/tv/123/season/2"
        assert request.url.params.get("api_key") == "fake-tmdb-key"
        assert request.headers.get("Authorization") is None
        return httpx.Response(200, json=payload)

    async def exercise():
        provider = TMDBProvider("fake-tmdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.get_season(123, 2)
        finally:
            await provider.close()

    assert run_async(exercise()) == payload


def test_get_season_raises_on_http_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            404, json={"status_code": 34, "status_message": "Not Found"}
        )

    async def exercise():
        provider = TMDBProvider("fake-tmdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            await provider.get_season(123, 99)
        finally:
            await provider.close()

    with pytest.raises(httpx.HTTPStatusError):
        run_async(exercise())


def test_search_sends_api_key_param_not_bearer():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/3/search/movie"
        assert request.url.params.get("api_key") == "fake-tmdb-key"
        assert request.headers.get("Authorization") is None
        return httpx.Response(200, json={"results": [{"id": 603, "title": "The Matrix"}]})

    async def exercise():
        provider = TMDBProvider("fake-tmdb-key")
        await provider.client.aclose()
        provider.client = mock_client(handler)
        try:
            return await provider.search("Matrix", "movie", None)
        finally:
            await provider.close()

    assert run_async(exercise())[0]["title"] == "The Matrix"


def test_base_provider_get_season_default_returns_none():
    class DummyProvider(BaseProvider):
        provider = "dummy"

        async def search(self, query, media_type, year=None):
            return []

        async def get_details(self, tmdb_id, media_type):
            return {}

        async def get_images(self, tmdb_id, media_type):
            return {}

        async def close(self):
            return None

    assert asyncio.run(DummyProvider().get_season(1, 1)) is None
