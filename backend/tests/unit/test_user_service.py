"""Unit tests for pure logic in the User service.

DB-exercising tests are out of scope at this stage (the service speaks
SQLAlchemy sessions directly, and the project uses Postgres-specific
features like schemas and RLS that don't translate cleanly to an
in-memory stand-in). Once an integration harness exists, cover the
end-to-end flows there. For now, test only the pure parts here.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.components.user.schemas import (
    AddMemberRequest,
    CreateFamilyRequest,
    RegisterRequest,
    UpdateFamilyRequest,
    UpdateMemberRoleRequest,
    UpdateUserRequest,
)
from app.shared.auth import AuthContext
from app.shared.exceptions import AuthorizationError


def test_register_schema_accepts_valid_input() -> None:
    payload = RegisterRequest(
        email="alice@example.com", password="strongpassword-1", name="Alice"
    )
    assert payload.email == "alice@example.com"
    assert payload.name == "Alice"


def test_register_schema_rejects_short_password() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RegisterRequest(email="a@b.com", password="short", name="Alice")


def test_register_schema_rejects_invalid_email() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RegisterRequest(email="not-an-email", password="strongpassword-1", name="Alice")


def test_add_member_defaults_to_member_role() -> None:
    payload = AddMemberRequest(email="bob@example.com")
    assert payload.role == "member"


def test_add_member_rejects_unknown_role() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        AddMemberRequest(email="bob@example.com", role="owner")


def test_update_member_role_enforces_enum() -> None:
    from pydantic import ValidationError

    UpdateMemberRoleRequest(role="admin")
    UpdateMemberRoleRequest(role="member")
    with pytest.raises(ValidationError):
        UpdateMemberRoleRequest(role="superuser")


def test_auth_context_can_manage() -> None:
    uid = uuid4()
    fid = uuid4()
    admin = AuthContext(user_id=uid, family_id=fid, role="admin", user_family_ids=(fid,))
    member = AuthContext(user_id=uid, family_id=fid, role="member", user_family_ids=(fid,))
    assert admin.can_manage() is True
    assert member.can_manage() is False


def test_auth_context_require_management_enforces_admin() -> None:
    uid = uuid4()
    fid = uuid4()
    member = AuthContext(user_id=uid, family_id=fid, role="member", user_family_ids=(fid,))
    with pytest.raises(AuthorizationError):
        member.require_management()


def test_auth_context_defaults_is_instance_admin_to_false() -> None:
    """Existing call sites that don't pass is_instance_admin must keep
    working — and must default to the safe (non-admin) value.
    """
    uid = uuid4()
    fid = uuid4()
    ctx = AuthContext(user_id=uid, family_id=fid, role="admin", user_family_ids=(fid,))
    assert ctx.is_instance_admin is False


def test_auth_context_require_instance_admin_rejects_regular_user() -> None:
    uid = uuid4()
    fid = uuid4()
    # Even a family admin without the instance-admin flag must not pass.
    ctx = AuthContext(
        user_id=uid, family_id=fid, role="admin", user_family_ids=(fid,),
        is_instance_admin=False,
    )
    with pytest.raises(AuthorizationError):
        ctx.require_instance_admin()


def test_auth_context_require_instance_admin_passes_for_flagged_user() -> None:
    uid = uuid4()
    fid = uuid4()
    ctx = AuthContext(
        user_id=uid, family_id=fid, role="member", user_family_ids=(fid,),
        is_instance_admin=True,
    )
    ctx.require_instance_admin()  # should not raise


def test_register_request_accepts_invite_token() -> None:
    payload = RegisterRequest(
        email="alice@example.com",
        password="strongpassword-1",
        name="Alice",
        invite_token="abc123",
    )
    assert payload.invite_token == "abc123"


def test_register_request_invite_token_is_optional() -> None:
    payload = RegisterRequest(
        email="alice@example.com", password="strongpassword-1", name="Alice"
    )
    assert payload.invite_token is None


def test_update_user_request_accepts_valid_receipt_language() -> None:
    payload = UpdateUserRequest(receipt_language="eng+rus")
    assert payload.receipt_language == "eng+rus"


def test_update_user_request_rejects_malformed_receipt_language() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        UpdateUserRequest(receipt_language="EN-US")


def test_update_user_request_omitted_receipt_language_stays_none() -> None:
    payload = UpdateUserRequest(name="Alice")
    assert payload.receipt_language is None


def test_create_family_request_accepts_optional_currency_code() -> None:
    payload = CreateFamilyRequest(name="Smiths", currency_code="EUR")
    assert payload.currency_code == "EUR"
    payload_no_currency = CreateFamilyRequest(name="Smiths")
    assert payload_no_currency.currency_code is None


def test_create_family_request_rejects_malformed_currency_code() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        CreateFamilyRequest(name="Smiths", currency_code="usd")  # lowercase
    with pytest.raises(ValidationError):
        CreateFamilyRequest(name="Smiths", currency_code="USDT")  # 4 chars


def test_update_family_request_accepts_partial_payload() -> None:
    UpdateFamilyRequest(name="Renamed")
    UpdateFamilyRequest(currency_code="GBP")
    UpdateFamilyRequest()  # all-omitted is valid


def test_update_family_request_rejects_malformed_currency_code() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        UpdateFamilyRequest(currency_code="us-dollar")
