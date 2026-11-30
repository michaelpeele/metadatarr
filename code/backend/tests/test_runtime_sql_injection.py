"""Runtime regression coverage for the MetaDatarr SQL-injection audit.

Every request below pushes quote, comment, semicolon and wildcard payloads
through request-facing routes. The audited tables are snapshotted around each
call, so a dropped table, an unbound query parameter, or a raw SQL error
surfacing as a 5xx fails immediately.
"""

from urllib.parse import quote as url_quote

import pytest
from sqlalchemy import func, inspect, select

from app.core.crypto import decrypt_provider_key
from app.models import (
    CachedMetadata,
    ManualMatch,
    RegisteredSource,
    RequestLog,
    Setting,
)

INJECTION_PAYLOADS = (
    "'",
    '" OR 1=1 --',
    "'; DROP TABLE settings;--",
    "%",
    "_",
    "\u2019 OR 1=1 --\u2019",  # U+2019 right single quote
    "\u201c OR 1=1 --\u201d",  # U+201C / U+201D curly double quotes
)

# Markers can only come from the query/driver layer: request-validation errors
# may echo the submitted payload itself, so those strings are deliberately not
# treated as leakage.
SQL_ERROR_MARKERS = (
    "sqlite",
    "sqlalchemy",
    "syntax error",
    "traceback",
    "operationalerror",
    "databaseerror",
    "no such table",
    "select * from",
    "insert into",
    "delete from",
)

DATA_MODELS = (RegisteredSource, ManualMatch, Setting, CachedMetadata)
AUDITED_MODELS = DATA_MODELS + (RequestLog,)

STUB_CANDIDATE = {
    "id": 11,
    "title": "Safe Result",
    "vote_average": 8.0,
    "vote_count": 10,
    "media_type": "movie",
}
STUB_DETAILS = {
    "tmdb_id": 101,
    "title": "Safe Detail",
    "vote_average": 7.5,
    "vote_count": 42,
    "media_type": "movie",
}


def snapshot(run_db):
    """Count every audited table and record the full table-name set."""
    async def operation(db):
        counts = {
            model.__tablename__: (
                await db.execute(select(func.count()).select_from(model))
            ).scalar_one()
            for model in AUDITED_MODELS
        }
        counts["table_names"] = await db.run_sync(
            lambda session: set(inspect(session.get_bind()).get_table_names())
        )
        return counts

    return run_db(operation)


def assert_no_sql_error_leak(response):
    body = response.text.lower()
    for marker in SQL_ERROR_MARKERS:
        assert marker not in body, f"SQL error marker {marker!r} leaked: {response.text}"
    assert response.status_code < 500, f"Unexpected 5xx: {response.text}"
    if response.status_code == 422:
        detail = response.json()["detail"]
        if isinstance(detail, list):
            assert all({"loc", "msg", "type"} <= set(item) for item in detail)
        else:
            # Explicit 422s from validation helpers carry a plain message.
            assert isinstance(detail, str)
            assert "invalid" in detail.lower() or "must" in detail.lower()


def request_without_db_mutation(
    client, auth_headers, run_db, method, url, *, expected, params=None, body=None
):
    """Issue one request and prove it neither dropped nor mutated audited rows.

    The request-log middleware intentionally appends exactly one row per
    request; every other audited table must keep its row count, and no table
    may disappear from sqlite_master.
    """
    before = snapshot(run_db)
    kwargs = {"headers": auth_headers}
    if params is not None:
        kwargs["params"] = params
    if body is not None:
        kwargs["json"] = body

    response = client.request(method, url, **kwargs)
    assert_no_sql_error_leak(response)
    assert response.status_code == expected, response.text

    after = snapshot(run_db)
    for model in DATA_MODELS:
        table = model.__tablename__
        assert after[table] == before[table], f"{table} row count changed on {method} {url}"
    assert after[RequestLog.__tablename__] == before[RequestLog.__tablename__] + 1
    assert after["table_names"] == before["table_names"], "A table was created or dropped"
    return response


@pytest.fixture
def seeded(client, auth_headers, source_factory, match_factory, stub_tmdb):
    """Create one source/match and prime the metadata cache before snapshots."""
    source = source_factory()
    match = match_factory(source_id=source["id"])
    stub_tmdb.details = dict(STUB_DETAILS)
    stub_tmdb.images = {"posters": [{"file_path": "/poster.jpg"}]}
    primed = client.get(
        "/v1/metadata/101",
        params={"media_type": "movie"},
        headers=auth_headers,
    )
    assert primed.status_code == 200, primed.text
    return source, match


def test_search_payloads_reach_provider_literally(
    client, auth_headers, stub_tmdb, seeded, run_db
):
    stub_tmdb.search_results = [dict(STUB_CANDIDATE)]
    for path in ("/v1/metadata/search", "/v1/matches/search"):
        for payload in INJECTION_PAYLOADS:
            calls_before = len(stub_tmdb.search_calls)
            response = request_without_db_mutation(
                client,
                auth_headers,
                run_db,
                "GET",
                path,
                expected=200,
                params={
                    "q": payload,
                    "media_type": "movie",
                    "year": 2020,
                    "provider": "tmdb",
                    "page": 1,
                },
            )
            body = response.json()
            assert body["total_results"] == 1
            assert [item["title"] for item in body["candidates"]] == ["Safe Result"]
            assert len(stub_tmdb.search_calls) == calls_before + 1
            assert stub_tmdb.search_calls[-1] == (payload, "movie", 2020)


