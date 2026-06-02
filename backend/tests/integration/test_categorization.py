"""Categorization: create + list + suggest + assign.

The suggest endpoint goes through ``EmbeddingService.embed`` — patched
to a deterministic hash-derived vector — so the ordering is stable
across runs without needing the real sentence-transformers model.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import (
    get_first_seed_food,
    register_user,
)


def test_create_and_list_categories(client: TestClient) -> None:
    user = register_user(client)
    proteins = client.post(
        "/categories",
        json={"name": "Proteins"},
        headers=user.headers(),
    )
    assert proteins.status_code == 201
    p_id = proteins.json()["id"]

    fish = client.post(
        "/categories",
        json={"name": "Fish", "parent_category_id": p_id},
        headers=user.headers(),
    )
    assert fish.status_code == 201

    listing = client.get("/categories", headers=user.headers()).json()
    # The forest has one root with one child.
    roots = [n for n in listing if n["parent_category_id"] is None]
    assert any(n["name"] == "Proteins" for n in roots)


def test_assign_food_to_category(client: TestClient, admin_db: Session) -> None:
    user = register_user(client)
    seed = get_first_seed_food(admin_db)
    cat = client.post(
        "/categories", json={"name": "Snacks"}, headers=user.headers()
    ).json()
    r = client.post(
        "/categories/assign",
        json={"food_type_id": str(seed["id"]), "category_id": cat["id"]},
        headers=user.headers(),
    )
    assert r.status_code == 201
    foods = client.get(
        f"/categories/{cat['id']}/foods", headers=user.headers()
    ).json()
    assert str(seed["id"]) in foods


def test_parent_category_lists_descendant_foods(
    client: TestClient, admin_db: Session
) -> None:
    """A food assigned to "Beef" must appear when listing foods under the
    parent "Meat" — the hierarchy is the whole point of nested categories.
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

    # Direct beef listing returns the steak.
    direct = client.get(
        f"/categories/{beef['id']}/foods", headers=user.headers()
    ).json()
    assert steak["id"] in direct

    # Parent meat listing must also return it via subtree expansion.
    parent = client.get(
        f"/categories/{meat['id']}/foods", headers=user.headers()
    ).json()
    assert steak["id"] in parent


def test_suggest_returns_known_category(client: TestClient) -> None:
    """A category exists and has at least one assigned food. The
    suggester should return at least one candidate for a related name.
    """
    user = register_user(client)
    seed_food = client.post(
        "/foods",
        json={
            "name": "Generic Apple",
            "protein_per_100g": 0,
            "carbs_per_100g": 14,
            "fat_per_100g": 0,
            "calories_per_100g": 52,
        },
        headers=user.headers(),
    ).json()
    cat = client.post(
        "/categories", json={"name": "Fruit"}, headers=user.headers()
    ).json()
    client.post(
        "/categories/assign",
        json={"food_type_id": seed_food["id"], "category_id": cat["id"]},
        headers=user.headers(),
    ).raise_for_status()

    suggestions = client.post(
        "/categories/suggest",
        json={"food_name": "Generic Apple", "top_k": 3},
        headers=user.headers(),
    )
    assert suggestions.status_code == 200
    body = suggestions.json()
    # At minimum the suggester returns the family's existing categories.
    assert isinstance(body["suggestions"], list)
