from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.components.user.invites import (
    InviteFields,
    generate_invite_token,
    hash_invite_token,
    validate_invite,
)
from app.components.user.models import Family, FamilyMember, Invite, RefreshToken, User
from app.config import get_settings
from app.database import set_rls_current_user, set_rls_session_vars
from app.shared.auth import (
    AuthContext,
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
)
from app.shared.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
    ValidationFailedError,
)
from app.shared.currency import DEFAULT_CURRENCY
from app.shared.passwords import hash_password, validate_password, verify_password
from app.shared.uuid7 import uuid7


def _invite_fields(invite: Invite) -> InviteFields:
    """Adapt an ORM :class:`Invite` to the pure :class:`InviteFields` shape
    consumed by :func:`validate_invite`. Keeping the validator pure lets it
    be tested without touching the ORM."""
    return InviteFields(
        token_hash=invite.token_hash,
        bound_email=invite.bound_email,
        expires_at=invite.expires_at,
        consumed_at=invite.consumed_at,
    )


class UserService:
    """Service layer for the User component.

    All methods accept an explicit SQLAlchemy ``Session`` so transactions
    remain under the caller's control, matching the inter-component call
    pattern described in the spec.
    """

    # ----- registration & login -----

    def register(
        self,
        db: Session,
        email: str,
        password: str,
        name: str,
        *,
        invite_token: str | None = None,
    ) -> tuple[User, str, str]:
        settings = get_settings()
        mode = settings.registration_mode

        if mode == "closed":
            # Spec: 403 REGISTRATION_DISABLED before any other validation.
            raise AuthorizationError(
                "Registration is disabled on this instance",
                {"code": "REGISTRATION_DISABLED"},
            )

        if mode == "invite":
            if not invite_token:
                raise ValidationFailedError(
                    "An invite token is required to register on this instance",
                    {"field": "invite_token"},
                )
            invite_row = self._lock_invite_for_consumption(db, invite_token)
            rejection = validate_invite(
                _invite_fields(invite_row) if invite_row is not None else None,
                submitted_email=email,
                now=datetime.now(UTC),
            )
            if rejection is not None:
                # Generic 401 — the spec forbids leaking which check failed.
                raise AuthenticationError("Invite token is not valid")
        else:
            invite_row = None

        validate_password(password)
        user, family = self.bootstrap_user(db, email=email, password=password, name=name)

        if invite_row is not None:
            invite_row.consumed_at = datetime.now(UTC)
            invite_row.consumed_by = user.id
            db.flush()

        access, refresh = self._issue_tokens(db, user.id, family.id, "admin")
        return user, access, refresh

    def bootstrap_user(
        self,
        db: Session,
        *,
        email: str,
        password: str,
        name: str,
        is_instance_admin: bool = False,
    ) -> tuple[User, Family]:
        """Create a user, their personal family, and the admin membership.

        Shared by the HTTP register flow and the operator CLI's
        ``create-admin`` command. Does **not** issue tokens or check the
        registration mode — those concerns live one layer up. Password
        validation is the caller's responsibility.
        """
        existing = db.scalar(select(User).where(User.email == email.lower()))
        if existing is not None:
            raise ConflictError("Email already registered", {"field": "email"})

        user_id = uuid7()
        family_id = uuid7()

        # The /auth/register route is unauthenticated, so the auth
        # middleware has not run and no RLS session vars are set.
        # Pre-seed them with the soon-to-be-inserted ids so the WITH CHECK
        # clauses on users.families and users.family_members pass.
        set_rls_session_vars(
            db,
            user_id=user_id,
            family_id=family_id,
            user_family_ids=[family_id],
        )

        user = User(
            id=user_id,
            email=email.lower(),
            password_hash=hash_password(password),
            name=name,
            is_instance_admin=is_instance_admin,
        )
        family = Family(id=family_id, name=f"{name}'s Family", is_personal=True)
        db.add(user)
        db.add(family)
        db.flush()

        db.add(FamilyMember(family_id=family.id, user_id=user.id, role="admin"))
        user.default_family_id = family.id
        db.flush()
        return user, family

    def _lock_invite_for_consumption(self, db: Session, token: str) -> Invite | None:
        """Look up an invite by token hash and acquire a row lock.

        ``SELECT ... FOR UPDATE`` ensures two concurrent registrations
        cannot both consume the same invite — the second one will see
        ``consumed_at IS NOT NULL`` after the first commits and the
        :func:`validate_invite` check will reject it.
        """
        digest = hash_invite_token(token)
        return db.scalar(
            select(Invite).where(Invite.token_hash == digest).with_for_update()
        )

    def login(self, db: Session, email: str, password: str) -> tuple[User, str, str]:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None or not verify_password(password, user.password_hash):
            # Generic error to prevent user enumeration.
            raise AuthenticationError("Invalid email or password")

        if user.default_family_id is None:
            raise AuthenticationError("User has no default family")

        # Login is unauthenticated, so RLS session vars carry only the
        # connection-level defaults. Seed current_user_id so the
        # family_members policy's self-row branch lets us read this user's
        # own membership before user_family_ids is known.
        set_rls_current_user(db, user.id)

        membership = db.scalar(
            select(FamilyMember).where(
                FamilyMember.user_id == user.id,
                FamilyMember.family_id == user.default_family_id,
            )
        )
        if membership is None:
            raise AuthenticationError("Default family membership missing")

        access, refresh = self._issue_tokens(db, user.id, user.default_family_id, membership.role)
        return user, access, refresh

    def refresh(self, db: Session, opaque_token: str) -> tuple[str, str]:
        now = datetime.now(UTC)
        digest = hash_refresh_token(opaque_token)
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == digest))
        if row is None:
            raise AuthenticationError("Refresh token invalid")
        if row.expires_at <= now:
            db.delete(row)
            raise AuthenticationError("Refresh token expired")

        user = db.get(User, row.user_id)
        if user is None or user.default_family_id is None:
            db.delete(row)
            raise AuthenticationError("User not found")

        # /auth/refresh runs without the auth middleware, so seed
        # current_user_id for the family_members policy's self-row branch.
        set_rls_current_user(db, user.id)

        membership = db.scalar(
            select(FamilyMember).where(
                FamilyMember.user_id == user.id,
                FamilyMember.family_id == user.default_family_id,
            )
        )
        if membership is None:
            db.delete(row)
            raise AuthenticationError("Default family membership missing")

        # Rotate: delete old refresh token and issue new pair.
        db.delete(row)
        access, refresh = self._issue_tokens(db, user.id, user.default_family_id, membership.role)
        return access, refresh

    def logout(self, db: Session, opaque_token: str) -> None:
        digest = hash_refresh_token(opaque_token)
        db.execute(delete(RefreshToken).where(RefreshToken.token_hash == digest))

    # ----- profile -----

    def get_profile(self, db: Session, user_id: UUID) -> dict:
        user = db.get(User, user_id)
        if user is None:
            raise ResourceNotFoundError("User not found")

        rows = db.execute(
            select(FamilyMember, Family)
            .join(Family, Family.id == FamilyMember.family_id)
            .where(FamilyMember.user_id == user.id)
        ).all()
        families = [
            {
                "family_id": fam.id,
                "name": fam.name,
                "role": mem.role,
                "is_personal": fam.is_personal,
            }
            for mem, fam in rows
        ]
        return {
            "id": user.id,
            "email": user.email,
            "name": user.name,
            "default_family_id": user.default_family_id,
            "receipt_language": user.receipt_language,
            "is_instance_admin": user.is_instance_admin,
            "families": families,
            "created_at": user.created_at,
        }

    def update_profile(
        self,
        db: Session,
        user_id: UUID,
        *,
        name: str | None = None,
        default_family_id: UUID | None = None,
        receipt_language: str | None = None,
    ) -> dict:
        user = db.get(User, user_id)
        if user is None:
            raise ResourceNotFoundError("User not found")

        if name is not None:
            user.name = name

        if default_family_id is not None:
            membership = db.scalar(
                select(FamilyMember).where(
                    FamilyMember.user_id == user.id,
                    FamilyMember.family_id == default_family_id,
                )
            )
            if membership is None:
                raise AuthorizationError("Not a member of the requested family")
            user.default_family_id = default_family_id

        if receipt_language is not None:
            user.receipt_language = receipt_language

        db.flush()
        return self.get_profile(db, user.id)

    # ----- family management -----

    def create_family(
        self,
        db: Session,
        actor: AuthContext,
        name: str,
        *,
        currency_code: str | None = None,
    ) -> Family:
        family = Family(
            id=uuid7(),
            name=name,
            is_personal=False,
            currency_code=currency_code or DEFAULT_CURRENCY,
        )
        db.add(family)
        db.flush()
        db.add(FamilyMember(family_id=family.id, user_id=actor.user_id, role="admin"))
        db.flush()
        return family

    def update_family(
        self,
        db: Session,
        actor: AuthContext,
        family_id: UUID,
        *,
        name: str | None = None,
        currency_code: str | None = None,
    ) -> Family:
        self._require_admin(db, actor.user_id, family_id)
        family = db.get(Family, family_id)
        if family is None:
            raise ResourceNotFoundError("Family not found")
        if name is not None:
            family.name = name
        if currency_code is not None:
            family.currency_code = currency_code
        db.flush()
        return family

    def get_family(self, db: Session, actor: AuthContext, family_id: UUID) -> dict:
        self._require_membership(db, actor.user_id, family_id)
        family = db.get(Family, family_id)
        if family is None:
            raise ResourceNotFoundError("Family not found")
        member_rows = db.execute(
            select(FamilyMember, User)
            .join(User, User.id == FamilyMember.user_id)
            .where(FamilyMember.family_id == family_id)
        ).all()
        members = [
            {"user_id": user.id, "name": user.name, "role": mem.role}
            for mem, user in member_rows
        ]
        return {
            "id": family.id,
            "name": family.name,
            "is_personal": family.is_personal,
            "currency_code": family.currency_code,
            "created_at": family.created_at,
            "members": members,
        }

    def add_member(
        self,
        db: Session,
        actor: AuthContext,
        family_id: UUID,
        *,
        email: str,
        role: str = "member",
    ) -> FamilyMember:
        self._require_admin(db, actor.user_id, family_id)
        target = db.scalar(select(User).where(User.email == email.lower()))
        if target is None:
            raise ResourceNotFoundError("No user with that email")
        existing = db.scalar(
            select(FamilyMember).where(
                FamilyMember.family_id == family_id,
                FamilyMember.user_id == target.id,
            )
        )
        if existing is not None:
            raise ConflictError("User is already a member of this family")

        membership = FamilyMember(family_id=family_id, user_id=target.id, role=role)
        db.add(membership)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError("Membership conflict") from exc
        return membership

    def remove_member(
        self, db: Session, actor: AuthContext, family_id: UUID, target_user_id: UUID
    ) -> None:
        self._require_admin(db, actor.user_id, family_id)
        family = db.get(Family, family_id)
        if family is None:
            raise ResourceNotFoundError("Family not found")
        if family.is_personal:
            raise ConflictError("Cannot remove members from a personal family")

        membership = db.scalar(
            select(FamilyMember).where(
                FamilyMember.family_id == family_id,
                FamilyMember.user_id == target_user_id,
            )
        )
        if membership is None:
            raise ResourceNotFoundError("Membership not found")

        if membership.role == "admin" and self._count_admins(db, family_id) <= 1:
            raise ConflictError("Cannot remove the last admin")

        db.delete(membership)

        # Reset default_family_id of the removed user if it pointed here.
        removed_user = db.get(User, target_user_id)
        if removed_user is not None and removed_user.default_family_id == family_id:
            personal = db.scalar(
                select(Family)
                .join(FamilyMember, FamilyMember.family_id == Family.id)
                .where(
                    FamilyMember.user_id == target_user_id,
                    Family.is_personal.is_(True),
                )
            )
            removed_user.default_family_id = personal.id if personal is not None else None
        db.flush()

    def update_member_role(
        self,
        db: Session,
        actor: AuthContext,
        family_id: UUID,
        target_user_id: UUID,
        *,
        role: str,
    ) -> FamilyMember:
        self._require_admin(db, actor.user_id, family_id)
        membership = db.scalar(
            select(FamilyMember).where(
                FamilyMember.family_id == family_id,
                FamilyMember.user_id == target_user_id,
            )
        )
        if membership is None:
            raise ResourceNotFoundError("Membership not found")

        if (
            membership.role == "admin"
            and role == "member"
            and self._count_admins(db, family_id) <= 1
        ):
            raise ConflictError("Cannot demote the last admin")

        membership.role = role
        db.flush()
        return membership

    # ----- instance administration -----

    def mint_invite(
        self,
        db: Session,
        actor: AuthContext,
        *,
        bound_email: str | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[Invite, str]:
        """Mint a single-use registration invite.

        Returns the persisted row plus the cleartext token, which the
        caller must surface to the operator exactly once. Only the SHA-256
        hash is stored.
        """
        actor.require_instance_admin()

        if expires_at is not None:
            # Reject backdated expiry — pydantic already enforces datetime
            # shape; this guards against pasted-in stale values.
            if expires_at <= datetime.now(UTC):
                raise ValidationFailedError(
                    "expires_at must be in the future",
                    {"field": "expires_at"},
                )

        cleartext, digest = generate_invite_token()
        invite = Invite(
            id=uuid7(),
            token_hash=digest,
            created_by=actor.user_id,
            bound_email=bound_email.lower() if bound_email else None,
            expires_at=expires_at,
        )
        db.add(invite)
        db.flush()
        return invite, cleartext

    def list_invites(
        self,
        db: Session,
        actor: AuthContext,
        *,
        status_filter: str | None = None,
    ) -> list[Invite]:
        """Return all invites visible to instance admins.

        ``status_filter`` accepts ``"unconsumed"``, ``"consumed"``, or
        ``"expired"``. Anything else (including ``None``) returns every row.
        Cleartext tokens are never returned — the caller serializes the
        metadata-only :class:`InviteRecord` shape.
        """
        actor.require_instance_admin()

        stmt = select(Invite).order_by(Invite.created_at.desc())
        if status_filter == "unconsumed":
            stmt = stmt.where(Invite.consumed_at.is_(None))
        elif status_filter == "consumed":
            stmt = stmt.where(Invite.consumed_at.is_not(None))
        elif status_filter == "expired":
            now = datetime.now(UTC)
            stmt = stmt.where(
                Invite.consumed_at.is_(None),
                Invite.expires_at.is_not(None),
                Invite.expires_at <= now,
            )
        return list(db.scalars(stmt).all())

    def revoke_invite(self, db: Session, actor: AuthContext, invite_id: UUID) -> None:
        """Hard-delete an unconsumed invite. Consumed rows are audit
        records and cannot be revoked.
        """
        actor.require_instance_admin()

        invite = db.get(Invite, invite_id)
        if invite is None:
            raise ResourceNotFoundError("Invite not found")
        if invite.consumed_at is not None:
            raise ConflictError("Cannot revoke an invite that has been consumed")
        db.delete(invite)
        db.flush()

    # ----- internals -----

    def _issue_tokens(
        self, db: Session, user_id: UUID, family_id: UUID, role: str
    ) -> tuple[str, str]:
        settings = get_settings()
        access = create_access_token(user_id, family_id, role)
        opaque, digest = generate_refresh_token()
        db.add(
            RefreshToken(
                id=uuid7(),
                user_id=user_id,
                token_hash=digest,
                expires_at=datetime.now(UTC)
                + timedelta(days=settings.refresh_token_ttl_days),
            )
        )
        db.flush()
        return access, opaque

    def _require_membership(self, db: Session, user_id: UUID, family_id: UUID) -> FamilyMember:
        membership = db.scalar(
            select(FamilyMember).where(
                FamilyMember.user_id == user_id, FamilyMember.family_id == family_id
            )
        )
        if membership is None:
            raise AuthorizationError("Not a member of the requested family")
        return membership

    def _require_admin(self, db: Session, user_id: UUID, family_id: UUID) -> FamilyMember:
        membership = self._require_membership(db, user_id, family_id)
        if membership.role != "admin":
            raise AuthorizationError("Admin role required")
        return membership

    def _count_admins(self, db: Session, family_id: UUID) -> int:
        from sqlalchemy import func

        return (
            db.scalar(
                select(func.count())
                .select_from(FamilyMember)
                .where(FamilyMember.family_id == family_id, FamilyMember.role == "admin")
            )
            or 0
        )
