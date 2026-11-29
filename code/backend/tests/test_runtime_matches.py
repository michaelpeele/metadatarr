"""Runtime coverage for manual match workflows."""

import pytest


def create_match(client, auth_headers, source_id, media_type, folder, title, tmdb_id):
    response = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": source_id,
            "media_type": media_type,
            "local_title": title,
            "local_year": 2020,
            "local_folder_path": folder,
            "tmdb_id": tmdb_id,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_match_create_list_filters_and_delete(client, auth_headers, source_factory):
    first = source_factory(name="First")
    second = source_factory(name="Second")

    movie = create_match(client, auth_headers, first["id"], "movie", "Alpha (2020)", "Alpha", 101)
    show = create_match(client, auth_headers, second["id"], "tv", "Beta (2021)", "Beta", 202)

    assert movie["source_name"] == "First"
    assert show["source_name"] == "Second"
    assert movie["matched_at"] is not None
    assert movie["matched_by"] is not None

    listed = client.get("/v1/matches", headers=auth_headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()} == {movie["id"], show["id"]}

    by_source = client.get(
        "/v1/matches", headers=auth_headers, params={"source_id": first["id"]}
    )
    assert by_source.status_code == 200
    assert [item["id"] for item in by_source.json()] == [movie["id"]]

    by_type = client.get("/v1/matches", headers=auth_headers, params={"media_type": "tv"})
    assert by_type.status_code == 200
    assert [item["id"] for item in by_type.json()] == [show["id"]]

    deleted = client.delete(f"/v1/matches/{movie['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.delete(f"/v1/matches/{movie['id']}", headers=auth_headers).status_code == 404

    remaining = client.get("/v1/matches", headers=auth_headers)
    assert [item["id"] for item in remaining.json()] == [show["id"]]


def test_duplicate_match_prevention(client, auth_headers, source_factory):
    first = source_factory(name="First")
    second = source_factory(name="Second")

    original = create_match(client, auth_headers, first["id"], "movie", "Same (2020)", "Same", 101)
    assert original["id"] is not None

    duplicate = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": first["id"],
            "media_type": "movie",
            "local_title": "Same",
            "local_year": 2020,
            "local_folder_path": "Same (2020)",
            "tmdb_id": 999,
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "Match already exists for this folder path"

    other_source = create_match(client, auth_headers, second["id"], "movie", "Same (2020)", "Same", 101)
    assert other_source["id"] != original["id"]

    other_type = create_match(client, auth_headers, first["id"], "tv", "Same (2020)", "Same", 101)
    assert other_type["id"] != original["id"]


def test_unmatch_moves_item_back_to_unmatched(client, auth_headers, source_factory):
    source = source_factory(name="Unmatch Source")
    match = create_match(client, auth_headers, source["id"], "movie", "Gone (2020)", "Gone", 101)

    params = {
        "source_id": source["id"],
        "media_type": "movie",
        "local_folder_path": "Gone (2020)",
    }
    unmatched = client.post("/v1/matches/unmatch", headers=auth_headers, params=params)
    assert unmatched.status_code == 204
    assert client.get("/v1/matches", headers=auth_headers).json() == []

    second = client.post("/v1/matches/unmatch", headers=auth_headers, params=params)
    assert second.status_code == 404
    assert second.json()["detail"] == "Match not found"


def test_match_requires_existing_source(client, auth_headers):
    response = client.post(
        "/v1/matches",
        headers=auth_headers,
        json={
            "source_id": 999,
            "media_type": "movie",
            "local_title": "Missing",
            "local_folder_path": "Missing (2020)",
            "tmdb_id": 101,
        },
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Source not found"


@pytest.mark.parametrize(
    "payload",
    [
        {"source_id": 1, "media_type": "book", "local_title": "X", "local_folder_path": "X", "tmdb_id": 1},
        {"source_id": 1, "media_type": "movie", "local_folder_path": "X", "tmdb_id": 1},
        {"source_id": 1, "media_type": "movie", "local_title": "X", "local_folder_path": ""},
    ],
)
def test_match_validation_errors(client, auth_headers, payload):
    response = client.post("/v1/matches", headers=auth_headers, json=payload)
    assert response.status_code == 422


def test_match_search_uses_stubbed_provider(client, auth_headers, stub_tmdb):
    stub_tmdb.search_results = [
        {
            "id": 77,
            "title": "Found",
            "vote_average": 7.5,
            "vote_count": 100,
            "media_type": "movie",
        }
    ]

    response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Found", "media_type": "movie"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["total_results"] == 1
    assert payload["candidates"][0]["title"] == "Found"
    assert payload["candidates"][0]["tmdb_id"] == 77
    assert stub_tmdb.search_calls == [("Found", "movie", None)]


def test_match_search_all_providers_merge_with_dedupe_and_order(
    client,
    auth_headers,
    set_enabled_providers,
    stub_tmdb,
    stub_tvdb,
    stub_omdb,
    stub_anilist,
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
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Merge", "media_type": "movie", "provider": "all"},
    )

    assert response.status_code == 200
    body = response.json()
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


def test_match_search_all_providers_respects_enabled_subset(
    client,
    auth_headers,
    set_enabled_providers,
    stub_tmdb,
    stub_tvdb,
    stub_omdb,
    stub_anilist,
):
    set_enabled_providers(["omdb", "tmdb"])
    stub_tmdb.search_results = [{"id": 10, "title": "TMDB Only"}]
    stub_omdb.search_results = [{"id": 20, "title": "OMDb Only"}]

    response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Subset", "media_type": "tv", "provider": "all"},
    )

    assert response.status_code == 200
    body = response.json()
    assert [c["provider"] for c in body["candidates"]] == ["tmdb", "omdb"]
    assert stub_tmdb.search_calls == [("Subset", "tv", None)]
    assert stub_omdb.search_calls == [("Subset", "tv", None)]
    assert stub_tvdb.search_calls == []
    assert stub_anilist.search_calls == []


def test_match_search_all_providers_empty_enabled_set_returns_empty(
    client,
    auth_headers,
    set_enabled_providers,
    stub_tmdb,
    stub_tvdb,
    stub_omdb,
    stub_anilist,
):
    set_enabled_providers([])

    response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Empty", "media_type": "movie", "provider": "all"},
    )

    assert response.status_code == 200
    assert response.json() == {"candidates": [], "total_results": 0}
    assert stub_tmdb.search_calls == []
    assert stub_tvdb.search_calls == []
    assert stub_omdb.search_calls == []
    assert stub_anilist.search_calls == []


