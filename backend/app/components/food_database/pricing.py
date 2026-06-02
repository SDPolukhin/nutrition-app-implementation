"""Price observation value types and freshest-wins selection.

A `PriceObservation` is the unit returned by `PriceService` to consumers
(currently the Recommendation component). `select_best` implements the
selection rule documented in components/food-database/component.md:
freshest observation wins, with a 30-day tie window in which the source
priority `receipt > open_prices > government` breaks ties.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

PriceSource = Literal[
    "receipt", "open_prices", "usda_fmap", "eurostat_hicp", "rosstat"
]


@dataclass(frozen=True)
class PriceObservation:
    price_per_100g: float
    currency_code: str
    source: PriceSource
    observed_at: datetime


# Lower value wins inside the tie window.
PRIORITY: dict[str, int] = {
    "receipt": 0,
    "open_prices": 1,
    "usda_fmap": 2,
    "eurostat_hicp": 2,
    "rosstat": 2,
}


def select_best(
    observations: list[PriceObservation],
    *,
    currency: str,
    tie_window: timedelta = timedelta(days=30),
) -> PriceObservation | None:
    """Return the freshest in-currency observation; ties go by source priority.

    Selection:
      1. Drop observations whose currency does not match.
      2. Find the freshest `observed_at` among the remaining.
      3. Among observations within `tie_window` of the freshest, pick the
         one with the lowest `PRIORITY[source]`.

    Returns ``None`` when no observation matches the currency.
    """
    candidates = [o for o in observations if o.currency_code == currency]
    if not candidates:
        return None
    freshest = max(candidates, key=lambda o: o.observed_at)
    in_window = [
        o for o in candidates if freshest.observed_at - o.observed_at <= tie_window
    ]
    return min(in_window, key=lambda o: PRIORITY[o.source])
