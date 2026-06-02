from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from app.config import get_settings


@dataclass(frozen=True)
class AuthContext:
    """Authenticated request context passed through service layers.

    Populated by the auth middleware for external requests. Internal
    calls between components pass this object explicitly — they do not
    re-verify the token.
    """

    user_id: UUID
    family_id: UUID
    role: str
    user_family_ids: tuple[UUID, ...]
    is_instance_admin: bool = False

    def can_manage(self) -> bool:
        return self.role == "admin"

    def require_management(self) -> None:
        from app.shared.exceptions import AuthorizationError

        if not self.can_manage():
            raise AuthorizationError("Admin role required for this operation")

    def require_instance_admin(self) -> None:
        from app.shared.exceptions import AuthorizationError

        if not self.is_instance_admin:
            raise AuthorizationError("Instance admin required for this operation")


def create_access_token(
    user_id: UUID,
    family_id: UUID,
    role: str,
    *,
    now: datetime | None = None,
) -> str:
    settings = get_settings()
    issued = now or datetime.now(UTC)
    expires = issued + timedelta(minutes=settings.access_token_ttl_minutes)
    payload = {
        "sub": str(user_id),
        "fam": str(family_id),
        "rol": role,
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def generate_refresh_token() -> tuple[str, str]:
    """Returns (opaque_token, sha256_hex_hash)."""
    token = secrets.token_urlsafe(48)
    return token, hash_refresh_token(token)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
