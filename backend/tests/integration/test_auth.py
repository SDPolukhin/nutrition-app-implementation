"""Auth happy-path: register, login, refresh-rotation, logout, /users/me.

The User component is the bootstrap for every other suite — if these
break, nothing else can run.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.integration.factories import login_user, register_user


def test_register_creates_user_and_personal_family(client: TestClient) -> None:
    body = {
        "email": "alice@example.com",
        "password": "correct horse battery staple",
        "name": "Alice",
    }
    r = client.post("/auth/register", json=body)
    assert r.status_code == 201, r.text
    payload = r.json()
    assert "user_id" in payload
    assert payload["access_token"]
    assert payload["refresh_token"]

    me = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )
    assert me.status_code == 200
    profile = me.json()
    assert profile["email"] == "alice@example.com"
    # The personal family is created in the same transaction as the user
    # and is the user's default; both routes must agree on its id.
    assert profile["default_family_id"]


def test_login_returns_fresh_tokens(client: TestClient) -> None:
    register_user(client, email="bob@example.com")
    access, refresh = login_user(client, email="bob@example.com", password="correct horse battery staple")
    assert access
    assert refresh


def test_refresh_rotates_the_refresh_token(client: TestClient) -> None:
    user = register_user(client, email="carol@example.com")
    r = client.post("/auth/refresh", json={"refresh_token": user.refresh_token})
    assert r.status_code == 200
    new = r.json()
    assert new["access_token"]
    assert new["refresh_token"] != user.refresh_token

    # Old refresh token must no longer be usable (rotation, spec §5.3).
    again = client.post("/auth/refresh", json={"refresh_token": user.refresh_token})
    assert again.status_code in (401, 403)


def test_logout_invalidates_the_refresh_token(client: TestClient) -> None:
    user = register_user(client, email="dave@example.com")
    r = client.post("/auth/logout", json={"refresh_token": user.refresh_token})
    assert r.status_code == 204
    follow = client.post("/auth/refresh", json={"refresh_token": user.refresh_token})
    assert follow.status_code in (401, 403)


def test_registration_mode_endpoint_is_public(client: TestClient) -> None:
    r = client.get("/auth/registration-mode")
    assert r.status_code == 200
    assert r.json()["mode"] == "open"
