"""Unit tests for the pure invite-validation helper.

DB-touching paths (locking, atomic consumption with user creation, mint/
list/revoke service methods) are out of scope here for the same reason
test_user_service.py keeps its scope narrow — they live in the
integration suite once one exists. See tests/unit/test_user_service.py.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.components.user.invites import (
    InviteFields,
    InviteRejection,
    generate_invite_token,
    hash_invite_token,
    validate_invite,
)


NOW = datetime(2026, 4, 27, 12, 0, tzinfo=UTC)


def _fields(
    *,
    bound_email: str | None = None,
    expires_at: datetime | None = None,
    consumed_at: datetime | None = None,
) -> InviteFields:
    return InviteFields(
        token_hash="0" * 64,
        bound_email=bound_email,
        expires_at=expires_at,
        consumed_at=consumed_at,
    )


def test_token_hash_is_stable_and_64_hex() -> None:
    token, digest = generate_invite_token()
    assert hash_invite_token(token) == digest
    assert len(digest) == 64
    int(digest, 16)  # asserts valid hex


def test_distinct_tokens() -> None:
    tokens = {generate_invite_token()[0] for _ in range(50)}
    assert len(tokens) == 50


def test_validate_invite_returns_none_for_valid_unbound() -> None:
    assert validate_invite(_fields(), submitted_email="x@y.com", now=NOW) is None


def test_validate_invite_rejects_missing_row() -> None:
    assert (
        validate_invite(None, submitted_email="x@y.com", now=NOW)
        is InviteRejection.NOT_FOUND
    )


def test_validate_invite_rejects_consumed() -> None:
    invite = _fields(consumed_at=NOW - timedelta(hours=1))
    assert (
        validate_invite(invite, submitted_email="x@y.com", now=NOW)
        is InviteRejection.CONSUMED
    )


def test_validate_invite_rejects_expired() -> None:
    invite = _fields(expires_at=NOW - timedelta(seconds=1))
    assert (
        validate_invite(invite, submitted_email="x@y.com", now=NOW)
        is InviteRejection.EXPIRED
    )


def test_validate_invite_accepts_not_yet_expired() -> None:
    invite = _fields(expires_at=NOW + timedelta(hours=1))
    assert validate_invite(invite, submitted_email="x@y.com", now=NOW) is None


def test_validate_invite_treats_expires_at_equal_to_now_as_expired() -> None:
    invite = _fields(expires_at=NOW)
    assert (
        validate_invite(invite, submitted_email="x@y.com", now=NOW)
        is InviteRejection.EXPIRED
    )


def test_validate_invite_email_match_is_case_insensitive() -> None:
    invite = _fields(bound_email="Alice@Example.com")
    assert validate_invite(invite, submitted_email="alice@example.com", now=NOW) is None
    assert validate_invite(invite, submitted_email="ALICE@EXAMPLE.COM", now=NOW) is None


def test_validate_invite_rejects_email_mismatch() -> None:
    invite = _fields(bound_email="alice@example.com")
    assert (
        validate_invite(invite, submitted_email="bob@example.com", now=NOW)
        is InviteRejection.EMAIL_MISMATCH
    )


def test_validate_invite_consumed_takes_priority_over_expired() -> None:
    """Consumption is the more important fact to surface internally —
    both checks land at the same generic 401 externally, but consumed is
    a stronger signal for any future audit logging.
    """
    invite = _fields(
        consumed_at=NOW - timedelta(hours=2),
        expires_at=NOW - timedelta(hours=1),
    )
    assert (
        validate_invite(invite, submitted_email="x@y.com", now=NOW)
        is InviteRejection.CONSUMED
    )