def test_match_search_all_providers_isolates_provider_failure(
    client,
    auth_headers,
    set_enabled_providers,
    stub_tmdb,
    stub_tvdb,
    stub_omdb,
    stub_anilist,
):
    stub_tmdb.search_results = [{"id": 1, "title": "TMDB"}]
    stub_tvdb.search_results = [{"id": 2, "title": "TVDB"}]
    stub_anilist.search_results = [{"id": 4, "title": "AniList"}]

    async def failing_search(query, media_type, year=None):
        raise RuntimeError("OMDb unavailable")

    stub_omdb.search = failing_search

    response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Partial", "media_type": "movie", "provider": "all"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_results"] == 3
    assert [c["provider"] for c in body["candidates"]] == ["tmdb", "tvdb", "anilist"]
    assert stub_tmdb.search_calls == [("Partial", "movie", None)]
    assert stub_tvdb.search_calls == [("Partial", "movie", None)]
    assert stub_anilist.search_calls == [("Partial", "movie", None)]


def test_match_search_single_provider_behavior_unchanged(
    client,
    auth_headers,
    set_enabled_providers,
    stub_tmdb,
    stub_tvdb,
    stub_omdb,
    stub_anilist,
):
    set_enabled_providers(["tvdb"])
    stub_tmdb.search_results = [{"id": 5, "title": "Single"}]

    response = client.get(
        "/v1/matches/search",
        headers=auth_headers,
        params={"q": "Single", "media_type": "movie", "provider": "tmdb"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_results"] == 1
    candidate = body["candidates"][0]
    assert candidate["tmdb_id"] == 5
    assert candidate["title"] == "Single"
    assert candidate["provider"] == "tmdb"
    assert stub_tmdb.search_calls == [("Single", "movie", None)]
    assert stub_tvdb.search_calls == []
    assert stub_omdb.search_calls == []
    assert stub_anilist.search_calls == []
