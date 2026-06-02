"""Unit tests for OpenPricesClient response parsing.

Mirrors test_food_database.py's OpenFoodFacts pattern: mock httpx,
verify normalisation and graceful failure handling.
"""
from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock

import httpx

from app.components.food_database.open_prices_client import OpenPricesClient


def _response(status_code: int, body) -> httpx.Response:
    if isinstance(body, (dict, list)):
        return httpx.Response(status_code, json=body)
    return httpx.Response(status_code, text=body)


def test_normalises_to_price_per_100g() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {
            "items": [
                {
                    "id": "pr-1",
                    "price": 5.0,        # 5 USD for the unit
                    "product_quantity": 500,  # grams
                    "currency": "USD",
                    "date": "2026-05-10",
                }
            ]
        },
    )
    client = OpenPricesClient(client=mock_client)
    records = client.fetch_for_barcode("0123456789012")
    assert len(records) == 1
    rec = records[0]
    # 5 USD per 500 g = 1.0 USD / 100 g
    assert rec.price_per_100g == 1.0
    assert rec.currency_code == "USD"
    assert rec.observed_at == datetime(2026, 5, 10, tzinfo=timezone.utc)
    assert rec.external_ref == "pr-1"
    assert rec.barcode == "0123456789012"


def test_drops_disallowed_currency() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {
            "items": [
                {"id": "x", "price": 1.0, "product_quantity": 100,
                 "currency": "ZZZ", "date": "2026-05-10"},
                {"id": "y", "price": 1.0, "product_quantity": 100,
                 "currency": "USD", "date": "2026-05-10"},
            ]
        },
    )
    client = OpenPricesClient(client=mock_client)
    records = client.fetch_for_barcode("123")
    assert [r.currency_code for r in records] == ["USD"]


def test_drops_missing_quantity() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {"items": [{"id": "x", "price": 5.0, "currency": "USD", "date": "2026-05-10"}]},
    )
    client = OpenPricesClient(client=mock_client)
    assert client.fetch_for_barcode("123") == []


def test_drops_invalid_date() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {"items": [{"id": "x", "price": 5.0, "product_quantity": 100,
                    "currency": "USD", "date": "not-a-date"}]},
    )
    client = OpenPricesClient(client=mock_client)
    assert client.fetch_for_barcode("123") == []


def test_returns_empty_on_404() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(404, "")
    client = OpenPricesClient(client=mock_client)
    assert client.fetch_for_barcode("nope") == []


def test_returns_empty_on_http_error() -> None:
    mock_client = MagicMock()
    mock_client.get.side_effect = httpx.ConnectError("boom")
    client = OpenPricesClient(client=mock_client)
    assert client.fetch_for_barcode("123") == []


def test_accepts_iso_datetime() -> None:
    mock_client = MagicMock()
    mock_client.get.return_value = _response(
        200,
        {"items": [{"id": "x", "price": 5.0, "product_quantity": 100,
                    "currency": "USD", "date": "2026-05-10T13:45:00Z"}]},
    )
    client = OpenPricesClient(client=mock_client)
    records = client.fetch_for_barcode("123")
    assert len(records) == 1
    assert records[0].observed_at == datetime(2026, 5, 10, 13, 45, tzinfo=timezone.utc)