def test_search_validation_payloads_are_rejected(client, auth_headers, seeded, run_db):
    invalid_params = (
        {"q": "Safe", "media_type": "movie", "year": "'; DROP TABLE settings;--"},
        {"q": "Safe", "media_type": "movie", "page": "1 OR 1=1 --"},
        {"q": "Safe", "media_type": "' OR 1=1 --"},
        {"q": "Safe", "media_type": "movie", "provider": "tmdb'; DROP TABLE settings;--"},
    )
    for path in ("/v1/metadata/search", "/v1/matches/search"):
        for params in invalid_params:
            request_without_db_mutation(
                client,
                auth_headers,
                run_db,
                "GET",
                path,
                expected=422,
                params=params,
            )


def test_match_and_source_filters_reject_injection(
    client, auth_headers, seeded, run_db
):
    source, match = seeded
    for payload in INJECTION_PAYLOADS:
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            "/v1/matches",
            expected=422,
            params={"source_id": payload, "media_type": "movie"},
        )
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            "/v1/matches",
            expected=422,
            params={"source_id": source["id"], "media_type": payload},
        )
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            f"/v1/sources/{source['id']}/items",
            expected=422,
            params={"media_type": payload, "filter": "all"},
        )
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            f"/v1/sources/{source['id']}/items",
            expected=422,
            params={"media_type": "all", "filter": payload},
        )
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            f"/v1/sources/{url_quote(payload, safe='')}/items",
            expected=422,
            params={"media_type": "all"},
        )

    matches = request_without_db_mutation(
        client,
        auth_headers,
        run_db,
        "GET",
        "/v1/matches",
        expected=200,
        params={"source_id": source["id"], "media_type": "movie"},
    )
    assert [row["id"] for row in matches.json()] == [match["id"]]

    items = request_without_db_mutation(
        client,
        auth_headers,
        run_db,
        "GET",
        f"/v1/sources/{source['id']}/items",
        expected=200,
        params={"media_type": "all", "filter": "all"},
    )
    assert items.json()["source_id"] == source["id"]


def test_detail_settings_and_request_log_paths_stay_safe(
    client, auth_headers, seeded, run_db
):
    for payload in INJECTION_PAYLOADS:
        encoded = url_quote(payload, safe="")
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            f"/v1/metadata/{encoded}",
            expected=422,
            params={"media_type": "movie"},
        )
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            f"/v1/metadata/{encoded}/images",
            expected=422,
            params={"media_type": "movie"},
        )
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            "/v1/metadata/search",
            expected=422,
            params={"q": "Safe", "media_type": "movie", "year": payload},
        )

    detail = request_without_db_mutation(
        client,
        auth_headers,
        run_db,
        "GET",
        "/v1/metadata/101",
        expected=200,
        params={"media_type": "movie"},
    )
    assert detail.json()["title"] == "Safe Detail"

    images = request_without_db_mutation(
        client,
        auth_headers,
        run_db,
        "GET",
        "/v1/metadata/101/images",
        expected=200,
        params={"media_type": "movie"},
    )
    assert images.json() == {"posters": [{"file_path": "/poster.jpg"}]}

    for path in ("/v1/settings", "/v1/request-log/stats", "/v1/plex/status"):
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            path,
            expected=200,
            params={"q": "'; DROP TABLE settings;--", "filter": "%_'"},
        )

    # '_' is a legal image-path character by route contract; use the payloads
    # that normalization must reject instead.
    for payload in (
        "'",
        '" OR 1=1 --',
        "'; DROP TABLE settings;--",
        "\u2019 OR 1=1 --\u2019",
        "\u201c OR 1=1 --\u201d",
    ):
        request_without_db_mutation(
            client,
            auth_headers,
            run_db,
            "GET",
            f"/v1/images/w500/{url_quote(payload, safe='')}",
            expected=422,
        )


def test_settings_patch_binds_payload_as_data(client, auth_headers, run_db, seeded):
    async def seed_row(db):
        db.add(Setting(key="tmdb_api_key", value="seed"))
        await db.commit()

    run_db(seed_row)
    payload = "'; DROP TABLE settings;--"
    response = request_without_db_mutation(
        client,
        auth_headers,
        run_db,
        "PATCH",
        "/v1/settings",
        expected=200,
        body={"tmdb_api_key": payload},
    )
    assert "drop table settings" not in response.text.lower()

    async def read_row(db):
        row = (
            await db.execute(select(Setting).where(Setting.key == "tmdb_api_key"))
        ).scalar_one()
        return row.value

    # The literal payload survived as bound data (encrypted at rest), not SQL.
    assert decrypt_provider_key(run_db(read_row)) == payload
