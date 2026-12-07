"""Runtime coverage for metadata caching and image proxying with a stubbed TMDB provider."""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.models import CachedImage, CachedMetadataAccess


def test_metadata_search_requires_api_key(client, auth_headers, stub_tmdb):
    stub_tmdb.search_results = [
        {"id": 11, "title": "Hit", "vote_average": 8.0, "vote_count": 10}
    ]

    rejected = client.get(
        "/v1/metadata/search", params={"q": "Hit", "media_type": "movie"}
    )
    assert rejected.status_code == 401
    assert rejected.headers.get("www-authenticate") == "Bearer"

    accepted = client.get(
        "/v1/metadata/search",
        params={"q": "Hit", "media_type": "movie"},
        headers=auth_headers,
    )
    assert accepted.status_code == 200
    assert accepted.json()["candidates"][0]["title"] == "Hit"


def test_metadata_search_miss_and_hit_with_stub(client, auth_headers, stub_tmdb, run_db):
    stub_tmdb.search_results = []
    miss = client.get(
        "/v1/metadata/search",
        params={"q": "Nope", "media_type": "movie"},
        headers=auth_headers,
    )

    assert miss.status_code == 200
    assert miss.json() == {"candidates": [], "total_results": 0, "page": 1}
    assert "x-cache" not in miss.headers

    stub_tmdb.search_results = [
        {
            "id": 11,
            "title": "Hit",
            "vote_average": 8.0,
            "vote_count": 10,
            "media_type": "movie",
        }
    ]
    hit = client.get(
        "/v1/metadata/search",
        params={"q": "Hit", "media_type": "movie"},
        headers=auth_headers,
    )

    assert hit.status_code == 200
    candidates = hit.json()["candidates"]
    assert hit.json()["total_results"] == 1
    assert candidates[0]["tmdb_id"] == 11
    assert candidates[0]["title"] == "Hit"
    assert "x-cache" not in hit.headers
    assert stub_tmdb.search_calls == [("Nope", "movie", None), ("Hit", "movie", None)]

    async def access_rows(db):
        return (await db.execute(select(CachedMetadataAccess))).scalars().all()

    assert run_db(access_rows) == []


