from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.config import get_settings
from app.shared.auth import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
)


def test_access_token_roundtrip() -> None:
    user_id = uuid4()
    family_id = uuid4()
    token = create_access_token(user_id, family_id, "admin")
    payload = decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["fam"] == str(family_id)
    assert payload["rol"] == "admin"
    assert payload["exp"] > payload["iat"]


def test_access_token_respects_ttl() -> None:
    settings = get_settings()
    user_id = uuid4()
    family_id = uuid4()
    now = datetime.now(UTC)
    token = create_access_token(user_id, family_id, "member", now=now)
    payload = decode_access_token(token)
    expected = int((now + timedelta(minutes=settings.access_token_ttl_minutes)).timestamp())
    assert payload["exp"] == expected


def test_expired_token_rejected() -> None:
    user_id = uuid4()
    family_id = uuid4()
    past = datetime.now(UTC) - timedelta(hours=1)
    token = create_access_token(user_id, family_id, "admin", now=past)
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_refresh_token_hash_is_stable() -> None:
    token, digest = generate_refresh_token()
    assert hash_refresh_token(token) == digest
    assert len(digest) == 64  # sha256 hex


def test_refresh_tokens_are_distinct() -> None:
    tokens = {generate_refresh_token()[0] for _ in range(100)}
    assert len(tokens) == 100
