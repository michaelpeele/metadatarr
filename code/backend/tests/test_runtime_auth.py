from app.api.v1.settings import mask_api_key
from app.services.auth import AuthService


def test_missing_api_key_returns_401(client):
    response = client.get("/v1/auth/keys/status")

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing Authorization header"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_api_key_returns_401(client):
    response = client.get(
        "/v1/auth/keys/status",
        headers={"Authorization": "Bearer not-a-valid-key"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or revoked API key"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_revoked_key_cannot_authenticate(client, auth_headers):
    revoke = client.delete("/v1/auth/keys", headers=auth_headers)
    assert revoke.status_code == 204

    response = client.get("/v1/auth/keys/status", headers=auth_headers)

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or revoked API key"


def test_rotate_invalidates_old_key(client, auth_headers, api_key, run_db):
    response = client.post("/v1/auth/keys/rotate", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["key"] != api_key
    assert body["prefix"] == body["key"][:16]

    async def rotate(db):
        full_key, _ = await AuthService.rotate_key(db)
        await db.commit()
        return full_key

    rotated_key = run_db(rotate)

    old_key_response = client.get("/v1/auth/keys/status", headers=auth_headers)
    assert old_key_response.status_code == 401

    new_headers = {"Authorization": f"Bearer {rotated_key}"}
    new_key_response = client.get("/v1/auth/keys/status", headers=new_headers)
    assert new_key_response.status_code == 200
    assert new_key_response.json()["active"] is True
    assert new_key_response.json()["prefix"] == rotated_key[:16]


def test_generate_new_key_invalidates_previous_key(client, auth_headers, api_key, run_db):
    response = client.post("/v1/auth/keys", headers=auth_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["key"] != api_key
    assert body["prefix"] == body["key"][:16]

    async def generate(db):
        full_key, _ = await AuthService.create_api_key(db)
        await db.commit()
        return full_key

    generated_key = run_db(generate)

    old_key_response = client.get("/v1/auth/keys/status", headers=auth_headers)
    assert old_key_response.status_code == 401

    new_headers = {"Authorization": f"Bearer {generated_key}"}
    assert client.get("/v1/auth/keys/status", headers=new_headers).status_code == 200


def test_key_status_reports_active_key_and_last_use(client, auth_headers, api_key):
    response = client.get("/v1/auth/keys/status", headers=auth_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["active"] is True
    assert body["prefix"] == api_key[:16]
    assert body["created_at"] is not None
    assert body["last_used_at"] is not None


def test_api_key_masking_hides_middle_characters():
    key = "tmdb_abcdefghijklmnop"

    assert mask_api_key(key) == "tmdb*************mnop"
    assert mask_api_key("short") == "short"
    assert mask_api_key("") == ""
