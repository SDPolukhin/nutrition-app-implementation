from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.components.user.schemas import (
    AddMemberRequest,
    CreateFamilyRequest,
    FamilyResponse,
    InviteListResponse,
    InviteRecord,
    LoginRequest,
    LogoutRequest,
    MembershipResponse,
    MintInviteRequest,
    MintInviteResponse,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    RegistrationModeResponse,
    TokenResponse,
    UpdateFamilyRequest,
    UpdateMemberRoleRequest,
    UpdateUserRequest,
    UserProfile,
)
from app.components.user.service import UserService
from app.config import get_settings
from app.database import get_db
from app.middleware.auth import get_current_auth_context, require_instance_admin
from app.shared.auth import AuthContext

router = APIRouter(tags=["user"])


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> TokenResponse:
    settings = get_settings()
    user, access, refresh = service.register(
        db,
        payload.email,
        payload.password,
        payload.name,
        invite_token=payload.invite_token,
    )
    return TokenResponse(
        user_id=user.id,
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_ttl_minutes * 60,
    )


@router.get("/auth/registration-mode", response_model=RegistrationModeResponse)
def registration_mode() -> RegistrationModeResponse:
    """Unauthenticated. Lets the frontend decide whether to render the
    registration form and whether to require an invite-token field.
    """
    return RegistrationModeResponse(mode=get_settings().registration_mode)


@router.post("/auth/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> TokenResponse:
    settings = get_settings()
    user, access, refresh = service.login(db, payload.email, payload.password)
    return TokenResponse(
        user_id=user.id,
        access_token=access,
        refresh_token=refresh,
        expires_in=settings.access_token_ttl_minutes * 60,
    )


@router.post("/auth/refresh", response_model=RefreshResponse)
def refresh(
    payload: RefreshRequest,
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> RefreshResponse:
    settings = get_settings()
    access, new_refresh = service.refresh(db, payload.refresh_token)
    return RefreshResponse(
        access_token=access,
        refresh_token=new_refresh,
        expires_in=settings.access_token_ttl_minutes * 60,
    )


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def logout(
    payload: LogoutRequest,
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> None:
    service.logout(db, payload.refresh_token)


@router.get("/users/me", response_model=UserProfile)
def get_me(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> UserProfile:
    return UserProfile(**service.get_profile(db, auth.user_id))


@router.patch("/users/me", response_model=UserProfile)
def update_me(
    payload: UpdateUserRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> UserProfile:
    updated = service.update_profile(
        db,
        auth.user_id,
        name=payload.name,
        default_family_id=payload.default_family_id,
        receipt_language=payload.receipt_language,
    )
    return UserProfile(**updated)


@router.post("/families", response_model=FamilyResponse, status_code=status.HTTP_201_CREATED)
def create_family(
    payload: CreateFamilyRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> FamilyResponse:
    family = service.create_family(
        db, auth, payload.name, currency_code=payload.currency_code
    )
    return FamilyResponse(
        id=family.id,
        name=family.name,
        is_personal=family.is_personal,
        currency_code=family.currency_code,
        created_at=family.created_at,
    )


@router.get("/families/{family_id}", response_model=FamilyResponse)
def get_family(
    family_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> FamilyResponse:
    fam = service.get_family(db, auth, family_id)
    return FamilyResponse(**fam)


@router.patch("/families/{family_id}", response_model=FamilyResponse)
def update_family(
    family_id: UUID,
    payload: UpdateFamilyRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> FamilyResponse:
    service.update_family(
        db, auth, family_id, name=payload.name, currency_code=payload.currency_code
    )
    return FamilyResponse(**service.get_family(db, auth, family_id))


@router.post(
    "/families/{family_id}/members",
    response_model=MembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    family_id: UUID,
    payload: AddMemberRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> MembershipResponse:
    membership = service.add_member(
        db, auth, family_id, email=payload.email, role=payload.role
    )
    return MembershipResponse(
        family_id=membership.family_id, user_id=membership.user_id, role=membership.role
    )


@router.delete(
    "/families/{family_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def remove_member(
    family_id: UUID,
    user_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> None:
    service.remove_member(db, auth, family_id, user_id)


@router.patch("/families/{family_id}/members/{user_id}", response_model=MembershipResponse)
def update_member_role(
    family_id: UUID,
    user_id: UUID,
    payload: UpdateMemberRoleRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> MembershipResponse:
    membership = service.update_member_role(
        db, auth, family_id, user_id, role=payload.role
    )
    return MembershipResponse(
        family_id=membership.family_id, user_id=membership.user_id, role=membership.role
    )


# ----- Instance administration -----
# Endpoints below require users.is_instance_admin via require_instance_admin.
# X-Family-Id and the family role are ignored for authorization on this surface.
# See components/user/component.md (Operator-Only HTTP Endpoints in Other Components).


@router.post(
    "/admin/invites",
    response_model=MintInviteResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["admin"],
)
def mint_invite(
    payload: MintInviteRequest,
    auth: AuthContext = Depends(require_instance_admin),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> MintInviteResponse:
    invite, cleartext = service.mint_invite(
        db,
        auth,
        bound_email=payload.bound_email,
        expires_at=payload.expires_at,
    )
    return MintInviteResponse(
        id=invite.id,
        token=cleartext,
        bound_email=invite.bound_email,
        expires_at=invite.expires_at,
        created_by=invite.created_by,
        created_at=invite.created_at,
    )


@router.get("/admin/invites", response_model=InviteListResponse, tags=["admin"])
def list_invites(
    status_filter: str | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(require_instance_admin),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> InviteListResponse:
    invites = service.list_invites(db, auth, status_filter=status_filter)
    return InviteListResponse(
        invites=[
            InviteRecord(
                id=inv.id,
                bound_email=inv.bound_email,
                expires_at=inv.expires_at,
                consumed_at=inv.consumed_at,
                consumed_by=inv.consumed_by,
                created_by=inv.created_by,
                created_at=inv.created_at,
            )
            for inv in invites
        ]
    )


@router.delete(
    "/admin/invites/{invite_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    tags=["admin"],
)
def revoke_invite(
    invite_id: UUID,
    auth: AuthContext = Depends(require_instance_admin),
    db: Session = Depends(get_db),
    service: UserService = Depends(UserService),
) -> None:
    service.revoke_invite(db, auth, invite_id)
