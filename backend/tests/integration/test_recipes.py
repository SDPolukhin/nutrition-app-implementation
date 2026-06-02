"""Recipe templates: create, validate, envelope.

The envelope endpoint depends on the category tree, the family's
inventory, and price data — assembling realistic fixtures for the
"vertex enumeration produces N rows" assertion is heavy. The tests
here stick to the structural invariants: the route returns 200 and
the response shape matches the schema.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import make_inventory_item, register_user


def _make_basic_template_with_category(client: TestClient, user, category_id):
    """Create a no-constraint template under the given category."""
    r = client.post(
        "/templates",
        json={"name": "Stir Fry", "category_id": str(category_id), "constraints": []},
        headers=user.headers(),
    )
    r.raise_for_status()
    return r.json()


def _make_food(client, user, name, **macros):
    return client.post(
        "/foods",
        json={
            "name": name,
            "protein_per_100g": macros.get("protein", 10),
            "carbs_per_100g": macros.get("carbs", 10),
            "fat_per_100g": macros.get("fat", 5),
            "calories_per_100g": macros.get("calories", 150),
        },
        headers=user.headers(),
    ).json()


def test_prepare_dish_allows_uncategorized_ingredients(
    client: TestClient, admin_db: Session
) -> None:
    """The previous "ingredient has no category assignment" hard error
    is gone — validation is advisory, and the user shouldn't be blocked
    from cooking because they haven't categorized every food yet.
    """
    user = register_user(client)
    chicken = _make_food(client, user, "Chicken")  # no category
    chicken_item = make_inventory_item(
        client, user, food_type_id=chicken["id"], quantity=200, unit="grams",
    )
    tpl = client.post(
        "/templates",
        json={"name": "Stir Fry", "constraints": []},
        headers=user.headers(),
    ).json()
    r = client.post(
        f"/templates/{tpl['id']}/prepare",
        json={
            "ingredients": [{"food_item_id": str(chicken_item), "quantity_grams": 200}],
            "total_weight_grams": 200,
        },
        headers=user.headers(),
    )
    assert r.status_code == 201, r.text


def test_validate_surfaces_uncategorized_ingredient_as_missing_constraint(
    client: TestClient, admin_db: Session
) -> None:
    """An uncategorized ingredient under a required-Meat template
    surfaces as a violation (missing required category), not a hard
    error — the user sees what's wrong and fixes it."""
    user = register_user(client)
    meat = client.post(
        "/categories", json={"name": "Meat"}, headers=user.headers()
    ).json()
    tpl = client.post(
        "/templates",
        json={
            "name": "Meaty",
            "constraints": [
                {
                    "category_id": meat["id"],
                    "min_fraction": 0.5,
                    "max_fraction": 1.0,
                    "is_required": True,
                },
            ],
        },
        headers=user.headers(),
    ).json()
    chicken = _make_food(client, user, "Chicken")  # not assigned to Meat
    chicken_item = make_inventory_item(
        client, user, food_type_id=chicken["id"], quantity=200, unit="grams",
    )
    r = client.post(
        f"/templates/{tpl['id']}/validate",
        json={"ingredients": [{"food_item_id": str(chicken_item), "quantity_grams": 200}]},
        headers=user.headers(),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["valid"] is False
    assert len(body["violations"]) == 1
    v = body["violations"][0]
    assert v["category_id"] == meat["id"]
    assert v["is_required_missing"] is True


def test_prepare_dish_auto_assigns_template_category(
    client: TestClient, admin_db: Session
) -> None:
    """A dish cooked from a categorized template inherits the category
    on its food_type, so the analytics donuts stop sending every prepared
    instance to Uncategorized.
    """
    user = register_user(client)
    # Two categories: one for the template (Stir Fry) and one for the
    # ingredient (Protein, needed because prepare_dish resolves each
    # ingredient's category for the constraint validator even with no
    # constraints defined).
    cat = client.post(
        "/categories", json={"name": "Stir Fry"}, headers=user.headers()
    ).json()
    protein = client.post(
        "/categories", json={"name": "Protein"}, headers=user.headers()
    ).json()
    tpl = _make_basic_template_with_category(client, user, cat["id"])
    chicken = _make_food(client, user, "Chicken", protein=25, carbs=0, fat=5, calories=150)
    client.post(
        "/categories/assign",
        json={"food_type_id": chicken["id"], "category_id": protein["id"]},
        headers=user.headers(),
    ).raise_for_status()
    chicken_item = make_inventory_item(
        client, user, food_type_id=chicken["id"], quantity=200, unit="grams",
        cost=4, currency_code="USD",
    )
    prep = client.post(
        f"/templates/{tpl['id']}/prepare",
        json={
            "ingredients": [{"food_item_id": str(chicken_item), "quantity_grams": 200}],
            "total_weight_grams": 200,
        },
        headers=user.headers(),
    )
    assert prep.status_code == 201, prep.text
    dish = prep.json()
    # The dish's food_type should now be in the Stir Fry category.
    assigned = client.get(
        f"/foods/{dish['food_type_id']}/category", headers=user.headers()
    ).json()
    assert assigned is not None
    assert assigned["id"] == cat["id"]


def test_update_template_category_backfills_existing_dishes(
    client: TestClient, admin_db: Session
) -> None:
    """When the user retroactively categorizes a template, the dishes
    previously cooked from it inherit the new category — no manual
    food-by-food re-categorization required.
    """
    user = register_user(client)
    cat = client.post(
        "/categories", json={"name": "Stir Fry"}, headers=user.headers()
    ).json()
    protein = client.post(
        "/categories", json={"name": "Protein"}, headers=user.headers()
    ).json()
    # Template starts uncategorized.
    tpl = client.post(
        "/templates",
        json={"name": "Stir Fry", "constraints": []},
        headers=user.headers(),
    ).json()
    chicken = _make_food(client, user, "Chicken", protein=25, carbs=0, fat=5, calories=150)
    client.post(
        "/categories/assign",
        json={"food_type_id": chicken["id"], "category_id": protein["id"]},
        headers=user.headers(),
    ).raise_for_status()
    chicken_item = make_inventory_item(
        client, user, food_type_id=chicken["id"], quantity=200, unit="grams",
        cost=4, currency_code="USD",
    )
    dish = client.post(
        f"/templates/{tpl['id']}/prepare",
        json={
            "ingredients": [{"food_item_id": str(chicken_item), "quantity_grams": 200}],
            "total_weight_grams": 200,
        },
        headers=user.headers(),
    ).json()
    # No category yet.
    pre = client.get(
        f"/foods/{dish['food_type_id']}/category", headers=user.headers()
    ).json()
    assert pre is None
    # User assigns a category to the template now.
    client.put(
        f"/templates/{tpl['id']}",
        json={"category_id": cat["id"]},
        headers=user.headers(),
    ).raise_for_status()
    # Dish's food_type inherits the assignment retroactively.
    post = client.get(
        f"/foods/{dish['food_type_id']}/category", headers=user.headers()
    ).json()
    assert post is not None
    assert post["id"] == cat["id"]


def test_prepare_dish_computes_cost_from_ingredient_cogs(
    client: TestClient, admin_db: Session
) -> None:
    """The new prepared-dish food_item carries a ``cost`` set to the sum
    of (per-ingredient cost share × consumed grams / initial grams).
    """
    user = register_user(client)
    protein = client.post(
        "/categories", json={"name": "Protein"}, headers=user.headers()
    ).json()
    grains = client.post(
        "/categories", json={"name": "Grains"}, headers=user.headers()
    ).json()
    chicken = _make_food(client, user, "Chicken")
    rice = _make_food(client, user, "Rice")
    for fid, cid in [(chicken["id"], protein["id"]), (rice["id"], grains["id"])]:
        client.post(
            "/categories/assign",
            json={"food_type_id": fid, "category_id": cid},
            headers=user.headers(),
        ).raise_for_status()
    chicken_item = make_inventory_item(
        client, user, food_type_id=chicken["id"], quantity=200, unit="grams",
        cost=4, currency_code="USD",  # $0.02/g
    )
    rice_item = make_inventory_item(
        client, user, food_type_id=rice["id"], quantity=500, unit="grams",
        cost=2.50, currency_code="USD",  # $0.005/g
    )
    tpl = client.post(
        "/templates",
        json={"name": "Stir Fry", "constraints": []},
        headers=user.headers(),
    ).json()
    # Use 100g chicken (0.02 * 100 = $2) + 250g rice (0.005 * 250 = $1.25) = $3.25.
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
    # Fetch the food_item; assert its cost matches.
    item = client.get(
        f"/inventory/items/{dish['food_item_id']}", headers=user.headers()
    ).json()
    assert abs(item["cost"] - 3.25) < 1e-6
    assert item["currency_code"] == "USD"


def test_create_template_with_constraints(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client)
    cat = client.post(
        "/categories", json={"name": "Proteins"}, headers=user.headers()
    ).json()
    r = client.post(
        "/templates",
        json={
            "name": "Stir Fry",
            "instructions": "Fry the protein, add veg.",
            "constraints": [
                {
                    "category_id": cat["id"],
                    "min_fraction": 0.2,
                    "max_fraction": 0.6,
                    "is_required": True,
                }
            ],
        },
        headers=user.headers(),
    )
    assert r.status_code == 201, r.text
    tpl = r.json()
    assert tpl["name"] == "Stir Fry"
    assert len(tpl["constraints"]) == 1


def test_list_and_get_template(client: TestClient) -> None:
    user = register_user(client)
    created = client.post(
        "/templates",
        json={"name": "Simple", "constraints": []},
        headers=user.headers(),
    ).json()

    listing = client.get("/templates", headers=user.headers()).json()
    assert any(t["id"] == created["id"] for t in listing)

    detail = client.get(
        f"/templates/{created['id']}", headers=user.headers()
    )
    assert detail.status_code == 200
    assert detail.json()["id"] == created["id"]


def test_share_flag_flips(client: TestClient) -> None:
    user = register_user(client)
    created = client.post(
        "/templates",
        json={"name": "Shared", "constraints": []},
        headers=user.headers(),
    ).json()
    assert created["is_shared_with_family"] is False
    r = client.post(
        f"/templates/{created['id']}/share", headers=user.headers()
    )
    assert r.status_code == 200
    assert r.json()["is_shared_with_family"] is True


def test_validate_credits_parent_constraint_through_subcategory(
    client: TestClient, admin_db: Session
) -> None:
    """An ingredient assigned to "Beef" should satisfy a parent "Meat"
    constraint when the template is validated. The hierarchy applies
    here just like it does in the category foods listing.
    """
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
    item_id = make_inventory_item(
        client, user, food_type_id=steak["id"], quantity=500, unit="grams"
    )
    template = client.post(
        "/templates",
        json={
            "name": "Pure Meat",
            "constraints": [
                {
                    "category_id": meat["id"],
                    "min_fraction": 0.5,
                    "max_fraction": 1.0,
                    "is_required": True,
                }
            ],
        },
        headers=user.headers(),
    ).json()

    r = client.post(
        f"/templates/{template['id']}/validate",
        json={"ingredients": [{"food_item_id": str(item_id), "quantity_grams": 200}]},
        headers=user.headers(),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is True, body
    assert body["violations"] == []


def test_envelope_route_returns_schema_for_unconstrained_template(
    client: TestClient,
) -> None:
    user = register_user(client)
    created = client.post(
        "/templates",
        json={"name": "Free-form", "constraints": []},
        headers=user.headers(),
    ).json()
    r = client.get(
        f"/templates/{created['id']}/envelope", headers=user.headers()
    )
    assert r.status_code == 200
    body = r.json()
    assert body["template_id"] == created["id"]
    assert "vertices" in body
    assert body["currency_code"]  # ISO-shaped
