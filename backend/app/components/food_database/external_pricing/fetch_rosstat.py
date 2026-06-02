"""Pull Russian consumer prices from Rosstat's open-data CSV exports
and upsert into ``food_db.external_category_prices``.

Rosstat publishes monthly average prices for 500+ consumer goods across
276 cities through the "1-CEH" survey (Российская выборочная сводка цен
на потребительские товары). The data is exposed through the open-data
catalog as CSV downloads; there is no stable REST API.

Expected file format (matching the open-data catalog convention):

    period;region_code;region_name;product_code;product_name;price_rub
    2026-04;RU-MOW;г. Москва;01.01.01.01;Говядина (кроме бескостного мяса), кг;789,50
    2026-04;RU-MOW;г. Москва;01.05.01.01;Молоко питьевое цельное пастеризованное 2,5-3,2 % жирности, л;78,40
    ...

  - Encoding: UTF-8 with optional BOM.
  - Separator: semicolon (Russian locale convention).
  - Decimal separator: comma.
  - Unit hint embedded in ``product_name`` after the last comma
    (``, кг``, ``, л``, ``, шт``). The fetcher reads this hint to compute
    per-100g price from the published rubles-per-kg / -per-litre figure.

The fetcher accepts either:
  - ``--url URL``: HTTP(S) URL of the CSV
  - ``--path FILE``: local CSV path (useful when a manual download is
    necessary because the Rosstat portal occasionally rate-limits)

Run monthly under ``nutrition_admin``.
"""
from __future__ import annotations

import argparse
import csv
import io
import logging
import re
import sys
from datetime import datetime, timezone

import httpx

from app.components.food_database.external_pricing.upsert import (
    ExternalObservation,
    upsert_observations,
)
from app.database import _session_factory

logger = logging.getLogger(__name__)

# Match a unit hint at the end of ``product_name``:
#   "Говядина ..., кг"   → kg
#   "Молоко ..., л"      → l (liter — assume 1 l ≈ 1000 g for liquids)
#   "Яйца ..., 10 шт"    → ten pieces (skipped, no gram conversion)
# Cyrillic chars are preserved as-is; the regex is anchored to the suffix.
_UNIT_PATTERNS = (
    (re.compile(r",\s*кг\.?\s*$", re.IGNORECASE), 1000.0),  # 1 kg = 1000 g
    (re.compile(r",\s*л\.?\s*$", re.IGNORECASE), 1000.0),   # 1 l ≈ 1000 g (water-equiv; coarse)
    (re.compile(r",\s*100\s*г\.?\s*$", re.IGNORECASE), 100.0),
    (re.compile(r",\s*г\.?\s*$", re.IGNORECASE), 1.0),
)

# Columns we expect; the order in the file matches this tuple.
REQUIRED_FIELDS = (
    "period", "region_code", "region_name",
    "product_code", "product_name", "price_rub",
)


def parse_rosstat_csv(text: str) -> list[ExternalObservation]:
    """Parse a Rosstat-style 1-CEH CSV into normalised observations.

    Rows whose unit hint is not convertible to grams (e.g. "10 шт",
    bottles) are silently skipped — the recommendation tiebreaker can
    live without them, and inventing a conversion would mislead.
    """
    # Strip BOM if present; csv.DictReader doesn't.
    if text.startswith("﻿"):
        text = text[1:]
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    missing = [f for f in REQUIRED_FIELDS if f not in (reader.fieldnames or ())]
    if missing:
        raise RuntimeError(
            f"Rosstat CSV missing required columns: {missing}; "
            f"got {reader.fieldnames}"
        )

    observations: list[ExternalObservation] = []
    for row in reader:
        try:
            period = (row["period"] or "").strip()
            region_code = (row["region_code"] or "").strip()
            product_code = (row["product_code"] or "").strip()
            product_name = (row["product_name"] or "").strip()
            price_str = (row["price_rub"] or "").strip().replace(",", ".")
            if not (period and region_code and product_code and product_name and price_str):
                continue
            price_unit = float(price_str)
        except (ValueError, KeyError) as exc:
            logger.warning("Skipping malformed Rosstat row: %s (%s)", row, exc)
            continue

        grams_per_unit = _grams_per_unit(product_name)
        if grams_per_unit is None:
            logger.debug(
                "No gram conversion for product %s (%s); skipping",
                product_code, product_name,
            )
            continue
        price_per_100g = price_unit / grams_per_unit * 100.0

        try:
            observed = datetime.strptime(period, "%Y-%m").replace(tzinfo=timezone.utc)
        except ValueError:
            logger.warning("Bad period %r in row %s; skipping", period, row)
            continue

        observations.append(
            ExternalObservation(
                source="rosstat",
                external_code=product_code,
                external_label=product_name,
                currency_code="RUB",
                region_code=region_code,
                price_per_100g=price_per_100g,
                observed_at=observed,
            )
        )
    return observations


def _grams_per_unit(product_name: str) -> float | None:
    for pattern, grams in _UNIT_PATTERNS:
        if pattern.search(product_name):
            return grams
    return None


# ----- fetch -----

def fetch_csv(url: str, *, client: httpx.Client | None = None) -> str:
    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=60.0)
    try:
        response = client.get(url)
        response.raise_for_status()
        # Rosstat publishes UTF-8 with BOM; honour the declared charset.
        return response.text
    finally:
        if own_client:
            client.close()


def fetch_observations(
    *,
    url: str | None = None,
    path: str | None = None,
    client: httpx.Client | None = None,
) -> list[ExternalObservation]:
    if path:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    elif url:
        text = fetch_csv(url, client=client)
    else:
        raise RuntimeError("Either --url or --path is required")
    return parse_rosstat_csv(text)


# ----- CLI -----

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", help="HTTP(S) URL of the Rosstat CSV.")
    parser.add_argument("--path", help="Local CSV path (alternative to --url).")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if not args.url and not args.path:
        parser.error("either --url or --path is required")

    try:
        observations = fetch_observations(url=args.url, path=args.path)
    except Exception as exc:  # noqa: BLE001
        logger.error("Rosstat fetch failed: %s", exc)
        return 1

    logger.info("Fetched %d Rosstat observations", len(observations))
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
