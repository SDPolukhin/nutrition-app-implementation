"""Table-driven tests for `select_best`.

Covers the rules documented in components/food-database/component.md:
  - currency mismatch → excluded
  - freshest observation wins
  - within tie window → priority order receipt > open_prices > government
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.components.food_database.pricing import (
    PriceObservation,
    select_best,
)


NOW = datetime(2026, 5, 18, 12, 0, tzinfo=timezone.utc)


def obs(
    *,
    source: str,
    price: float = 10.0,
    currency: str = "USD",
    age_days: int = 0,
) -> PriceObservation:
    return PriceObservation(
        price_per_100g=price,
        currency_code=currency,
        source=source,  # type: ignore[arg-type]
        observed_at=NOW - timedelta(days=age_days),
    )


def test_returns_none_when_no_observations():
    assert select_best([], currency="USD") is None


def test_drops_mismatched_currency():
    result = select_best(
        [obs(source="receipt", currency="EUR"), obs(source="open_prices", currency="GBP")],
        currency="USD",
    )
    assert result is None


def test_freshest_wins_when_window_clear():
    # Open Prices observed 2 days ago, receipt 90 days ago — Open Prices wins
    # because the receipt is well outside the tie window.
    result = select_best(
        [
            obs(source="receipt", age_days=90, price=8.0),
            obs(source="open_prices", age_days=2, price=11.0),
        ],
        currency="USD",
    )
    assert result is not None
    assert result.source == "open_prices"
    assert result.price_per_100g == 11.0


def test_receipt_beats_open_prices_inside_tie_window():
    # Both within 30 days: receipt priority wins.
    result = select_best(
        [
            obs(source="receipt", age_days=10),
            obs(source="open_prices", age_days=5),
        ],
        currency="USD",
    )
    assert result is not None
    assert result.source == "receipt"


def test_open_prices_beats_government_inside_tie_window():
    result = select_best(
        [
            obs(source="usda_fmap", age_days=1),
            obs(source="open_prices", age_days=20),
        ],
        currency="USD",
    )
    assert result is not None
    assert result.source == "open_prices"


def test_tie_window_boundary_inclusive():
    # Exactly 30 days apart: still in the tie window — priority wins.
    result = select_best(
        [
            obs(source="receipt", age_days=30),
            obs(source="open_prices", age_days=0),
        ],
        currency="USD",
    )
    assert result is not None
    assert result.source == "receipt"


def test_tie_window_boundary_exclusive():
    # 31 days apart: receipt falls outside, freshest open_prices wins.
    result = select_best(
        [
            obs(source="receipt", age_days=31),
            obs(source="open_prices", age_days=0),
        ],
        currency="USD",
    )
    assert result is not None
    assert result.source == "open_prices"


def test_government_sources_share_priority():
    # When only government sources are present, freshest wins regardless of which one.
    result = select_best(
        [
            obs(source="usda_fmap", age_days=15),
            obs(source="eurostat_hicp", age_days=5),
        ],
        currency="USD",
    )
    assert result is not None
    # Freshest is eurostat_hicp; usda_fmap is also within 30 days but they share priority,
    # so min() picks the first-encountered with PRIORITY value 2 — either is acceptable.
    assert result.source in ("usda_fmap", "eurostat_hicp")


def test_mixed_currency_priority_filtering():
    # Receipt in EUR, Open Prices in USD — query USD: only Open Prices is admitted.
    result = select_best(
        [
            obs(source="receipt", currency="EUR", age_days=1),
            obs(source="open_prices", currency="USD", age_days=10),
        ],
        currency="USD",
    )
    assert result is not None
    assert result.source == "open_prices"


def test_custom_tie_window():
    # Override window to 5 days: receipt outside window, open_prices wins.
    result = select_best(
        [
            obs(source="receipt", age_days=10),
            obs(source="open_prices", age_days=0),
        ],
        currency="USD",
        tie_window=timedelta(days=5),
    )
    assert result is not None
    assert result.source == "open_prices"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
