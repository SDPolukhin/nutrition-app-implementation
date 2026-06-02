"""Unit tests for the Food Database component.

Covers:
- OpenFoodFacts response parsing (pure function)
- Schema validation for food creation and servings
"""
from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from app.components.food_database.openfoodfacts import (
    OpenFoodFactsClient,
    _parse_serving_size_grams,
)
from app.components.food_database.schemas import (
    AddServingRequest,
    CreateFoodTypeRequest,
)


def _response(status_code: int, body: dict | str) -> httpx.Response:
    if isinstance(body, dict):
        return httpx.Response(status_code, json=body)
    return httpx.Response(status_code, text=body)


def test_openfoodfacts_extracts_valid_product() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {
            "status": 1,
            "product": {
                "product_name": "Organic Bananas",
                "_id": "0123456789",
                "serving_size": "30 g",
                "nutriments": {
                    "proteins_100g": 1.1,
                    "carbohydrates_100g": 22.8,
                    "fat_100g": 0.3,
                    "energy-kcal_100g": 89,
                },
            },
        },
    )
    client = OpenFoodFactsClient(client=mock_client)

    data = client.lookup("0123456789")
    assert data is not None
    assert data["name"] == "Organic Bananas"
    assert data["protein_per_100g"] == 1  # rounded to int
    assert data["carbs_per_100g"] == 23
    assert data["fat_per_100g"] == 0
    assert data["calories_per_100g"] == 89
    assert data["external_id"] == "0123456789"
    assert data["serving_size_g"] == 30.0


def test_openfoodfacts_returns_none_on_404() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(404, "")
    client = OpenFoodFactsClient(client=mock_client)
    assert client.lookup("nonexistent") is None


def test_openfoodfacts_returns_none_on_status_0() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(200, {"status": 0})
    client = OpenFoodFactsClient(client=mock_client)
    assert client.lookup("nothing") is None


def test_openfoodfacts_returns_none_on_http_error() -> None:
    mock_client = MagicMock()
    mock_client.get.side_effect = httpx.ConnectError("boom")
    client = OpenFoodFactsClient(client=mock_client)
    assert client.lookup("123") is None


def test_openfoodfacts_coerces_missing_nutriments_to_zero() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {
            "status": 1,
            "product": {"product_name": "Mystery", "nutriments": {}},
        },
    )
    client = OpenFoodFactsClient(client=mock_client)
    data = client.lookup("x")
    assert data == {
        "name": "Mystery",
        "external_id": None,
        "protein_per_100g": 0,
        "carbs_per_100g": 0,
        "fat_per_100g": 0,
        "calories_per_100g": 0,
        "serving_size_g": None,
    }


def test_openfoodfacts_falls_back_to_energy_100g_when_kcal_missing() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {
            "status": 1,
            "product": {
                "product_name": "Fallback",
                "nutriments": {"energy_100g": 150.6},
            },
        },
    )
    data = OpenFoodFactsClient(client=mock_client).lookup("x")
    assert data is not None
    assert data["calories_per_100g"] == 151


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("30 g", 30.0),
        ("30g", 30.0),
        ("1 cup (240 g)", 240.0),
        ("2.5 g", 2.5),
        (None, None),
        ("", None),
        ("one cup", None),
    ],
)
def test_parse_serving_size_grams(raw: str | None, expected: float | None) -> None:
    assert _parse_serving_size_grams(raw) == expected


def test_create_food_type_schema_enforces_sensible_bounds() -> None:
    from pydantic import ValidationError

    CreateFoodTypeRequest(
        name="Olive oil",
        protein_per_100g=0,
        carbs_per_100g=0,
        fat_per_100g=100,
        calories_per_100g=900,
    )
    with pytest.raises(ValidationError):
        CreateFoodTypeRequest(
            name="Bad", protein_per_100g=-1, carbs_per_100g=0, fat_per_100g=0, calories_per_100g=0
        )
    with pytest.raises(ValidationError):
        CreateFoodTypeRequest(
            name="Bad",
            protein_per_100g=0,
            carbs_per_100g=0,
            fat_per_100g=101,  # >100g protein per 100g is non-physical
            calories_per_100g=0,
        )


def test_add_serving_schema_requires_positive_grams() -> None:
    from pydantic import ValidationError

    AddServingRequest(label="cup", grams=240)
    with pytest.raises(ValidationError):
        AddServingRequest(label="cup", grams=0)
    with pytest.raises(ValidationError):
        AddServingRequest(label="cup", grams=-5)
    with pytest.raises(ValidationError):
        AddServingRequest(label="pinch", grams=1)  # not in closed vocabulary