def test_movie_detail_caching_uses_stub_once(client, auth_headers, stub_tmdb, run_db):
    stub_tmdb.details = {
        "tmdb_id": 101,
        "title": "Movie",
        "release_date": "2020-01-01",
        "vote_average": 7.5,
        "vote_count": 50,
    }
    stub_tmdb.images = {"posters": [{"file_path": "/poster.jpg"}]}

    first = client.get(
        "/v1/metadata/101", headers=auth_headers, params={"media_type": "movie"}
    )
    second = client.get(
        "/v1/metadata/101", headers=auth_headers, params={"media_type": "movie"}
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["title"] == "Movie"
    assert second.json()["title"] == "Movie"
    assert first.json()["release_date"] == "2020-01-01"
    assert first.json()["images"] == {"posters": [{"file_path": "/poster.jpg"}]}
    assert first.json()["matched_by_manual"] is False
    assert stub_tmdb.detail_calls == [(101, "movie")]
    assert stub_tmdb.image_calls == [(101, "movie")]

    async def access_count(db):
        row = (
            await db.execute(
                select(CachedMetadataAccess).where(
                    CachedMetadataAccess.media_type == "movie",
                    CachedMetadataAccess.tmdb_id == 101,
                    CachedMetadataAccess.provider == "tmdb",
                )
            )
        ).scalar_one_or_none()
        return row.access_count if row else None

    assert run_db(access_count) == 2


def test_tv_detail_caching_uses_stub_once(client, auth_headers, stub_tmdb):
    stub_tmdb.details = {
        "tmdb_id": 202,
        "title": "Series",
        "first_air_date": "2021-02-02",
        "number_of_seasons": 2,
        "number_of_episodes": 20,
        "vote_average": 8.1,
        "vote_count": 90,
    }

    first = client.get("/v1/metadata/202", headers=auth_headers, params={"media_type": "tv"})
    second = client.get("/v1/metadata/202", headers=auth_headers, params={"media_type": "tv"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["first_air_date"] == "2021-02-02"
    assert first.json()["number_of_seasons"] == 2
    assert first.json()["number_of_episodes"] == 20
    assert stub_tmdb.detail_calls == [(202, "tv")]
    assert stub_tmdb.image_calls == [(202, "tv")]


def test_season_and_episode_detail_caching(client, auth_headers, stub_tmdb):
    # Season and episode views use TV detail payload fields; no dedicated routes exist.
    cases = [
        (
            301,
            {
                "tmdb_id": 301,
                "title": "Season 1",
                "first_air_date": "2022-01-01",
                "number_of_seasons": 3,
                "number_of_episodes": 10,
                "vote_average": 8.0,
                "vote_count": 40,
            },
        ),
        (
            302,
            {
                "tmdb_id": 302,
                "title": "Episode 1",
                "first_air_date": "2022-01-08",
                "number_of_seasons": 3,
                "number_of_episodes": 11,
                "vote_average": 8.2,
                "vote_count": 30,
            },
        ),
    ]

    for tmdb_id, details in cases:
        stub_tmdb.details = details
        first = client.get(
            f"/v1/metadata/{tmdb_id}", headers=auth_headers, params={"media_type": "tv"}
        )
        second = client.get(
            f"/v1/metadata/{tmdb_id}", headers=auth_headers, params={"media_type": "tv"}
        )

        assert first.status_code == 200
        assert second.status_code == 200
        assert first.json()["title"] == details["title"]
        assert first.json()["number_of_seasons"] == details["number_of_seasons"]
        assert first.json()["number_of_episodes"] == details["number_of_episodes"]

    assert stub_tmdb.detail_calls == [(301, "tv"), (302, "tv")]
    assert stub_tmdb.image_calls == [(301, "tv"), (302, "tv")]


def test_metadata_images_endpoint_uses_cached_images(client, auth_headers, stub_tmdb, run_db):
    stub_tmdb.details = {
        "tmdb_id": 101,
        "title": "Movie",
        "vote_average": 7.5,
        "vote_count": 50,
    }
    stub_tmdb.images = {"posters": [{"file_path": "/cached.jpg"}]}

    detail = client.get(
        "/v1/metadata/101", headers=auth_headers, params={"media_type": "movie"}
    )
    assert detail.status_code == 200

    images = client.get(
        "/v1/metadata/101/images", headers=auth_headers, params={"media_type": "movie"}
    )

    assert images.status_code == 200
    assert images.json() == {"posters": [{"file_path": "/cached.jpg"}]}
    assert stub_tmdb.image_calls == [(101, "movie")]

    async def access_count(db):
        row = (
            await db.execute(
                select(CachedMetadataAccess).where(
                    CachedMetadataAccess.media_type == "movie",
                    CachedMetadataAccess.tmdb_id == 101,
                )
            )
        ).scalar_one_or_none()
        return row.access_count if row else None

    # Detail + cached-images reads both count; the uncached fetch does not.
    assert run_db(access_count) == 2


def test_image_proxy_serves_cached_content_type(
    client, auth_headers, run_db, image_cache_dir
):
    image_bytes = b"fake-webp-bytes"
    local_file = image_cache_dir / "poster.webp"
    local_file.write_bytes(image_bytes)

    async def seed_image(db):
        db.add(
            CachedImage(
                image_path="/poster.webp",
                provider="tmdb",
                content_type="image/webp",
                file_size=len(image_bytes),
                file_path=str(local_file),
                expires_at=datetime.utcnow() + timedelta(days=1),
            )
        )
        await db.commit()

    async def count_cached(db):
        result = await db.execute(select(CachedImage))
        return len(result.scalars().all())

    run_db(seed_image)

    response = client.get("/v1/images/w500/poster.webp", headers=auth_headers)

    assert response.status_code == 200
    assert response.content == image_bytes
    assert response.headers["X-Cache"] == "HIT"
    assert response.headers["Cache-Control"] == "public, max-age=86400"
    assert response.headers["content-type"].startswith("image/webp")
    assert run_db(count_cached) == 1

    async def access_rows(db):
        return (await db.execute(select(CachedMetadataAccess))).scalars().all()

    assert run_db(access_rows) == []


def test_image_proxy_rejects_invalid_size(client, auth_headers):
    response = client.get("/v1/images/not-a-size/poster.jpg", headers=auth_headers)
    assert response.status_code == 422


def test_metadata_all_providers_merge_with_dedupe_and_order(
    client, auth_headers, set_enabled_providers, stub_tmdb, stub_tvdb, stub_omdb, stub_anilist
):
    set_enabled_providers(["anilist", "omdb", "tvdb", "tmdb"])
    stub_tmdb.search_results = [
        {"id": 1, "title": "TMDB Hit"},
        {"id": 1, "title": "TMDB Duplicate"},
    ]
    stub_tvdb.search_results = [{"id": 1, "name": "TVDB Hit"}]
    stub_omdb.search_results = [{"id": 3, "title": "OMDb Hit"}]
    stub_anilist.search_results = [{"id": 3, "title": "AniList Hit"}]

    response = client.get(
        "/v1/metadata/search",
        params={"q": "Merge", "media_type": "movie", "provider": "all"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["page"] == 1
    assert body["total_results"] == 4
    assert [c["provider"] for c in body["candidates"]] == [
        "tmdb",
        "tvdb",
        "omdb",
        "anilist",
    ]
    assert [c["tmdb_id"] for c in body["candidates"]] == [1, 1, 3, 3]
    assert [c["title"] for c in body["candidates"]] == [
        "TMDB Hit",
        "TVDB Hit",
        "OMDb Hit",
        "AniList Hit",
    ]
    for stub in (stub_tmdb, stub_tvdb, stub_omdb, stub_anilist):
        assert stub.search_calls == [("Merge", "movie", None)]


def test_metadata_all_providers_respects_enabled_subset(
    client, auth_headers, set_enabled_providers, stub_tmdb, stub_tvdb, stub_omdb, stub_anilist
):
    set_enabled_providers(["omdb", "tmdb"])
    stub_tmdb.search_results = [{"id": 10, "title": "TMDB Only"}]
    stub_omdb.search_results = [{"id": 20, "title": "OMDb Only"}]

    response = client.get(
        "/v1/metadata/search",
        params={"q": "Subset", "media_type": "tv", "provider": "all"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert [c["provider"] for c in body["candidates"]] == ["tmdb", "omdb"]
    assert stub_tmdb.search_calls == [("Subset", "tv", None)]
    assert stub_omdb.search_calls == [("Subset", "tv", None)]
    assert stub_tvdb.search_calls == []
    assert stub_anilist.search_calls == []


def test_metadata_all_providers_empty_enabled_set_returns_empty(
    client, auth_headers, set_enabled_providers, stub_tmdb, stub_tvdb, stub_omdb, stub_anilist
):
    set_enabled_providers([])

    response = client.get(
        "/v1/metadata/search",
        params={"q": "Empty", "media_type": "movie", "provider": "all"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    assert response.json() == {"candidates": [], "total_results": 0, "page": 1}
    assert stub_tmdb.search_calls == []
    assert stub_tvdb.search_calls == []
    assert stub_omdb.search_calls == []
    assert stub_anilist.search_calls == []


def test_metadata_all_providers_isolates_provider_failure(
    client, auth_headers, set_enabled_providers, stub_tmdb, stub_tvdb, stub_omdb, stub_anilist
):
    stub_tmdb.search_results = [{"id": 1, "title": "TMDB"}]
    stub_tvdb.search_results = [{"id": 2, "title": "TVDB"}]
    stub_anilist.search_results = [{"id": 4, "title": "AniList"}]

    async def failing_search(query, media_type, year=None):
        raise RuntimeError("OMDb unavailable")

    stub_omdb.search = failing_search

    response = client.get(
        "/v1/metadata/search",
        params={"q": "Partial", "media_type": "movie", "provider": "all"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_results"] == 3
    assert [c["provider"] for c in body["candidates"]] == ["tmdb", "tvdb", "anilist"]
    assert stub_tmdb.search_calls == [("Partial", "movie", None)]
    assert stub_tvdb.search_calls == [("Partial", "movie", None)]
    assert stub_anilist.search_calls == [("Partial", "movie", None)]


def test_metadata_single_provider_behavior_unchanged(
    client, auth_headers, set_enabled_providers, stub_tmdb, stub_tvdb, stub_omdb, stub_anilist
):
    set_enabled_providers(["tvdb"])
    stub_tmdb.search_results = [{"id": 5, "title": "Single"}]

    response = client.get(
        "/v1/metadata/search",
        params={"q": "Single", "media_type": "movie", "provider": "tmdb"},
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["page"] == 1
    assert body["total_results"] == 1
    assert len(body["candidates"]) == 1
    candidate = body["candidates"][0]
    assert candidate["tmdb_id"] == 5
    assert candidate["title"] == "Single"
    assert candidate["provider"] == "tmdb"
    assert candidate["media_type"] == "movie"
    assert candidate["genre_ids"] == []
    assert candidate["vote_average"] == 0
    assert stub_tmdb.search_calls == [("Single", "movie", None)]
    assert stub_tvdb.search_calls == []
    assert stub_omdb.search_calls == []
    assert stub_anilist.search_calls == []
