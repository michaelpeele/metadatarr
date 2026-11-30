"""Runtime coverage for request logging and retention / rotation."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import RequestLog
from app.services import request_log

SECRET = "secret-value-do-not-store"


def _seed_rows(run_db, rows):
    async def seed(db):
        db.add_all(
            [
                RequestLog(
                    method=method,
                    path=path,
                    status_code=status_code,
                    latency_ms=latency_ms,
                    client_host=client_host,
                    created_at=created_at,
                )
                for (
                    method,
                    path,
                    status_code,
                    latency_ms,
                    client_host,
                    created_at,
                ) in rows
            ]
        )
        await db.commit()

    run_db(seed)


def _count(run_db, path=None):
    async def read(db):
        query = select(func.count()).select_from(RequestLog)
        if path is not None:
            query = query.where(RequestLog.path == path)
        return (await db.execute(query)).scalar_one()

    return run_db(read)


def _rows(run_db):
    async def read(db):
        return (
            await db.execute(select(RequestLog).order_by(RequestLog.id.asc()))
        ).scalars().all()

    return run_db(read)


def test_age_based_retention_prunes_old_and_keeps_recent(run_db):
    now = datetime.utcnow()
    _seed_rows(
        run_db,
        [
            ("GET", "/old", 200, 5, "10.0.0.1", now - timedelta(days=3)),
            ("GET", "/old2", 200, 5, "10.0.0.1", now - timedelta(days=2)),
            ("GET", "/recent", 200, 5, "10.0.0.1", now - timedelta(hours=2)),
        ],
    )
    config = {**request_log.default_config(), "retention_days": 1}

    async def purge(db):
        return await request_log.purge_request_logs(db, config)

    assert run_db(purge) == 2
    assert _count(run_db) == 1
    remaining = _rows(run_db)
    assert remaining[0].path == "/recent"


def test_count_based_retention_trims_to_max_rows(run_db):
    now = datetime.utcnow()
    _seed_rows(
        run_db,
        [
            ("GET", f"/row-{index}", 200, 1, "10.0.0.2", now)
            for index in range(1005)
        ],
    )
    config = {**request_log.default_config(), "max_rows": 1000, "retention_days": 3650}

    async def purge(db):
        return await request_log.purge_request_logs(db, config)

    assert run_db(purge) == 5
    assert _count(run_db) == 1000


def test_config_defaults_and_bounds(run_db):
    defaults = request_log.default_config()
    assert defaults["enabled"] is True
    assert request_log.validate_request_log_config(defaults) == defaults

    for field, invalid in (
        ("retention_days", 0),
        ("retention_days", 3651),
        ("max_rows", 999),
        ("max_rows", 10000001),
        ("sweep_interval_minutes", 0),
        ("sweep_interval_minutes", 10081),
        ("batch_size", 99),
        ("batch_size", 10001),
    ):
        with pytest.raises(ValueError):
            request_log.validate_request_log_config({field: invalid})

    async def read(db):
        return await request_log.get_request_log_config(db)

    assert run_db(read) == defaults


def test_middleware_records_request_without_query_string(client, auth_headers, run_db):
    response = client.get(
        "/v1/settings", headers=auth_headers, params={"api_key": SECRET}
    )
    assert response.status_code == 200

    rows = [row for row in _rows(run_db) if row.path == "/v1/settings"]
    assert rows, "middleware must persist a row for the request"
    row = rows[-1]
    assert row.method == "GET"
    assert row.status_code == 200
    assert row.latency_ms is not None
    assert "?" not in row.path
    assert SECRET not in row.path


def test_logging_failure_never_breaks_the_request(client, auth_headers, monkeypatch):
    async def boom(*args, **kwargs):
        raise RuntimeError("logging backend down")

    monkeypatch.setattr(request_log, "record_request", boom)

    response = client.get("/v1/settings", headers=auth_headers)
    assert response.status_code == 200


def test_privacy_no_secret_or_authorization_persisted(client, auth_headers, run_db):
    response = client.get(
        "/v1/settings", headers=auth_headers, params={"api_key": SECRET}
    )
    assert response.status_code == 200

    rows = [row for row in _rows(run_db) if row.path == "/v1/settings"]
    assert rows
    for row in rows:
        assert row.path == "/v1/settings"
        assert SECRET not in row.path
        assert "Authorization" not in row.path
        assert row.client_host is None or SECRET not in row.client_host


def test_stats_and_purge_endpoints(client, auth_headers, run_db):
    now = datetime.utcnow()
    _seed_rows(
        run_db,
        [
            ("GET", "/stats-old", 200, 3, "10.0.0.3", now - timedelta(days=40)),
            ("GET", "/stats-new", 200, 3, "10.0.0.3", now),
        ],
    )

    stats = client.get("/v1/request-log/stats", headers=auth_headers)
    assert stats.status_code == 200
    body = stats.json()
    assert body["total"] >= 2
    assert body["last_24h"] >= 1
    assert body["retention"]["retention_days"] == request_log.default_config()["retention_days"]

    purged = client.post("/v1/request-log/purge", headers=auth_headers)
    assert purged.status_code == 200
    assert purged.json()["deleted"] >= 1
    assert _count(run_db, "/stats-old") == 0


def test_stats_requires_auth(client):
    assert client.get("/v1/request-log/stats").status_code == 401
    assert client.post("/v1/request-log/purge").status_code == 401