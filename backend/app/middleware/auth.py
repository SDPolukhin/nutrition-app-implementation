from __future__ import annotations

from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, set_rls_current_user, set_rls_session_vars
from app.shared.auth import AuthContext, decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


async def get_current_auth_context(
    token: str | None = Depends(oauth2_scheme),
    x_family_id: str | None = Header(default=None, alias="X-Family-Id"),
    db: Session = Depends(get_db),
) -> AuthContext:
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    try:
        user_id = UUID(payload["sub"])
        default_family_id = UUID(payload["fam"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token payload",
        ) from exc

    if x_family_id is not None:
        try:
            requested_family_id = UUID(x_family_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed X-Family-Id header",
            ) from exc
    else:
        requested_family_id = default_family_id

    # Look up all families the user belongs to, the role in the requested
    # family, and the user's instance-admin flag in a single query.
    # is_instance_admin is loaded from the DB on every request (not cached
    # in the JWT) so revocation takes effect immediately — see
    # components/user/component.md (Instance Administration).
    # Deferred import to avoid circular imports (user models reference Base).
    from app.components.user.models import FamilyMember, User

    # Seed current_user_id so family_members RLS lets us read the
    # caller's own rows before user_family_ids is populated below.
    set_rls_current_user(db, user_id)

    rows = db.execute(
        select(FamilyMember.family_id, FamilyMember.role, User.is_instance_admin)
        .join(User, User.id == FamilyMember.user_id)
        .where(FamilyMember.user_id == user_id)
    ).all()

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No family memberships",
        )

    family_ids = [row.family_id for row in rows]
    is_instance_admin = bool(rows[0].is_instance_admin)

    role = next((row.role for row in rows if row.family_id == requested_family_id), None)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not a member of the requested family",
        )

    ctx = AuthContext(
        user_id=user_id,
        family_id=requested_family_id,
        role=role,
        user_family_ids=tuple(family_ids),
        is_instance_admin=is_instance_admin,
    )

    set_rls_session_vars(
        db,
        user_id=user_id,
        family_id=requested_family_id,
        user_family_ids=family_ids,
    )
    return ctx


def require_instance_admin(
    auth: AuthContext = Depends(get_current_auth_context),
) -> AuthContext:
    """Dependency that gates an endpoint behind ``users.is_instance_admin``.

    Use this for any operator-only HTTP endpoint anywhere in the system —
    not just the User component. See components/user/component.md
    (Operator-Only HTTP Endpoints in Other Components) for the convention.
    The request's X-Family-Id and family role are not consulted; the flag
    is global, not family-scoped.
    """
    if not auth.is_instance_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instance admin required",
        )
    return auth
