"""Runtime CORS tests: explicit allowed origins, no wildcard, fail-closed parsing."""

ALLOWED_ORIGIN = "http://localhost:5253"
HTTPS_ORIGIN = "https://metadatarr.tail0307d.ts.net"
DISALLOWED_ORIGIN = "https://evil.example.com"


def test_allowed_origin_get_has_allow_origin_header(client):
    response = client.get("/health", headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN


def test_tailscale_https_origin_get_has_allow_origin_header(client):
    response = client.get("/health", headers={"Origin": HTTPS_ORIGIN})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == HTTPS_ORIGIN


def test_disallowed_origin_get_has_no_allow_origin_header(client):
    response = client.get("/health", headers={"Origin": DISALLOWED_ORIGIN})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_allowed_origin_preflight_has_allow_headers(client):
    response = client.options(
        "/health",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert "access-control-allow-methods" in response.headers


def test_disallowed_origin_preflight_has_no_allow_origin_header(client):
    response = client.options(
        "/health",
        headers={
            "Origin": DISALLOWED_ORIGIN,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in response.headers