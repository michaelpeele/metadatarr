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
    assert miss.headers.get("x-cache") == "MISS"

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
    assert hit.headers.get("x-cache") == "MISS"
    assert stub_tmdb.search_calls == [("Nope", "movie", None), ("Hit", "movie", None)]

    repeat = client.get(
        "/v1/metadata/search",
        params={"q": "Hit", "media_type": "movie"},
        headers=auth_headers,
    )
    assert repeat.status_code == 200
    assert repeat.headers.get("x-cache") == "HIT"
    assert repeat.json() == hit.json()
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


import httpx
import json
import pytest
from app.models import CachedMetadata


def _attach_season_stub(stub_tmdb, payloads=None, errors=None):
    stub_tmdb.season_calls = []
    payloads = payloads or {}
    errors = errors or {}

    async def get_season(tmdb_id, season_number):
        stub_tmdb.season_calls.append((tmdb_id, season_number))
        if season_number in errors:
            err = errors[season_number]
            raise err
        return payloads.get(season_number)

    stub_tmdb.get_season = get_season
    return stub_tmdb


def _season_payload(season_number, episodes=None, extra_episode_fields=None):
    eps = []
    for ep in (episodes or []):
        row = {
            "id": ep.get("id", 1000 + season_number * 100 + ep.get("episode_number", 1)),
            "episode_number": ep.get("episode_number"),
            "name": ep.get("name"),
            "overview": ep.get("overview"),
            "runtime": ep.get("runtime"),
            "air_date": ep.get("air_date"),
            "still_path": f"/still-s{season_number}.jpg",
            "vote_average": 7.1,
        }
        if extra_episode_fields:
            row.update(extra_episode_fields)
        # allow explicit overrides for the six keys
        for k in ("id", "episode_number", "name", "overview", "runtime", "air_date"):
            if k in ep:
                row[k] = ep[k]
        eps.append(row)
    return {"season_number": season_number, "episodes": eps, "name": f"Season {season_number}", "id": 9000 + season_number}


def _http_status_error(status_code):
    request = httpx.Request("GET", f"https://api.themoviedb.org/3/tv/1/season/{status_code}")
    response = httpx.Response(status_code, request=request)
    return httpx.HTTPStatusError(f"{status_code}", request=request, response=response)


