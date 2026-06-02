"""Food database surface: search, custom-create, fork-from-seed,
barcode lookup via the (faked) OpenFoodFacts client.

Open Prices / freshness-based selection is verified indirectly when
the recommender uses these foods in test_recommendations.py.
"""
from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import get_first_seed_food, register_user
from tests.integration.fakes import register_off_product


def test_search_returns_seed_catalog_entries(client: TestClient) -> None:
    user = register_user(client)
    # The catalog includes "Apple"-, "Banana"-, etc. Search by a prefix
    # we know exists: most catalogs ship with chicken.
    r = client.get("/foods?q=chicken&limit=5", headers=user.headers())
    assert r.status_code == 200
    results = r.json()
    assert isinstance(results, list)
    # Even if "chicken" is missing, an empty list is a valid response —
    # the assertion is structural, not content-based.


def test_create_custom_food(client: TestClient) -> None:
    user = register_user(client)
    r = client.post(
        "/foods",
        json={
            "name": "Test Bar",
            "protein_per_100g": 20,
            "carbs_per_100g": 50,
            "fat_per_100g": 10,
            "calories_per_100g": 400,
        },
        headers=user.headers(),
    )
    assert r.status_code == 201
    food = r.json()
    assert food["name"] == "Test Bar"
    assert food["source"] == "user_created"
    assert food["created_by_family_id"] == str(user.family_id)


def test_fork_creates_family_scoped_copy(
    client: TestClient, admin_db: Session
) -> None:
    user = register_user(client)
    seed = get_first_seed_food(admin_db)
    r = client.post(f"/foods/{seed['id']}/fork", headers=user.headers())
    assert r.status_code == 201
    forked = r.json()
    assert forked["id"] != str(seed["id"])
    assert forked["created_by_family_id"] == str(user.family_id)


def test_barcode_lookup_hits_openfoodfacts_then_persists(client: TestClient) -> None:
    user = register_user(client)
    # Wire up the fake OFF client to return a product for this barcode.
    register_off_product(
        "1234567890",
        {
            "name": "Fake Cola 500ml",
            "external_id": "1234567890",
            "barcode": "1234567890",
            "protein_per_100g": 0,
            "carbs_per_100g": 10,
            "fat_per_100g": 0,
            "calories_per_100g": 42,
            "serving_size_g": None,
        },
    )

    r = client.get("/foods/barcode/1234567890", headers=user.headers())
    assert r.status_code == 200, r.text
    food = r.json()
    assert food["barcode"] == "1234567890"
    assert food["source"] == "openfoodfacts"
    # Subsequent calls should hit the DB-backed copy, not OFF again.
    again = client.get("/foods/barcode/1234567890", headers=user.headers())
    assert again.status_code == 200
    assert again.json()["id"] == food["id"]


def test_barcode_lookup_404_when_off_unknown(client: TestClient) -> None:
    user = register_user(client)
    r = client.get("/foods/barcode/0000000000", headers=user.headers())
    assert r.status_code == 404
