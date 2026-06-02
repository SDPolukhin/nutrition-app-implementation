"""Nutrition: goal setting, meal logging, and daily intake roll-up.

Verifies that a meal logged against an inventory item is reflected in
the daily-intake aggregator, exercising the join between
``inventory.food_items``, ``food_db.food_types``, and
``nutrition.meal_items``.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import (
    get_first_seed_food,
    make_inventory_item,
    register_user,
)


def _seeded_food_with_macros(client, headers):
    """Create a known-macros custom food so daily-intake assertions
    can be exact rather than depending on the seed catalog's values.
    """
    r = client.post(
        "/foods",
        json={
            "name": "Lab Bar",
            "protein_per_100g": 20,
            "carbs_per_100g": 50,
            "fat_per_100g": 10,
            "calories_per_100g": 400,
        },
        headers=headers,
    )
    r.raise_for_status()
    return r.json()


def test_set_and_get_goal(client: TestClient) -> None:
    user = register_user(client)
    body = {
        "protein_target": 100,
        "carbs_target": 200,
        "fat_target": 60,
        "calories_target": 2000,
    }
    r = client.post("/goals", json=body, headers=user.headers())
    assert r.status_code == 201
    g = r.json()
    assert g["protein_target"] == 100

    fetched = client.get("/goals", headers=user.headers())
    assert fetched.status_code == 200
    assert fetched.json()["calories_target"] == 2000


def test_log_meal_updates_daily_intake(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client)
    food = _seeded_food_with_macros(client, user.headers())
    # 1000 g acquired so we can consume 100 g and have meaningful math.
    item_id = make_inventory_item(
        client,
        user,
        food_type_id=food["id"],
        quantity=1000,
        unit="grams",
    )

    occurred = datetime(2026, 4, 1, 12, 30, tzinfo=timezone.utc).isoformat()
    log = client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {
                    "food_item_id": str(item_id),
                    "quantity_consumed": 100,
                    "unit": "grams",
                }
            ],
        },
        headers=user.headers(),
    )
    assert log.status_code == 201, log.text

    intake = client.get(
        "/intake/daily?date=2026-04-01", headers=user.headers()
    ).json()
    # 100 g of (20/50/10 per 100 g) → 20 g protein, 50 g carbs, 10 g fat.
    assert intake["total_protein"] == 20
    assert intake["total_carbs"] == 50
    assert intake["total_fat"] == 10
    assert intake["meal_count"] == 1


def test_delete_meal_removes_it_from_daily_intake(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client)
    food = _seeded_food_with_macros(client, user.headers())
    item_id = make_inventory_item(
        client, user, food_type_id=food["id"], quantity=500, unit="grams"
    )
    occurred = datetime(2026, 4, 2, 8, 0, tzinfo=timezone.utc).isoformat()
    log = client.post(
        "/meals",
        json={
            "meal_type": "breakfast",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": str(item_id), "quantity_consumed": 50, "unit": "grams"}
            ],
        },
        headers=user.headers(),
    )
    meal_id = log.json()["id"]

    client.delete(f"/meals/{meal_id}", headers=user.headers())
    intake = client.get("/intake/daily?date=2026-04-02", headers=user.headers()).json()
    assert intake["meal_count"] == 0
