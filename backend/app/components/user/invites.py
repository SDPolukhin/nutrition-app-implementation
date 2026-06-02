"""Pure helpers for invite-token validation and minting.

DB I/O lives in the service layer. The functions here are pure so they
can be unit-tested without an SQLAlchemy session — they take in the
already-loaded row (or its relevant fields) plus the submitted email and
clock, and decide whether the invite may be redeemed.
"""
from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

# 32 bytes of entropy → 64-char hex token. Matches the spec.
INVITE_TOKEN_BYTES = 32


class InviteRejection(str, Enum):
    NOT_FOUND = "not_found"
    CONSUMED = "consumed"
    EXPIRED = "expired"
    EMAIL_MISMATCH = "email_mismatch"


@dataclass(frozen=True)
class InviteFields:
    """The slice of an invite row that validation needs.

    Kept independent of the SQLAlchemy model so the helper stays pure
    and the test layer doesn't drag in ORM machinery.
    """

    token_hash: str
    bound_email: str | None
    expires_at: datetime | None
    consumed_at: datetime | None


def hash_invite_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_invite_token() -> tuple[str, str]:
    """Returns (cleartext_token, sha256_hex_hash)."""
    token = secrets.token_urlsafe(INVITE_TOKEN_BYTES)
    return token, hash_invite_token(token)


def validate_invite(
    invite: InviteFields | None,
    *,
    submitted_email: str,
    now: datetime,
) -> InviteRejection | None:
    """Decide whether an invite row may be redeemed.

    Returns None when the invite is valid; otherwise an :class:`InviteRejection`
    describing the failure mode. Callers translate any non-None result to a
    generic 401 (the spec requires that token-state details not leak).
    """
    if invite is None:
        return InviteRejection.NOT_FOUND
    if invite.consumed_at is not None:
        return InviteRejection.CONSUMED
    if invite.expires_at is not None and invite.expires_at <= now:
        return InviteRejection.EXPIRED
    if (
        invite.bound_email is not None
        and invite.bound_email.lower() != submitted_email.lower()
    ):
        return InviteRejection.EMAIL_MISMATCH
    return None
