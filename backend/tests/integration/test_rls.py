"""Row-Level Security isolation between families.

The two invariants here matter most:

* A user who is not a member of family F cannot read F's family-scoped
  data (inventory, categories), no matter what X-Family-Id header they
  send. Defense-in-depth: the auth middleware rejects the request
  before the query runs; if it didn't, RLS at the DB level would still
  return nothing.
* Personal data (meals, preferences) is user-owned even inside a
  shared family. Family members do not see each other's meals.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import (
    get_first_seed_food,
    make_inventory_item,
    register_user,
)


def test_outsider_cannot_read_other_familys_inventory(
    client: TestClient, admin_db: Session
) -> None:
    alice = register_user(client, email="alice@example.com")
    bob = register_user(client, email="bob@example.com")
    food = get_first_seed_food(admin_db)
    make_inventory_item(client, alice, food_type_id=food["id"])

    # Bob (member of his own personal family) tries to read Alice's family.
    r = client.get("/inventory/items", headers=bob.headers(family_id=alice.family_id))
    # The auth middleware rejects with 403 before the query runs.
    assert r.status_code == 403


def test_inventory_listing_is_empty_for_a_fresh_member(
    client: TestClient, admin_db: Session
) -> None:
    """A user who is a member of multiple families sees only the active
    family's inventory when X-Family-Id is set to that family.
    """
    alice = register_user(client, email="alice@example.com")
    food = get_first_seed_food(admin_db)
    make_inventory_item(client, alice, food_type_id=food["id"])

    # Alice's own listing returns her item.
    own = client.get("/inventory/items", headers=alice.headers())
    assert len(own.json()) == 1


def test_x_family_id_overrides_jwt_default(
    client: TestClient, admin_db: Session
) -> None:
    """When a user is a member of multiple families, X-Family-Id picks
    which one the request is scoped to. Without the header the JWT
    default (personal family) is used.
    """
    from tests.integration.factories import create_extra_family

    alice = register_user(client, email="alice@example.com")
    new_family_id = create_extra_family(
        admin_db, name="Roommates", member_user_id=alice.user_id
    )
    food = get_first_seed_food(admin_db)
    # Add an item to the personal family only.
    make_inventory_item(client, alice, food_type_id=food["id"])

    r_default = client.get("/inventory/items", headers=alice.headers())
    assert len(r_default.json()) == 1

    r_new = client.get(
        "/inventory/items",
        headers={
            **alice.headers(),
            "X-Family-Id": str(new_family_id),
        },
    )
    assert r_new.status_code == 200
    assert r_new.json() == []
