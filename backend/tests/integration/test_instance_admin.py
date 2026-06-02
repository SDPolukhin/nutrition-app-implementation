"""Instance-admin gate on operator HTTP endpoints.

``users.is_instance_admin`` is database-backed and re-read on every
request by the auth middleware, so toggling the flag immediately
affects the next call without needing a token refresh.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.components.user.models import User
from tests.integration.factories import promote_to_admin, register_user


def test_admin_invites_requires_instance_admin(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client, email="alice@example.com")
    r = client.post("/admin/invites", json={}, headers=user.headers())
    assert r.status_code == 403


def test_promote_via_db_unlocks_admin_endpoint(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client, email="alice@example.com")
    # Before promotion: blocked.
    blocked = client.post("/admin/invites", json={}, headers=user.headers())
    assert blocked.status_code == 403

    promote_to_admin(admin_db, "alice@example.com")

    # After promotion: same JWT, new flag — call succeeds because the
    # middleware re-reads is_instance_admin on every request.
    allowed = client.post("/admin/invites", json={}, headers=user.headers())
    assert allowed.status_code == 201


def test_demote_blocks_subsequent_requests(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client, email="alice@example.com")
    promote_to_admin(admin_db, "alice@example.com")
    assert client.post("/admin/invites", json={}, headers=user.headers()).status_code == 201

    admin_db.execute(
        update(User).where(User.email == "alice@example.com").values(is_instance_admin=False)
    )
    admin_db.commit()

    assert client.post("/admin/invites", json={}, headers=user.headers()).status_code == 403
