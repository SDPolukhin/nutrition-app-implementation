"""Recommendation: cold-start path and the manual fit endpoint.

The Bradley-Terry refit threshold is set to 5 in the integration env
(see conftest.py) so ``/preferences/fit`` is exercised with a small
fixture set rather than 50+ comparisons.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.integration.factories import (
    make_inventory_item,
    register_user,
)


def _make_food(client, headers, name: str, *, protein=20, carbs=50, fat=10, cal=400):
    return client.post(
        "/foods",
        json={
            "name": name,
            "protein_per_100g": protein,
            "carbs_per_100g": carbs,
            "fat_per_100g": fat,
            "calories_per_100g": cal,
        },
        headers=headers,
    ).json()


def test_recommend_returns_currency_and_recommendations_field(
    client: TestClient, admin_db: Session
) -> None:
    """Cold-start path: no preferences, no learned model. The recommender
    should still respond — possibly with zero or more meals — and the
    response shape must include the family currency and a list.
    """
    user = register_user(client)
    food = _make_food(client, user.headers(), "Lab Bar")
    make_inventory_item(
        client, user, food_type_id=food["id"], quantity=1000, unit="grams"
    )
    client.post(
        "/goals",
        json={
            "protein_target": 100,
            "carbs_target": 200,
            "fat_target": 60,
            "calories_target": 2000,
        },
        headers=user.headers(),
    ).raise_for_status()

    r = client.post(
        "/recommend",
        json={"meal_type": "lunch", "previous_meals_today": []},
        headers=user.headers(),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert "currency" in body
    assert isinstance(body["recommendations"], list)


def test_fit_endpoint_runs_with_small_dataset(
    client: TestClient, admin_db: Session
) -> None:
    """After the user submits a handful of comparisons, /preferences/fit
    should succeed and report how many iterations the model needed.
    """
    user = register_user(client)
    foods = [
        _make_food(client, user.headers(), f"Food {i}", protein=20 + i)
        for i in range(4)
    ]

    # Record a few comparisons (food_a beats food_b each time).
    for i in range(5):
        a = foods[i % 4]
        b = foods[(i + 1) % 4]
        client.post(
            "/preferences/suggestion-response",
            json={
                "food_a_id": a["id"],
                "food_a_type": "food_type",
                "food_b_id": b["id"],
                "food_b_type": "food_type",
                "chosen_food_id": a["id"],
            },
            headers=user.headers(),
        ).raise_for_status()

    fit = client.post("/preferences/fit", headers=user.headers())
    assert fit.status_code == 200, fit.text
    body = fit.json()
    assert body["total_items"] >= 1


def test_preference_score_404_for_unscored_food(
    client: TestClient,
) -> None:
    """No comparisons yet, no fit yet — the user has no BT parameters at
    all. The endpoint returns 404 (spec'd as RESOURCE_NOT_FOUND) so the
    frontend can render the "rate this food" affordance.
    """
    user = register_user(client)
    food = _make_food(client, user.headers(), "Untouched")
    r = client.get(
        f"/preferences/{food['id']}", headers=user.headers()
    )
    assert r.status_code == 404


def test_recommend_serialises_uuid_in_history(
    client: TestClient, admin_db: Session
) -> None:
    """``/recommend`` persists each composed meal into
    ``recommendation_history.recommended_meal`` (a JSONB column). The
    dict produced by the service used to carry raw ``UUID`` objects in
    ``food_type_id`` and ``recipe_template_id``; psycopg's JSONB
    serializer hands those to ``json.dumps`` which throws
    ``TypeError: Object of type UUID is not JSON serializable``. The
    error only surfaced once the user had Bradley-Terry parameters
    (i.e. a non-empty candidate pool), so the existing cold-start
    coverage missed it. This test enters that regime by recording
    enough comparisons to refit BT under the integration env's
    threshold of 5.
    """
    user = register_user(client)
    foods = [_make_food(client, user.headers(), f"HF {i}") for i in range(2)]
    client.post(
        "/goals",
        json={
            "protein_target": 100,
            "carbs_target": 200,
            "fat_target": 60,
            "calories_target": 2000,
        },
        headers=user.headers(),
    ).raise_for_status()

    for _ in range(5):
        client.post(
            "/preferences/suggestion-response",
            json={
                "food_a_id": foods[0]["id"],
                "food_a_type": "food_type",
                "food_b_id": foods[1]["id"],
                "food_b_type": "food_type",
                "chosen_food_id": foods[0]["id"],
            },
            headers=user.headers(),
        ).raise_for_status()

    r = client.post(
        "/recommend",
        json={"meal_type": "lunch", "previous_meals_today": []},
        headers=user.headers(),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["recommendations"], "expected at least one composed meal"
    for meal in body["recommendations"]:
        for comp in meal["components"]:
            assert isinstance(comp["food_type_id"], str)


def test_same_pair_not_repeated_within_session(
    client: TestClient, admin_db: Session
) -> None:
    """After answering a suggestion pair, the next ``/preferences/suggestions``
    call must not re-offer the same pair within the session window.

    Regression: ``bradley_terry_refit_threshold`` only refits BT every N
    answers, and the heuristic + bootstrap selectors used to define
    "already compared" as "has a BT parameter row" — so a pair compared
    once stayed invisible to the selector and got re-asked every call.
    """
    user = register_user(client)
    # Two foods in consumption history → heuristic path picks among them.
    foods = [_make_food(client, user.headers(), f"SessionFood {i}") for i in range(2)]
    item_ids = [
        make_inventory_item(
            client, user, food_type_id=f["id"], quantity=500, unit="grams"
        )
        for f in foods
    ]
    for hour, item_id in enumerate(item_ids, start=10):
        occurred = datetime(2026, 4, 1, hour, 0, tzinfo=timezone.utc).isoformat()
        client.post(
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
        ).raise_for_status()

    first = client.get("/preferences/suggestions", headers=user.headers())
    assert first.status_code == 200, first.text
    pair = first.json()
    assert pair["pair_kind"] == "heuristic"
    a_id, b_id = pair["food_a"]["id"], pair["food_b"]["id"]

    client.post(
        "/preferences/suggestion-response",
        json={
            "food_a_id": a_id,
            "food_a_type": "food_type",
            "food_b_id": b_id,
            "food_b_type": "food_type",
            "chosen_food_id": a_id,
        },
        headers=user.headers(),
    ).raise_for_status()

    # With only those two foods in history, the dedup leaves no
    # viable pair this session — must NOT re-offer the same pair.
    second = client.get("/preferences/suggestions", headers=user.headers())
    assert second.status_code == 404, (
        f"expected 404 after exhausting the only pair, got "
        f"{second.status_code}: {second.text}"
    )
