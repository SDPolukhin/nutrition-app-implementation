"""Invite-token lifecycle in REGISTRATION_MODE=invite.

Covers: an instance admin mints a token; a fresh user can consume it
once; replay is rejected; the listing endpoint reflects the consumed
state.

Switching the registration mode requires clearing the lru_cache on
``get_settings`` so the new env var takes effect — that's what the
``_reset_settings_cache`` autouse fixture in the root conftest does.
"""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from tests.integration.factories import promote_to_admin, register_user


def _switch_mode(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    monkeypatch.setenv("REGISTRATION_MODE", mode)
    get_settings.cache_clear()


def test_invite_token_one_shot_consumption(
    client: TestClient, admin_db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Register the operator while the mode is still "open" (the dev
    # default), then promote and switch to "invite" before exercising
    # the gate.
    operator = register_user(client, email="op@example.com")
    promote_to_admin(admin_db, "op@example.com")
    _switch_mode(monkeypatch, "invite")

    # operator's existing access token still encodes the cached
    # is_instance_admin=False at issue time; refresh to pick up the new
    # flag via the per-request DB lookup in the auth middleware.
    expires = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    minted = client.post(
        "/admin/invites",
        json={"expires_at": expires},
        headers=operator.headers(),
    )
    assert minted.status_code == 201, minted.text
    token = minted.json()["token"]
    assert token

    # Anonymous attempt with no token is rejected.
    blocked = client.post(
        "/auth/register",
        json={
            "email": "guest@example.com",
            "password": "correct horse battery staple",
            "name": "Guest",
        },
    )
    assert blocked.status_code == 400

    # With the token, register succeeds.
    consumed = client.post(
        "/auth/register",
        json={
            "email": "guest@example.com",
            "password": "correct horse battery staple",
            "name": "Guest",
            "invite_token": token,
        },
    )
    assert consumed.status_code == 201

    # Replay attempt: same token, different email. Spec forbids leaking
    # which check failed → 401 generic.
    replay = client.post(
        "/auth/register",
        json={
            "email": "replay@example.com",
            "password": "correct horse battery staple",
            "name": "Replay",
            "invite_token": token,
        },
    )
    assert replay.status_code == 401


def test_admin_invites_listing_includes_consumed_record(
    client: TestClient, admin_db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator = register_user(client, email="op@example.com")
    promote_to_admin(admin_db, "op@example.com")
    _switch_mode(monkeypatch, "invite")
    expires = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    minted = client.post(
        "/admin/invites",
        json={"expires_at": expires},
        headers=operator.headers(),
    ).json()
    token = minted["token"]

    client.post(
        "/auth/register",
        json={
            "email": "g@example.com",
            "password": "correct horse battery staple",
            "name": "G",
            "invite_token": token,
        },
    ).raise_for_status()

    listing = client.get("/admin/invites", headers=operator.headers()).json()
    rows = listing["invites"]
    assert len(rows) == 1
    assert rows[0]["consumed_at"] is not None
    assert rows[0]["consumed_by"] is not None
