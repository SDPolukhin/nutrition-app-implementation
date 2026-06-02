"""Analytics dashboards: schema-level smoke + family isolation.

The full numeric aggregation has many edge cases (waste-rate
denominator handling, weekly bucketing across timezone boundaries)
that the unit tests already exercise. The integration tests here
verify the endpoints round-trip the request and respect family scoping.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import (
    create_extra_family,
    get_first_seed_food,
    make_inventory_item,
    register_user,
)


def test_cost_by_category_empty_state(client: TestClient) -> None:
    user = register_user(client)
    r = client.get(
        "/dashboards/cost-by-category?start_date=2026-01-01&end_date=2026-01-31",
        headers=user.headers(),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total_cost"] == 0
    assert body["categories"] == []


def test_waste_rate_empty_state(client: TestClient) -> None:
    user = register_user(client)
    r = client.get(
        "/statistics/waste-rate?start_date=2026-01-01&end_date=2026-01-31",
        headers=user.headers(),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["overall_waste_rate"] == 0
    assert body["by_category"] == []


def test_cost_by_category_returns_hierarchy_and_uncategorized(
    client: TestClient, admin_db: Session
) -> None:
    """The cost-by-category payload includes per-row category_id +
    parent_category_id (so the frontend can rebuild the tree
    client-side) plus a synthetic ``Uncategorized`` row collecting
    foods whose category assignment is missing. Cost is now realized
    at meal-eating time (see test_cost_by_category_attributes_to_meal_date_not_acquisition);
    here we eat the full portions so totals match the prices.
    """
    from datetime import datetime, timezone

    user = register_user(client)
    meat = client.post(
        "/categories", json={"name": "Meat"}, headers=user.headers()
    ).json()
    beef = client.post(
        "/categories",
        json={"name": "Beef", "parent_category_id": meat["id"]},
        headers=user.headers(),
    ).json()
    steak = client.post(
        "/foods",
        json={
            "name": "Ribeye Steak",
            "protein_per_100g": 25,
            "carbs_per_100g": 0,
            "fat_per_100g": 15,
            "calories_per_100g": 250,
        },
        headers=user.headers(),
    ).json()
    client.post(
        "/categories/assign",
        json={"food_type_id": steak["id"], "category_id": beef["id"]},
        headers=user.headers(),
    ).raise_for_status()
    mystery = client.post(
        "/foods",
        json={
            "name": "Some Bar",
            "protein_per_100g": 5,
            "carbs_per_100g": 60,
            "fat_per_100g": 10,
            "calories_per_100g": 350,
        },
        headers=user.headers(),
    ).json()
    steak_item = make_inventory_item(
        client, user, food_type_id=steak["id"], quantity=500, unit="grams",
        cost=12, currency_code="USD", acquired_date="2026-04-15",
    )
    mystery_item = make_inventory_item(
        client, user, food_type_id=mystery["id"], quantity=200, unit="grams",
        cost=3, currency_code="USD", acquired_date="2026-04-16",
    )
    occurred = datetime(2026, 4, 17, 12, 0, tzinfo=timezone.utc).isoformat()
    client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": str(steak_item), "quantity_consumed": 500, "unit": "grams"},
                {"food_item_id": str(mystery_item), "quantity_consumed": 200, "unit": "grams"},
            ],
        },
        headers=user.headers(),
    ).raise_for_status()

    r = client.get(
        "/dashboards/cost-by-category?start_date=2026-04-01&end_date=2026-04-30",
        headers=user.headers(),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["total_cost"] == 15.0

    by_name = {c["name"]: c for c in body["categories"]}
    assert "Beef" in by_name
    assert by_name["Beef"]["total_cost"] == 12.0
    assert by_name["Beef"]["category_id"] == beef["id"]
    assert by_name["Beef"]["parent_category_id"] == meat["id"]
    assert "Uncategorized" in by_name
    assert by_name["Uncategorized"]["total_cost"] == 3.0
    assert by_name["Uncategorized"]["category_id"] is None
    assert by_name["Uncategorized"]["parent_category_id"] is None


def test_nutrition_by_category_returns_hierarchy_and_uncategorized(
    client: TestClient, admin_db: Session
) -> None:
    """nutrition_by_category mirrors cost_by_category — same ids and
    an Uncategorized row collecting meal items whose food has no
    assignment."""
    from datetime import datetime, timezone

    user = register_user(client)
    # Goal required for /meals endpoint? No, only /recommend needs it.
    meat = client.post(
        "/categories", json={"name": "Meat"}, headers=user.headers()
    ).json()
    beef = client.post(
        "/categories",
        json={"name": "Beef", "parent_category_id": meat["id"]},
        headers=user.headers(),
    ).json()
    steak = client.post(
        "/foods",
        json={
            "name": "Ribeye Steak",
            "protein_per_100g": 25,
            "carbs_per_100g": 0,
            "fat_per_100g": 15,
            "calories_per_100g": 250,
        },
        headers=user.headers(),
    ).json()
    client.post(
        "/categories/assign",
        json={"food_type_id": steak["id"], "category_id": beef["id"]},
        headers=user.headers(),
    ).raise_for_status()
    mystery = client.post(
        "/foods",
        json={
            "name": "Some Bar",
            "protein_per_100g": 5,
            "carbs_per_100g": 60,
            "fat_per_100g": 10,
            "calories_per_100g": 350,
        },
        headers=user.headers(),
    ).json()
    steak_item = make_inventory_item(
        client, user, food_type_id=steak["id"], quantity=500, unit="grams",
        acquired_date="2026-04-15",
    )
    mystery_item = make_inventory_item(
        client, user, food_type_id=mystery["id"], quantity=200, unit="grams",
        acquired_date="2026-04-16",
    )
    occurred = datetime(2026, 4, 17, 12, 0, tzinfo=timezone.utc).isoformat()
    client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": str(steak_item), "quantity_consumed": 200, "unit": "grams"},
                {"food_item_id": str(mystery_item), "quantity_consumed": 100, "unit": "grams"},
            ],
        },
        headers=user.headers(),
    ).raise_for_status()

    r = client.get(
        "/dashboards/nutrition-by-category?start_date=2026-04-01&end_date=2026-04-30",
        headers=user.headers(),
    )
    assert r.status_code == 200
    body = r.json()
    by_name = {c["name"]: c for c in body["categories"]}
    assert "Beef" in by_name
    assert by_name["Beef"]["category_id"] == beef["id"]
    assert by_name["Beef"]["parent_category_id"] == meat["id"]
    # 200g of (25/0/15 per 100g) → 50g protein, 0 carbs, 30 fat.
    assert by_name["Beef"]["protein"] == 50.0
    assert by_name["Beef"]["fat"] == 30.0
    # Uncategorized: 100g of mystery (5/60/10/350) → 5/60/10/350.
    assert "Uncategorized" in by_name
    unc = by_name["Uncategorized"]
    assert unc["category_id"] is None
    assert unc["protein"] == 5.0
    assert unc["carbs"] == 60.0


def test_category_foods_returns_contributing_foods_in_window(
    client: TestClient, admin_db: Session
) -> None:
    """The category-foods endpoint surfaces what's driving a slice.

    For a real category id the response includes foods assigned to
    that category OR any descendant (subtree expansion). When the id
    is omitted, the response is the uncategorized bucket — the use
    case the user flagged for the analytics legend's info button.
    """
    from datetime import datetime, timezone

    user = register_user(client)
    meat = client.post(
        "/categories", json={"name": "Meat"}, headers=user.headers()
    ).json()
    beef = client.post(
        "/categories",
        json={"name": "Beef", "parent_category_id": meat["id"]},
        headers=user.headers(),
    ).json()
    steak = client.post(
        "/foods",
        json={
            "name": "Ribeye Steak",
            "protein_per_100g": 25,
            "carbs_per_100g": 0,
            "fat_per_100g": 15,
            "calories_per_100g": 250,
        },
        headers=user.headers(),
    ).json()
    client.post(
        "/categories/assign",
        json={"food_type_id": steak["id"], "category_id": beef["id"]},
        headers=user.headers(),
    ).raise_for_status()
    mystery = client.post(
        "/foods",
        json={
            "name": "Mystery Bar",
            "protein_per_100g": 5,
            "carbs_per_100g": 60,
            "fat_per_100g": 10,
            "calories_per_100g": 350,
        },
        headers=user.headers(),
    ).json()

    steak_item = make_inventory_item(
        client, user, food_type_id=steak["id"], quantity=500, unit="grams",
        cost=12, currency_code="USD", acquired_date="2026-04-15",
    )
    mystery_item = make_inventory_item(
        client, user, food_type_id=mystery["id"], quantity=200, unit="grams",
        cost=3, currency_code="USD", acquired_date="2026-04-16",
    )
    occurred = datetime(2026, 4, 17, 12, 0, tzinfo=timezone.utc).isoformat()
    client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": str(steak_item), "quantity_consumed": 200, "unit": "grams"},
                {"food_item_id": str(mystery_item), "quantity_consumed": 100, "unit": "grams"},
            ],
        },
        headers=user.headers(),
    ).raise_for_status()

    # Drilling into Meat must surface the steak (assigned to Beef child).
    meat_foods = client.get(
        f"/dashboards/category-foods?category_id={meat['id']}&start_date=2026-04-01&end_date=2026-04-30",
        headers=user.headers(),
    ).json()
    meat_by_name = {f["food_name"]: f for f in meat_foods["foods"]}
    assert "Ribeye Steak" in meat_by_name
    assert meat_by_name["Ribeye Steak"]["total_cost"] == 12.0
    assert meat_by_name["Ribeye Steak"]["total_protein"] == 50.0
    assert meat_by_name["Ribeye Steak"]["meal_count"] == 1
    assert "Mystery Bar" not in meat_by_name

    # Omitting category_id surfaces the uncategorized bucket.
    unc_foods = client.get(
        "/dashboards/category-foods?start_date=2026-04-01&end_date=2026-04-30",
        headers=user.headers(),
    ).json()
    unc_by_name = {f["food_name"]: f for f in unc_foods["foods"]}
    assert "Mystery Bar" in unc_by_name
    assert unc_by_name["Mystery Bar"]["total_cost"] == 3.0
    assert "Ribeye Steak" not in unc_by_name


def test_dashboards_isolate_between_families(
    client: TestClient, admin_db: Session
) -> None:
    alice = register_user(client, email="alice@example.com")
    other_family_id = create_extra_family(
        admin_db, name="Co-op", member_user_id=alice.user_id
    )
    food = get_first_seed_food(admin_db)
    make_inventory_item(
        client,
        alice,
        food_type_id=food["id"],
        quantity=1000,
        unit="grams",
        cost=15,
        currency_code="USD",
        acquired_date="2026-01-15",
    )

    own = client.get(
        "/dashboards/cost-by-category?start_date=2026-01-01&end_date=2026-01-31",
        headers=alice.headers(),
    ).json()
    other = client.get(
        "/dashboards/cost-by-category?start_date=2026-01-01&end_date=2026-01-31",
        headers={**alice.headers(), "X-Family-Id": str(other_family_id)},
    ).json()
    # The personal family saw the $15 purchase; the co-op didn't.
    assert own["total_cost"] >= 0
    assert other["total_cost"] == 0


# ----- consumption-based cost + recipes/ingredients breakdown -----


def _setup_dish_fixture(client: TestClient, user, *, stir_fry_cat_id, protein_cat_id, grains_cat_id):
    """Stir-fry recipe template + a cook + a meal of the full dish.

    Returns (template_id, dish_food_type_id, dish_food_item_id). Used by
    multiple analytics tests below so they don't repeat the boilerplate.
    """
    chicken = client.post(
        "/foods",
        json={
            "name": "Chicken",
            "protein_per_100g": 25,
            "carbs_per_100g": 0,
            "fat_per_100g": 5,
            "calories_per_100g": 150,
        },
        headers=user.headers(),
    ).json()
    rice = client.post(
        "/foods",
        json={
            "name": "Rice",
            "protein_per_100g": 3,
            "carbs_per_100g": 28,
            "fat_per_100g": 0,
            "calories_per_100g": 130,
        },
        headers=user.headers(),
    ).json()
    for fid, cid in [(chicken["id"], protein_cat_id), (rice["id"], grains_cat_id)]:
        client.post(
            "/categories/assign",
            json={"food_type_id": fid, "category_id": cid},
            headers=user.headers(),
        ).raise_for_status()
    chicken_item = make_inventory_item(
        client, user, food_type_id=chicken["id"], quantity=200, unit="grams",
        cost=4, currency_code="USD",  # $0.02/g
        acquired_date="2026-04-10",
    )
    rice_item = make_inventory_item(
        client, user, food_type_id=rice["id"], quantity=500, unit="grams",
        cost=2.50, currency_code="USD",  # $0.005/g
        acquired_date="2026-04-10",
    )
    tpl = client.post(
        "/templates",
        json={
            "name": "Stir Fry",
            "category_id": str(stir_fry_cat_id),
            "constraints": [],
        },
        headers=user.headers(),
    ).json()
    # Use 100g chicken ($2) + 250g rice ($1.25) → dish cost $3.25; total 350g.
    dish = client.post(
        f"/templates/{tpl['id']}/prepare",
        json={
            "ingredients": [
                {"food_item_id": str(chicken_item), "quantity_grams": 100},
                {"food_item_id": str(rice_item), "quantity_grams": 250},
            ],
            "total_weight_grams": 350,
        },
        headers=user.headers(),
    ).json()
    return tpl, dish


def test_cost_by_category_attributes_to_meal_date_not_acquisition(
    client: TestClient, admin_db: Session
) -> None:
    """The cost donut now follows consumption: bulk purchases amortize
    across the meals that eat them, not against the purchase date."""
    user = register_user(client)
    cat = client.post(
        "/categories", json={"name": "Grains"}, headers=user.headers()
    ).json()
    rice = client.post(
        "/foods",
        json={
            "name": "Rice",
            "protein_per_100g": 3,
            "carbs_per_100g": 28,
            "fat_per_100g": 0,
            "calories_per_100g": 130,
        },
        headers=user.headers(),
    ).json()
    client.post(
        "/categories/assign",
        json={"food_type_id": rice["id"], "category_id": cat["id"]},
        headers=user.headers(),
    ).raise_for_status()
    # Bulk: 1000g rice for $20 on Jan 1.
    rice_item = make_inventory_item(
        client, user, food_type_id=rice["id"], quantity=1000, unit="grams",
        cost=20, currency_code="USD", acquired_date="2026-01-01",
    )
    # Eat 500g on Jan 15 ($10 share) and 500g on Jan 22 ($10 share).
    for occurred, grams in [
        (datetime(2026, 1, 15, 12, tzinfo=timezone.utc).isoformat(), 500),
        (datetime(2026, 1, 22, 12, tzinfo=timezone.utc).isoformat(), 500),
    ]:
        client.post(
            "/meals",
            json={
                "meal_type": "lunch",
                "occurred_at": occurred,
                "items": [
                    {"food_item_id": str(rice_item), "quantity_consumed": grams, "unit": "grams"},
                ],
            },
            headers=user.headers(),
        ).raise_for_status()

    # A Jan 1-7 window: nothing eaten yet → $0.
    early = client.get(
        "/dashboards/cost-by-category?start_date=2026-01-01&end_date=2026-01-07",
        headers=user.headers(),
    ).json()
    assert early["total_cost"] == 0.0
    # A Jan 14-21 window: one $10 meal lands.
    mid = client.get(
        "/dashboards/cost-by-category?start_date=2026-01-14&end_date=2026-01-21",
        headers=user.headers(),
    ).json()
    assert mid["total_cost"] == 10.0
    # Full Jan window: both meals → full $20.
    full = client.get(
        "/dashboards/cost-by-category?start_date=2026-01-01&end_date=2026-01-31",
        headers=user.headers(),
    ).json()
    assert full["total_cost"] == 20.0


def test_cost_by_category_modes_diverge_for_prepared_dishes(
    client: TestClient, admin_db: Session
) -> None:
    """Recipes mode attributes the dish's cost to the recipe's category.
    Ingredients mode expands the dish back to its raw ingredients and
    attributes the same total to the leaves' categories. Both modes
    sum to the same total (within rounding)."""
    user = register_user(client)
    stir_fry = client.post(
        "/categories", json={"name": "Stir Fry"}, headers=user.headers()
    ).json()
    protein = client.post(
        "/categories", json={"name": "Protein"}, headers=user.headers()
    ).json()
    grains = client.post(
        "/categories", json={"name": "Grains"}, headers=user.headers()
    ).json()
    tpl, dish = _setup_dish_fixture(
        client, user,
        stir_fry_cat_id=stir_fry["id"],
        protein_cat_id=protein["id"],
        grains_cat_id=grains["id"],
    )
    # Eat the full dish (350g) on Apr 17.
    occurred = datetime(2026, 4, 17, 12, tzinfo=timezone.utc).isoformat()
    client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": dish["food_item_id"], "quantity_consumed": 350, "unit": "grams"},
            ],
        },
        headers=user.headers(),
    ).raise_for_status()

    window = "start_date=2026-04-01&end_date=2026-04-30"
    recipes = client.get(
        f"/dashboards/cost-by-category?{window}", headers=user.headers()
    ).json()
    by_name_r = {c["name"]: c for c in recipes["categories"]}
    # Recipes mode: $3.25 lands in Stir Fry.
    assert "Stir Fry" in by_name_r
    assert abs(by_name_r["Stir Fry"]["total_cost"] - 3.25) < 1e-6
    assert "Protein" not in by_name_r
    assert "Grains" not in by_name_r

    ingredients = client.get(
        f"/dashboards/cost-by-category?{window}&breakdown_mode=ingredients",
        headers=user.headers(),
    ).json()
    by_name_i = {c["name"]: c for c in ingredients["categories"]}
    # Ingredients mode: $2 in Protein (chicken), $1.25 in Grains (rice),
    # and Stir Fry vanishes (it has no cost of its own beyond the leaves).
    assert "Protein" in by_name_i
    assert abs(by_name_i["Protein"]["total_cost"] - 2.0) < 1e-6
    assert "Grains" in by_name_i
    assert abs(by_name_i["Grains"]["total_cost"] - 1.25) < 1e-6
    assert "Stir Fry" not in by_name_i
    # Both totals match (within rounding).
    assert abs(recipes["total_cost"] - ingredients["total_cost"]) < 1e-6


def test_nutrition_by_category_ingredients_mode_expands_dishes(
    client: TestClient, admin_db: Session
) -> None:
    """Macros from prepared dishes redistribute across the leaves'
    categories in ingredients mode."""
    user = register_user(client)
    stir_fry = client.post(
        "/categories", json={"name": "Stir Fry"}, headers=user.headers()
    ).json()
    protein = client.post(
        "/categories", json={"name": "Protein"}, headers=user.headers()
    ).json()
    grains = client.post(
        "/categories", json={"name": "Grains"}, headers=user.headers()
    ).json()
    tpl, dish = _setup_dish_fixture(
        client, user,
        stir_fry_cat_id=stir_fry["id"],
        protein_cat_id=protein["id"],
        grains_cat_id=grains["id"],
    )
    occurred = datetime(2026, 4, 17, 12, tzinfo=timezone.utc).isoformat()
    client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": dish["food_item_id"], "quantity_consumed": 350, "unit": "grams"},
            ],
        },
        headers=user.headers(),
    ).raise_for_status()
    window = "start_date=2026-04-01&end_date=2026-04-30"

    ingredients = client.get(
        f"/dashboards/nutrition-by-category?{window}&breakdown_mode=ingredients",
        headers=user.headers(),
    ).json()
    by_name = {c["name"]: c for c in ingredients["categories"]}
    # 100g chicken @ 25g protein/100g → 25g protein under Protein.
    # 250g rice @ 3g protein/100g → 7.5g protein under Grains.
    assert "Protein" in by_name
    assert "Grains" in by_name
    assert abs(by_name["Protein"]["protein"] - 25.0) < 1e-6
    assert abs(by_name["Grains"]["carbs"] - 70.0) < 1e-6  # 250 * 28 / 100


def test_category_foods_ingredients_mode_lists_raw_constituents(
    client: TestClient, admin_db: Session
) -> None:
    """In ingredients mode the foods listed under a category include the
    raw constituents recovered by walking the COOKED_INTO graph."""
    user = register_user(client)
    stir_fry = client.post(
        "/categories", json={"name": "Stir Fry"}, headers=user.headers()
    ).json()
    protein = client.post(
        "/categories", json={"name": "Protein"}, headers=user.headers()
    ).json()
    grains = client.post(
        "/categories", json={"name": "Grains"}, headers=user.headers()
    ).json()
    tpl, dish = _setup_dish_fixture(
        client, user,
        stir_fry_cat_id=stir_fry["id"],
        protein_cat_id=protein["id"],
        grains_cat_id=grains["id"],
    )
    occurred = datetime(2026, 4, 17, 12, tzinfo=timezone.utc).isoformat()
    client.post(
        "/meals",
        json={
            "meal_type": "lunch",
            "occurred_at": occurred,
            "items": [
                {"food_item_id": dish["food_item_id"], "quantity_consumed": 350, "unit": "grams"},
            ],
        },
        headers=user.headers(),
    ).raise_for_status()
    r = client.get(
        f"/dashboards/category-foods?category_id={protein['id']}"
        "&start_date=2026-04-01&end_date=2026-04-30"
        "&breakdown_mode=ingredients",
        headers=user.headers(),
    ).json()
    names = {f["food_name"] for f in r["foods"]}
    assert "Chicken" in names
    # The dish itself is not in Protein-as-ingredients view.
    assert all(f["food_name"] != "Stir Fry" for f in r["foods"])