def test_tv_seasons_stale_cache_refills_once_then_hits_cache(client, auth_headers, stub_tmdb, run_db):
    _attach_season_stub(stub_tmdb, payloads={
        1: _season_payload(1, [{"episode_number": 1, "name": "Pilot", "overview": "Intro", "runtime": 42, "air_date": "2020-01-01"}], extra_episode_fields={"crew": [], "guest_stars": []}),
    })
    stub_tmdb.details = {"tmdb_id": 101, "title": "Show", "vote_average": 7.0, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    async def seed(db):
        db.add(CachedMetadata(
            media_type="tv",
            tmdb_id=101,
            provider="tmdb",
            raw_json=json.dumps({"tmdb_id": 101, "title": "Show", "vote_average": 7.0, "vote_count": 1, "images": {"posters": []}, "provider": "tmdb"}),
            fetched_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(days=30),
        ))
        await db.commit()
    run_db(seed)

    first = client.get("/v1/metadata/101", params={"media_type": "tv", "provider": "tmdb", "seasons": "1"}, headers=auth_headers)
    assert first.status_code == 200
    body = first.json()
    assert stub_tmdb.detail_calls == []
    assert stub_tmdb.season_calls == [(101, 1)]
    assert len(body["season_episodes"]) == 1
    assert body["season_episodes"][0]["season_number"] == 1
    ep = body["season_episodes"][0]["episodes"][0]
    assert set(ep.keys()) == {"tmdb_id", "episode_number", "title", "overview", "runtime", "air_date"}
    assert ep["title"] == "Pilot"
    assert ep["tmdb_id"] == 1101

    second = client.get("/v1/metadata/101", params={"media_type": "tv", "provider": "tmdb", "seasons": "1"}, headers=auth_headers)
    assert second.status_code == 200
    assert stub_tmdb.season_calls == [(101, 1)]  # no second upstream season call
    assert stub_tmdb.detail_calls == []

    async def read_cache(db):
        row = (await db.execute(select(CachedMetadata).where(CachedMetadata.media_type == "tv", CachedMetadata.tmdb_id == 101, CachedMetadata.provider == "tmdb"))).scalar_one()
        return json.loads(row.raw_json)
    cached = run_db(read_cache)
    assert [s["season_number"] for s in cached["season_episodes"]] == [1]


def test_tv_seasons_partial_coverage_merges_and_preserves(client, auth_headers, stub_tmdb, run_db):
    _attach_season_stub(stub_tmdb, payloads={
        2: _season_payload(2, [{"episode_number": 1, "name": "S2E1", "overview": "o", "runtime": 30, "air_date": "2021-01-01"}]),
    })
    stub_tmdb.details = {"tmdb_id": 202, "title": "Show2", "vote_average": 7.0, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    async def seed(db):
        db.add(CachedMetadata(
            media_type="tv",
            tmdb_id=202,
            provider="tmdb",
            raw_json=json.dumps({
                "tmdb_id": 202, "title": "Show2", "vote_average": 7.0, "vote_count": 1,
                "images": {"posters": []}, "provider": "tmdb",
                "season_episodes": [{"season_number": 1, "episodes": [{"tmdb_id": 11, "episode_number": 1, "title": "S1E1", "overview": "x", "runtime": 20, "air_date": "2020-01-01"}]}]
            }),
            fetched_at=datetime.utcnow(),
            expires_at=datetime.utcnow() + timedelta(days=30),
        ))
        await db.commit()
    run_db(seed)

    resp = client.get("/v1/metadata/202", params={"media_type": "tv", "provider": "tmdb", "seasons": "1,2"}, headers=auth_headers)
    assert resp.status_code == 200
    assert stub_tmdb.season_calls == [(202, 2)]
    body = resp.json()
    seasons = body["season_episodes"]
    assert [s["season_number"] for s in seasons] == [1, 2]
    assert seasons[0]["episodes"][0]["title"] == "S1E1"
    assert seasons[1]["episodes"][0]["title"] == "S2E1"

    async def read_cache(db):
        row = (await db.execute(select(CachedMetadata).where(CachedMetadata.media_type == "tv", CachedMetadata.tmdb_id == 202, CachedMetadata.provider == "tmdb"))).scalar_one()
        return json.loads(row.raw_json)
    cached = run_db(read_cache)
    assert [s["season_number"] for s in cached["season_episodes"]] == [1, 2]


def test_tv_seasons_shape_six_keys_only(client, auth_headers, stub_tmdb, run_db):
    _attach_season_stub(stub_tmdb, payloads={
        1: _season_payload(1, [{"episode_number": 2, "name": "Ep2", "overview": "o", "runtime": 55, "air_date": "2020-02-01"}], extra_episode_fields={"crew": [{"name": "X"}], "guest_stars": [], "still_path": "/s.jpg"}),
    })
    stub_tmdb.details = {"tmdb_id": 303, "title": "Show3", "vote_average": 7.0, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    resp = client.get("/v1/metadata/303", params={"media_type": "tv", "provider": "tmdb", "seasons": "1"}, headers=auth_headers)
    assert resp.status_code == 200
    ep = resp.json()["season_episodes"][0]["episodes"][0]
    assert set(ep.keys()) == {"tmdb_id", "episode_number", "title", "overview", "runtime", "air_date"}
    assert ep["title"] == "Ep2"
    assert "name" not in ep
    assert "still_path" not in ep
    assert "crew" not in ep


def test_invalid_seasons_return_422(client, auth_headers, stub_tmdb):
    _attach_season_stub(stub_tmdb)
    stub_tmdb.details = {"tmdb_id": 404, "title": "Show", "vote_average": 1, "vote_count": 1}
    for bad in ["abc", "-1", "1001", "", "1,,2"]:
        resp = client.get("/v1/metadata/404", params={"media_type": "tv", "provider": "tmdb", "seasons": bad}, headers=auth_headers)
        assert resp.status_code == 422, bad
    assert stub_tmdb.season_calls == []


def test_movie_and_non_tmdb_ignore_seasons(client, auth_headers, stub_tmdb, stub_tvdb):
    _attach_season_stub(stub_tmdb)
    stub_tmdb.details = {"tmdb_id": 505, "title": "Movie", "vote_average": 1, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    movie = client.get("/v1/metadata/505", params={"media_type": "movie", "provider": "tmdb", "seasons": "1"}, headers=auth_headers)
    assert movie.status_code == 200
    assert movie.json()["season_episodes"] == []
    assert stub_tmdb.season_calls == []

    stub_tvdb.details = {"tmdb_id": 606, "title": "TV", "vote_average": 1, "vote_count": 1}
    stub_tvdb.images = {"posters": []}
    # also attach season stub to tvdb to detect accidental calls
    stub_tvdb.season_calls = []
    async def tvdb_get_season(tmdb_id, season_number):
        stub_tvdb.season_calls.append((tmdb_id, season_number))
        return None
    stub_tvdb.get_season = tvdb_get_season

    tv = client.get("/v1/metadata/606", params={"media_type": "tv", "provider": "tvdb", "seasons": "1"}, headers=auth_headers)
    assert tv.status_code == 200
    assert tv.json()["season_episodes"] == []
    assert stub_tvdb.season_calls == []


def test_old_cached_row_without_season_episodes_serializes(client, auth_headers, stub_tmdb, run_db):
    _attach_season_stub(stub_tmdb)
    async def seed(db):
        db.add(CachedMetadata(
            media_type="tv", tmdb_id=707, provider="tmdb",
            raw_json=json.dumps({"tmdb_id": 707, "title": "Old", "vote_average": 5.0, "vote_count": 2, "images": {}, "provider": "tmdb"}),
            fetched_at=datetime.utcnow(), expires_at=datetime.utcnow() + timedelta(days=30),
        ))
        await db.commit()
    run_db(seed)

    resp = client.get("/v1/metadata/707", params={"media_type": "tv", "provider": "tmdb"}, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["season_episodes"] == []
    assert stub_tmdb.season_calls == []


def test_404_season_skipped_silently(client, auth_headers, stub_tmdb):
    _attach_season_stub(stub_tmdb, payloads={
        1: _season_payload(1, [{"episode_number": 1, "name": "Ep1", "overview": "", "runtime": 10, "air_date": "2020-01-01"}]),
    }, errors={99: _http_status_error(404)})
    stub_tmdb.details = {"tmdb_id": 808, "title": "Show", "vote_average": 1, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    resp = client.get("/v1/metadata/808", params={"media_type": "tv", "provider": "tmdb", "seasons": "1,99"}, headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert [s["season_number"] for s in body["season_episodes"]] == [1]
    assert stub_tmdb.season_calls == [(808, 1), (808, 99)]


def test_failing_season_returns_partial_success(client, auth_headers, stub_tmdb):
    _attach_season_stub(stub_tmdb, payloads={
        1: _season_payload(1, [{"episode_number": 1, "name": "Ep1", "overview": "", "runtime": 10, "air_date": "2020-01-01"}]),
    }, errors={2: _http_status_error(500)})
    stub_tmdb.details = {"tmdb_id": 909, "title": "Show", "vote_average": 1, "vote_count": 1, "status": "Returning Series"}
    stub_tmdb.images = {"posters": []}

    resp = client.get("/v1/metadata/909", params={"media_type": "tv", "provider": "tmdb", "seasons": "1,2"}, headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "Show"
    assert body["status"] == "Returning Series"
    assert [s["season_number"] for s in body["season_episodes"]] == [1]


def test_timeout_season_returns_partial_success(client, auth_headers, stub_tmdb):
    timeout_err = httpx.ConnectTimeout("boom", request=httpx.Request("GET", "https://api.themoviedb.org/3/tv/1/season/2"))
    _attach_season_stub(stub_tmdb, payloads={
        1: _season_payload(1, [{"episode_number": 1, "name": "Ep1", "overview": "", "runtime": 10, "air_date": "2020-01-01"}]),
    }, errors={2: timeout_err})
    stub_tmdb.details = {"tmdb_id": 910, "title": "Show", "vote_average": 1, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    resp = client.get("/v1/metadata/910", params={"media_type": "tv", "provider": "tmdb", "seasons": "1,2"}, headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert [s["season_number"] for s in body["season_episodes"]] == [1]
    assert body["title"] == "Show"


def test_season_zero_and_messy_input_deduped_sorted(client, auth_headers, stub_tmdb):
    _attach_season_stub(stub_tmdb, payloads={
        0: _season_payload(0, [{"episode_number": 1, "name": "Special", "overview": "", "runtime": 5, "air_date": "2019-01-01"}]),
        1: _season_payload(1, [{"episode_number": 1, "name": "Ep1", "overview": "", "runtime": 10, "air_date": "2020-01-01"}]),
        2: _season_payload(2, [{"episode_number": 1, "name": "Ep2", "overview": "", "runtime": 10, "air_date": "2021-01-01"}]),
    })
    stub_tmdb.details = {"tmdb_id": 1001, "title": "Show", "vote_average": 1, "vote_count": 1}
    stub_tmdb.images = {"posters": []}

    resp0 = client.get("/v1/metadata/1001", params={"media_type": "tv", "provider": "tmdb", "seasons": "0"}, headers=auth_headers)
    assert resp0.status_code == 200
    assert stub_tmdb.season_calls == [(1001, 0)]
    assert resp0.json()["season_episodes"][0]["season_number"] == 0

    # messy input
    _attach_season_stub(stub_tmdb, payloads={
        1: _season_payload(1, [{"episode_number": 1, "name": "Ep1", "overview": "", "runtime": 10, "air_date": "2020-01-01"}]),
        2: _season_payload(2, [{"episode_number": 1, "name": "Ep2", "overview": "", "runtime": 10, "air_date": "2021-01-01"}]),
    })
    stub_tmdb.details = {"tmdb_id": 1002, "title": "Show2", "vote_average": 1, "vote_count": 1}
    stub_tmdb.images = {"posters": []}
    resp = client.get("/v1/metadata/1002", params={"media_type": "tv", "provider": "tmdb", "seasons": " 2, 1,2 "}, headers=auth_headers)
    assert resp.status_code == 200
    assert stub_tmdb.season_calls == [(1002, 1), (1002, 2)]
    assert [s["season_number"] for s in resp.json()["season_episodes"]] == [1, 2]


# --- Absolute poster_url/backdrop_url derivation (metadatarr-integration) ---


def test_tmdb_detail_derives_absolute_poster_and_backdrop_urls(client, auth_headers, stub_tmdb, run_db):
    stub_tmdb.details = {
        "tmdb_id": 2101,
        "title": "Poster Movie",
        "release_date": "2020-01-01",
        "poster_path": "/abc.jpg",
        "backdrop_path": "/def.jpg",
        "vote_average": 7.5,
        "vote_count": 50,
    }
    stub_tmdb.images = {"posters": []}

    first = client.get(
        "/v1/metadata/2101", headers=auth_headers, params={"media_type": "movie"}
    )
    second = client.get(
        "/v1/metadata/2101", headers=auth_headers, params={"media_type": "movie"}
    )

    assert first.status_code == 200
    assert second.status_code == 200
    for body in (first.json(), second.json()):
        assert body["poster_path"] == "/abc.jpg"
        assert body["backdrop_path"] == "/def.jpg"
        assert body["poster_url"] == "https://image.tmdb.org/t/p/w500/abc.jpg"
        assert body["backdrop_url"] == "https://image.tmdb.org/t/p/w500/def.jpg"
    assert stub_tmdb.detail_calls == [(2101, "movie")]

    async def read_raw(db):
        row = (
            await db.execute(
                select(CachedMetadata).where(
                    CachedMetadata.media_type == "movie",
                    CachedMetadata.tmdb_id == 2101,
                    CachedMetadata.provider == "tmdb",
                )
            )
        ).scalar_one()
        return row.raw_json

    raw_json = run_db(read_raw)
    stored = json.loads(raw_json)
    assert stored["poster_path"] == "/abc.jpg"
    assert "poster_url" not in stored
    assert "backdrop_url" not in stored
    assert "poster_url" not in raw_json


def test_cached_tmdb_detail_derives_urls_and_raw_json_unchanged(client, auth_headers, stub_tmdb, run_db):
    # Legacy row: no poster_url/backdrop_url and no provider key in the
    # payload. Derivation must still happen on a cache hit (provider
    # defaults to tmdb), without rewriting the stored raw_json.
    raw_before = json.dumps(
        {
            "tmdb_id": 2102,
            "title": "Cached Movie",
            "poster_path": "/cached-poster.jpg",
            "backdrop_path": "/cached-backdrop.jpg",
            "vote_average": 8.0,
            "vote_count": 12,
            "images": {},
        }
    )

    async def seed(db):
        db.add(
            CachedMetadata(
                media_type="movie",
                tmdb_id=2102,
                provider="tmdb",
                raw_json=raw_before,
                fetched_at=datetime.utcnow(),
                expires_at=datetime.utcnow() + timedelta(days=30),
            )
        )
        await db.commit()

    run_db(seed)

    response = client.get(
        "/v1/metadata/2102", headers=auth_headers, params={"media_type": "movie"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["poster_path"] == "/cached-poster.jpg"
    assert body["backdrop_path"] == "/cached-backdrop.jpg"
    assert body["poster_url"] == "https://image.tmdb.org/t/p/w500/cached-poster.jpg"
    assert body["backdrop_url"] == "https://image.tmdb.org/t/p/w500/cached-backdrop.jpg"
    assert stub_tmdb.detail_calls == []

    async def read_raw(db):
        row = (
            await db.execute(
                select(CachedMetadata).where(
                    CachedMetadata.media_type == "movie",
                    CachedMetadata.tmdb_id == 2102,
                    CachedMetadata.provider == "tmdb",
                )
            )
        ).scalar_one()
        return row.raw_json

    assert run_db(read_raw) == raw_before


def test_non_tmdb_detail_returns_null_image_urls(client, auth_headers, stub_tvdb):
    stub_tvdb.details = {
        "tmdb_id": 2103,
        "title": "TVDB Show",
        "poster_path": "https://images.example/poster.jpg",
        "backdrop_path": "https://images.example/backdrop.jpg",
        "vote_average": 8.0,
        "vote_count": 20,
    }
    stub_tvdb.images = {"posters": []}

    response = client.get(
        "/v1/metadata/2103",
        headers=auth_headers,
        params={"media_type": "tv", "provider": "tvdb"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "tvdb"
    assert body["poster_path"] == "https://images.example/poster.jpg"
    assert body["backdrop_path"] == "https://images.example/backdrop.jpg"
    assert body["poster_url"] is None
    assert body["backdrop_url"] is None


def test_tmdb_detail_with_missing_paths_returns_null_image_urls(client, auth_headers, stub_tmdb):
    stub_tmdb.details = {
        "tmdb_id": 2104,
        "title": "No Art Movie",
        "poster_path": None,
        "backdrop_path": "",
        "vote_average": 6.0,
        "vote_count": 3,
    }
    stub_tmdb.images = {"posters": []}

    response = client.get(
        "/v1/metadata/2104", headers=auth_headers, params={"media_type": "movie"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["poster_path"] is None
    assert body["backdrop_path"] == ""
    assert body["poster_url"] is None
    assert body["backdrop_url"] is None


# --- Contract validation: fresh seasons=1,2 then repeat hits cache ---


def test_tv_seasons_1_2_fresh_returns_both_and_repeat_hits_cache(
    client, auth_headers, stub_tmdb, run_db
):
    _attach_season_stub(
        stub_tmdb,
        payloads={
            1: _season_payload(
                1,
                [
                    {
                        "episode_number": 1,
                        "name": "S1E1",
                        "overview": "first",
                        "runtime": 41,
                        "air_date": "2020-01-01",
                    }
                ],
            ),
            2: _season_payload(
                2,
                [
                    {
                        "episode_number": 1,
                        "name": "S2E1",
                        "overview": "second season opener",
                        "runtime": 43,
                        "air_date": "2021-01-01",
                    }
                ],
            ),
        },
    )
    stub_tmdb.details = {
        "tmdb_id": 2201,
        "title": "Contract Show",
        "vote_average": 8.0,
        "vote_count": 10,
    }
    stub_tmdb.images = {"posters": []}

    first = client.get(
        "/v1/metadata/2201",
        params={"media_type": "tv", "provider": "tmdb", "seasons": "1,2"},
        headers=auth_headers,
    )
    assert first.status_code == 200
    body = first.json()
    assert [s["season_number"] for s in body["season_episodes"]] == [1, 2]
    for season in body["season_episodes"]:
        for episode in season["episodes"]:
            assert set(episode.keys()) == {
                "tmdb_id",
                "episode_number",
                "title",
                "overview",
                "runtime",
                "air_date",
            }
    assert stub_tmdb.season_calls == [(2201, 1), (2201, 2)]
    assert stub_tmdb.detail_calls == [(2201, "tv")]

    second = client.get(
        "/v1/metadata/2201",
        params={"media_type": "tv", "provider": "tmdb", "seasons": "1,2"},
        headers=auth_headers,
    )
    assert second.status_code == 200
    assert [s["season_number"] for s in second.json()["season_episodes"]] == [1, 2]
    # Repeat call is served from cache: no further upstream season/detail calls.
    assert stub_tmdb.season_calls == [(2201, 1), (2201, 2)]
    assert stub_tmdb.detail_calls == [(2201, "tv")]

    async def read_cache(db):
        row = (
            await db.execute(
                select(CachedMetadata).where(
                    CachedMetadata.media_type == "tv",
                    CachedMetadata.tmdb_id == 2201,
                    CachedMetadata.provider == "tmdb",
                )
            )
        ).scalar_one()
        return json.loads(row.raw_json)

    cached = run_db(read_cache)
    assert [s["season_number"] for s in cached["season_episodes"]] == [1, 2]
