"""Shared upsert helper for external_category_prices.

All government fetchers funnel their rows through `upsert_observations` so
the conflict policy and timestamp handling stay consistent across sources.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.components.food_database.models import ExternalCategoryPrice
from app.shared.uuid7 import uuid7


@dataclass(frozen=True)
class ExternalObservation:
    source: str
    external_code: str
    external_label: str
    currency_code: str
    region_code: str | None
    price_per_100g: float
    observed_at: datetime


def upsert_observations(
    db: Session, observations: list[ExternalObservation]
) -> int:
    """Idempotent upsert. Returns the number of rows touched.

    Uses Postgres ON CONFLICT on the natural unique key
    (source, external_code, currency_code, region_code, observed_at);
    when a row already exists for the same observation, price_per_100g is
    refreshed and fetched_at bumped to now().
    """
    if not observations:
        return 0
    rows = [
        {
            "id": uuid7(),
            "source": obs.source,
            "external_code": obs.external_code,
            "external_label": obs.external_label,
            "currency_code": obs.currency_code,
            "region_code": obs.region_code,
            "price_per_100g": obs.price_per_100g,
            "observed_at": obs.observed_at,
        }
        for obs in observations
    ]
    stmt = insert(ExternalCategoryPrice).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_external_category_prices_observation",
        set_={
            "price_per_100g": stmt.excluded.price_per_100g,
            "external_label": stmt.excluded.external_label,
            "fetched_at": datetime.utcnow(),
        },
    )
    result = db.execute(stmt)
    db.flush()
    return result.rowcount or len(rows)
