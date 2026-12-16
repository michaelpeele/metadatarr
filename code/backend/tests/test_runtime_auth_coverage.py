"""Route-wide API key enforcement for every protected API route."""

import re

from fastapi.routing import APIRoute

from app.core.security import get_current_api_key
from app.main import app


def _requires_api_key(dependant):
    for dependency in dependant.dependencies:
        if dependency.call is get_current_api_key:
            return True
        if _requires_api_key(dependency):
            return True
    return False


def _protected_routes():
    routes = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        if not _requires_api_key(route.dependant):
            continue
        path = re.sub(r"\{[^}]+\}", "1", route.path)
        for method in sorted(route.methods):
            if method in {"HEAD", "OPTIONS"}:
                continue
            routes.append((method, path))
    return sorted(set(routes))


PROTECTED_ROUTES = _protected_routes()


def test_protected_route_inventory_covers_api():
    assert len(PROTECTED_ROUTES) >= 20
    assert ("GET", "/v1/metadata/search") in PROTECTED_ROUTES
    assert ("GET", "/v1/metadata/1") in PROTECTED_ROUTES
    assert ("GET", "/v1/settings") in PROTECTED_ROUTES
    assert ("GET", "/v1/settings/cache/stats") in PROTECTED_ROUTES
    assert ("POST", "/v1/settings/cache/purge") in PROTECTED_ROUTES
    assert ("POST", "/v1/settings/providers/1/test") in PROTECTED_ROUTES
    assert ("POST", "/v1/sources") in PROTECTED_ROUTES
    assert ("GET", "/v1/images/1/1") in PROTECTED_ROUTES
    assert ("GET", "/v1/webhooks") in PROTECTED_ROUTES
    assert ("POST", "/v1/cache-refresh/start") in PROTECTED_ROUTES
    assert ("GET", "/v1/request-log/stats") in PROTECTED_ROUTES
    assert ("GET", "/v1/import/status") in PROTECTED_ROUTES


def test_every_protected_route_rejects_missing_api_key(client):
    for method, path in PROTECTED_ROUTES:
        response = client.request(method, path)
        assert response.status_code == 401, f"{method} {path} returned {response.status_code}"
        assert response.json()["detail"] in {
            "Missing Authorization header",
            "Invalid or revoked API key",
        }
        assert response.headers.get("www-authenticate") == "Bearer"


def test_every_protected_route_rejects_revoked_api_key(client, auth_headers):
    revoked = client.delete("/v1/auth/keys", headers=auth_headers)
    assert revoked.status_code == 204

    for method, path in PROTECTED_ROUTES:
        response = client.request(method, path, headers=auth_headers)
        assert response.status_code == 401, f"{method} {path} returned {response.status_code}"
        assert response.json()["detail"] == "Invalid or revoked API key"
        assert response.headers.get("www-authenticate") == "Bearer"
