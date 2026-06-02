"""HTTP-level helpers shared across the integration suite.

The goal is to keep individual tests focused on the invariant they
verify — auth, RLS, idempotency, etc. — rather than the boilerplate of
registering a user and stitching together the Authorization +
X-Family-Id headers each time.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session


@dataclass
class RegisteredUser:
    user_id: UUID
    family_id: UUID
    access_token: str
    refresh_token: str

    def headers(self, family_id: UUID | None = None) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "X-Family-Id": str(family_id or self.family_id),
        }


def register_user(
    client: TestClient,
    *,
    email: str = "alice@example.com",
    password: str = "correct horse battery staple",
    name: str = "Alice",
    invite_token: str | None = None,
) -> RegisteredUser:
    """POST /auth/register and return the resulting credentials.

    The /users/me round-trip is needed because the register response only
    carries ``user_id``, not ``default_family_id``.
    """
    body: dict[str, Any] = {"email": email, "password": password, "name": name}
    if invite_token is not None:
        body["invite_token"] = invite_token
    r = client.post("/auth/register", json=body)
    r.raise_for_status()
    payload = r.json()
    access = payload["access_token"]
    refresh = payload["refresh_token"]
    user_id = UUID(payload["user_id"])

    me = client.get("/users/me", headers={"Authorization": f"Bearer {access}"})
    me.raise_for_status()
    family_id = UUID(me.json()["default_family_id"])
    return RegisteredUser(
        user_id=user_id,
        family_id=family_id,
        access_token=access,
        refresh_token=refresh,
    )


def login_user(
    client: TestClient,
    *,
    email: str,
    password: str,
) -> tuple[str, str]:
    r = client.post("/auth/login", json={"email": email, "password": password})
    r.raise_for_status()
    payload = r.json()
    return payload["access_token"], payload["refresh_token"]


def promote_to_admin(admin_db: Session, email: str) -> None:
    """Flip ``users.users.is_instance_admin = true`` directly. Mirrors
    what ``python -m app.admin promote`` does but skips the TTY prompt.
    """
    from app.components.user.models import User

    admin_db.execute(
        update(User).where(User.email == email.lower()).values(is_instance_admin=True)
    )
    admin_db.commit()


def create_extra_family(
    admin_db: Session,
    *,
    name: str,
    member_user_id: UUID,
    member_role: str = "admin",
    currency_code: str = "USD",
) -> UUID:
    """Insert a new family with the given user as a member.

    Bypasses RLS by going through the admin connection. Useful for
    tests that need a second family without exercising the (currently
    broken) ``POST /families`` route, which lacks the
    ``set_rls_session_vars`` call ``bootstrap_user`` does.
    """
    from app.components.user.models import Family, FamilyMember
    from app.shared.uuid7 import uuid7

    family_id = uuid7()
    admin_db.add(
        Family(
            id=family_id,
            name=name,
            is_personal=False,
            currency_code=currency_code,
        )
    )
    admin_db.flush()
    admin_db.add(
        FamilyMember(family_id=family_id, user_id=member_user_id, role=member_role)
    )
    admin_db.commit()
    return family_id


def get_first_seed_food(admin_db: Session) -> dict:
    """Return a row from ``food_db.food_types`` seeded by ``reseed_at_startup``.
    Useful for tests that want any-real-food as a starting point.
    """
    from app.components.food_database.models import FoodType

    row = admin_db.scalar(
        select(FoodType).where(FoodType.source == "seed").order_by(FoodType.name).limit(1)
    )
    assert row is not None, "Seed catalog did not load; check reseed_at_startup"
    return {"id": row.id, "name": row.name}


def make_inventory_item(
    client: TestClient,
    user: RegisteredUser,
    *,
    food_type_id: UUID,
    quantity: float = 1000.0,
    unit: str = "grams",
    acquired_date: str = "2026-01-01",
    cost: float | None = None,
    currency_code: str | None = None,
    receipt_line_item: str | None = None,
) -> UUID:
    """POST /inventory/items with a single item and return its food_item_id."""
    payload = {
        "items": [
            {
                "food_type_id": str(food_type_id),
                "initial_quantity": quantity,
                "unit": unit,
                "acquired_date": acquired_date,
            }
        ]
    }
    item = payload["items"][0]
    if cost is not None:
        item["cost"] = cost
    if currency_code is not None:
        item["currency_code"] = currency_code
    if receipt_line_item is not None:
        item["receipt_line_item"] = receipt_line_item
    r = client.post("/inventory/items", json=payload, headers=user.headers())
    r.raise_for_status()
    rows = r.json()
    return UUID(rows[0]["id"])
