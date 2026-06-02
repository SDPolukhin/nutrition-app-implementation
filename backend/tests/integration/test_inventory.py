"""Inventory CRUD + event recording.

Covers the add/list/get/record-event/delete loop. Records that a
CONSUMED event decrements the remaining_quantity view — the property
the Nutrition log relies on when computing daily intake.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import (
    get_first_seed_food,
    make_inventory_item,
    register_user,
)


def test_add_then_list_returns_the_new_item(client: TestClient, admin_db: Session) -> None:
    user = register_user(client)
    food = get_first_seed_food(admin_db)
    item_id = make_inventory_item(
        client, user, food_type_id=food["id"], quantity=500, unit="grams"
    )

    r = client.get("/inventory/items", headers=user.headers())
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 1
    assert rows[0]["food_item_id"] == str(item_id)
    assert rows[0]["remaining_quantity"] == 500


def test_consume_event_decrements_remaining(client: TestClient, admin_db: Session) -> None:
    user = register_user(client)
    food = get_first_seed_food(admin_db)
    item_id = make_inventory_item(
        client, user, food_type_id=food["id"], quantity=1000, unit="grams"
    )

    r = client.post(
        "/inventory/events",
        json={
            "food_item_id": str(item_id),
            "event_type": "CONSUMED",
            "quantity_affected": 300,
        },
        headers=user.headers(),
    )
    assert r.status_code == 201

    listing = client.get("/inventory/items", headers=user.headers()).json()
    assert listing[0]["remaining_quantity"] == 700


def test_dispose_event_recorded_in_history(client: TestClient, admin_db: Session) -> None:
    user = register_user(client)
    food = get_first_seed_food(admin_db)
    item_id = make_inventory_item(
        client, user, food_type_id=food["id"], quantity=200, unit="grams"
    )

    client.post(
        "/inventory/events",
        json={"food_item_id": str(item_id), "event_type": "DISPOSED", "quantity_affected": 50},
        headers=user.headers(),
    )

    history = client.get(
        f"/inventory/items/{item_id}/history", headers=user.headers()
    ).json()
    types = [e["event_type"] for e in history]
    assert "DISPOSED" in types


def test_delete_item_removes_it_from_listing(client: TestClient, admin_db: Session) -> None:
    user = register_user(client)
    food = get_first_seed_food(admin_db)
    item_id = make_inventory_item(
        client, user, food_type_id=food["id"], quantity=100, unit="grams"
    )
    r = client.delete(f"/inventory/items/{item_id}", headers=user.headers())
    assert r.status_code == 204
    listing = client.get("/inventory/items", headers=user.headers()).json()
    assert listing == []
