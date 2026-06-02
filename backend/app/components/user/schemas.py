from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.shared.currency import CURRENCY_PATTERN
from app.shared.ocr_language import LANGUAGE_PATTERN


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=256)
    name: str = Field(min_length=1, max_length=100)
    # Required when REGISTRATION_MODE=invite, ignored in "open" mode, and
    # rejected outright in "closed" mode. See components/user/component.md.
    invite_token: str | None = Field(default=None, max_length=512)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    user_id: UUID
    access_token: str
    refresh_token: str
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int


class LogoutRequest(BaseModel):
    refresh_token: str


class FamilyMembership(BaseModel):
    family_id: UUID
    name: str
    role: str
    is_personal: bool


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    name: str
    default_family_id: UUID | None
    receipt_language: str
    is_instance_admin: bool
    families: list[FamilyMembership]
    created_at: datetime


class UpdateUserRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    default_family_id: UUID | None = None
    receipt_language: str | None = Field(default=None, pattern=LANGUAGE_PATTERN)


class CreateFamilyRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    currency_code: str | None = Field(default=None, pattern=CURRENCY_PATTERN)


class UpdateFamilyRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    currency_code: str | None = Field(default=None, pattern=CURRENCY_PATTERN)


class FamilyMemberOut(BaseModel):
    user_id: UUID
    name: str
    role: str


class FamilyResponse(BaseModel):
    id: UUID
    name: str
    is_personal: bool
    currency_code: str
    created_at: datetime
    members: list[FamilyMemberOut] | None = None


class AddMemberRequest(BaseModel):
    email: EmailStr
    role: str = Field(default="member", pattern="^(admin|member)$")


class UpdateMemberRoleRequest(BaseModel):
    role: str = Field(pattern="^(admin|member)$")


class MembershipResponse(BaseModel):
    family_id: UUID
    user_id: UUID
    role: str


# ----- Instance administration -----


class RegistrationModeResponse(BaseModel):
    mode: str  # "open" | "closed" | "invite"


class MintInviteRequest(BaseModel):
    bound_email: EmailStr | None = None
    expires_at: datetime | None = None


class MintInviteResponse(BaseModel):
    """Returned by POST /admin/invites. The cleartext `token` is exposed
    here exactly once — only the SHA-256 hash is persisted on the server.
    """

    id: UUID
    token: str
    bound_email: EmailStr | None
    expires_at: datetime | None
    created_by: UUID
    created_at: datetime


class InviteRecord(BaseModel):
    """Metadata-only invite view returned by GET /admin/invites; never
    discloses the cleartext token."""

    id: UUID
    bound_email: EmailStr | None
    expires_at: datetime | None
    consumed_at: datetime | None
    consumed_by: UUID | None
    created_by: UUID
    created_at: datetime


class InviteListResponse(BaseModel):
    invites: list[InviteRecord]
