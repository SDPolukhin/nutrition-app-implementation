"""Pull USDA ERS Food-at-Home Monthly Area Prices (F-MAP) and upsert into
``food_db.external_category_prices``.

F-MAP publishes monthly average prices for ~90 food categories across 15
US geographic areas. The series is indexed at the (category, area, month)
grain. Each row writes one observation per (external_code, region_code,
observed_at) tuple; the external_label is the F-MAP category description
used by the resolver for similarity matching.

Run monthly under ``nutrition_admin``. Use ``--dry-run`` to fetch without
writing.

Requires ``USDA_API_KEY`` to be set (free key from https://api.data.gov).
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone

import httpx

from app.components.food_database.external_pricing.upsert import (
    ExternalObservation,
    upsert_observations,
)
from app.config import get_settings
from app.database import _session_factory

logger = logging.getLogger(__name__)


def fetch_observations(client: httpx.Client | None = None) -> list[ExternalObservation]:
    settings = get_settings()
    if not settings.usda_api_key:
        raise RuntimeError(
            "USDA_API_KEY is not set; F-MAP fetcher cannot authenticate"
        )

    # The USDA ERS API exposes F-MAP via a JSON endpoint; the exact path is
    # subject to change. We treat the upstream payload defensively: any
    # malformed row is skipped with a warning rather than aborting the run.
    url = f"{settings.usda_base_url.rstrip('/')}/food-at-home-monthly-area-prices"
    params = {"api_key": settings.usda_api_key, "format": "json"}
    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=30.0)
    try:
        response = client.get(url, params=params)
        response.raise_for_status()
        rows = response.json().get("data", []) if isinstance(response.json(), dict) else []
    finally:
        if own_client:
            client.close()

    observations: list[ExternalObservation] = []
    for row in rows:
        try:
            code = str(row["category_code"])
            label = str(row["category_name"])
            area = str(row["area_code"])  # e.g. 'US-NE', 'US-MW', etc.
            month = str(row["period"])  # YYYY-MM
            price_per_lb = float(row["avg_price_per_lb"])
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Skipping malformed F-MAP row: %s (%s)", row, exc)
            continue

        # USDA reports USD per pound; convert to USD per 100g (1 lb = 453.592 g).
        price_per_100g = price_per_lb / 453.592 * 100.0
        observed = datetime.strptime(month, "%Y-%m").replace(tzinfo=timezone.utc)
        observations.append(
            ExternalObservation(
                source="usda_fmap",
                external_code=code,
                external_label=label,
                currency_code="USD",
                region_code=area,
                price_per_100g=price_per_100g,
                observed_at=observed,
            )
        )
    return observations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and parse but do not write to the database.",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    try:
        observations = fetch_observations()
    except Exception as exc:  # noqa: BLE001
        logger.error("F-MAP fetch failed: %s", exc)
        return 1

    logger.info("Fetched %d F-MAP observations", len(observations))
    if args.dry_run:
        for obs in observations[:5]:
            logger.info("  %s", obs)
        return 0

    with _session_factory()() as session:
        n = upsert_observations(session, observations)
        session.commit()
        logger.info("Upserted %d rows into food_db.external_category_prices", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
