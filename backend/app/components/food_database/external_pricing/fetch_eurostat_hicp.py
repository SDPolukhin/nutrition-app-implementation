"""Pull Eurostat HICP food sub-indices and upsert into
``food_db.external_category_prices``.

Eurostat publishes the Harmonised Index of Consumer Prices (HICP) by
COICOP food sub-categories at the member-state level, monthly. Dataset
code: ``prc_hicp_midx`` (HICP – monthly indices, base 2015 = 100).

The endpoint we use is the JSON-stat 2.0 dissemination API:

    https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_midx

Sample response (truncated)::

    {
      "id": ["freq", "unit", "coicop", "geo", "time"],
      "size": [1, 1, 9, 3, 360],
      "dimension": {
        "coicop": {"category": {"index": {"CP0111": 0, ...}, "label": {...}}},
        "geo":    {"category": {"index": {"DE": 0, "FR": 1, "IT": 2}, ...}},
        "time":   {"category": {"index": {"1996-01": 0, ..., "2025-12": 359}, ...}}
      },
      "value": {"0": 71.9, "1": 72.0, ...}
    }

To turn an index value back into an EUR-per-100g price level we multiply
by a per-COICOP anchor (EU 2015 average, see
``eurostat_anchors.py``). Anchors are approximate; the goal is a
plausible cost-efficiency tiebreaker, not consumer-grade price accuracy.

Run monthly under ``nutrition_admin``. No API key required.

Limitations:
  * Only Eurozone countries are emitted (``currency_code = 'EUR'``).
    Non-euro EU members (BG, CZ, DK, HU, PL, RO, SE) have HICP indices
    but we'd need separate anchors per local currency to surface them.
  * ``region_code`` is the ISO 3166-1 alpha-2 country code (e.g. 'DE').
    The PriceService walks the region hierarchy so a family with
    ``region_code='DE-BY'`` still picks up the country-level 'DE' row.
  * The fetcher pulls the *last 12 months* by default. Override with
    ``--since`` (e.g. ``2024-01``) for a deeper backfill.
"""
from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Iterator
from datetime import datetime, timezone

import httpx

from app.components.food_database.external_pricing.eurostat_anchors import (
    load_anchors,
)
from app.components.food_database.external_pricing.upsert import (
    ExternalObservation,
    upsert_observations,
)
from app.config import get_settings
from app.database import _session_factory

logger = logging.getLogger(__name__)

# Eurozone members as of 2026-05. HR joined 2023-01; BG remains outside.
EUROZONE_COUNTRIES = frozenset({
    "AT", "BE", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR",
    "IE", "IT", "LT", "LU", "LV", "MT", "NL", "PT", "SI", "SK",
})

FOOD_COICOP_CODES = (
    "CP0111", "CP0112", "CP0113", "CP0114", "CP0115",
    "CP0116", "CP0117", "CP0118", "CP0119",
)

# JSON-stat dissemination endpoint. We hit the legacy 1.0 path because the
# 3.0 SDMX REST endpoint emits XML by default and pandasdmx is overkill
# for what we need.
DISSEMINATION_BASE = (
    "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"
)


def fetch_observations(
    *,
    since: str | None = None,
    geos: tuple[str, ...] | None = None,
    client: httpx.Client | None = None,
) -> list[ExternalObservation]:
    """Fetch HICP food sub-indices and normalise to per-100g prices.

    ``since``: earliest period to keep, format ``YYYY-MM`` or ``YYYYMM``.
    ``geos``: restrict to these country codes (default: all Eurozone).
    """
    anchors = load_anchors()
    geos = geos or tuple(sorted(EUROZONE_COUNTRIES))
    since_norm = _normalise_period(since) if since else _default_since()

    own_client = client is None
    if own_client:
        client = httpx.Client(timeout=30.0)
    try:
        payload = _fetch_jsonstat(client, geos)
    finally:
        if own_client:
            client.close()

    observations: list[ExternalObservation] = []
    for code, label, geo, period, index_value in _iter_jsonstat(payload):
        if geo not in EUROZONE_COUNTRIES:
            continue  # not denominated in EUR, skip
        if period < since_norm:
            continue
        anchor = anchors.get(code)
        if anchor is None:
            logger.debug("No anchor for COICOP %s; skipping", code)
            continue
        price_per_100g = (index_value / 100.0) * anchor
        observed = _period_to_datetime(period)
        observations.append(
            ExternalObservation(
                source="eurostat_hicp",
                external_code=code,
                external_label=label,
                currency_code="EUR",
                region_code=geo,
                price_per_100g=price_per_100g,
                observed_at=observed,
            )
        )
    return observations


# ----- JSON-stat decoding -----

def _fetch_jsonstat(client: httpx.Client, geos: tuple[str, ...]) -> dict:
    url = f"{DISSEMINATION_BASE}/prc_hicp_midx"
    params: list[tuple[str, str]] = [
        ("format", "JSON"),
        ("lang", "EN"),
        ("unit", "I15"),
    ]
    for code in FOOD_COICOP_CODES:
        params.append(("coicop", code))
    for geo in geos:
        params.append(("geo", geo))

    response = client.get(url, params=params)
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or "value" not in body:
        raise RuntimeError(f"Unexpected Eurostat payload shape: keys={list(body)[:6]}")
    return body


def _iter_jsonstat(payload: dict) -> Iterator[tuple[str, str, str, str, float]]:
    """Yield (coicop_code, coicop_label, geo, period, index_value) tuples.

    JSON-stat 2.0 stores observations as a flat ``value`` map keyed by
    string-encoded row-major flat indices. To recover the dimensional
    tuple for an index ``i`` we decompose against ``size`` in reverse:
    the last dimension varies fastest.
    """
    dim_order: list[str] = payload["id"]
    sizes: list[int] = payload["size"]
    if len(dim_order) != len(sizes):
        raise RuntimeError("id and size arrays disagree on length")

    # Build a key→code reverse lookup per dimension. JSON-stat stores
    # category.index as {"DE": 0, "FR": 1, ...}; we need the inverse.
    code_by_position: dict[str, list[str]] = {}
    label_by_code: dict[str, dict[str, str]] = {}
    for dim_id in dim_order:
        cat = payload["dimension"][dim_id]["category"]
        index = cat["index"]
        # index may be either dict (code → position) or list (position → code)
        if isinstance(index, dict):
            ordered = sorted(index.items(), key=lambda kv: kv[1])
            code_by_position[dim_id] = [code for code, _ in ordered]
        else:
            code_by_position[dim_id] = list(index)
        labels = cat.get("label", {})
        if isinstance(labels, dict):
            label_by_code[dim_id] = {str(k): str(v) for k, v in labels.items()}
        else:
            label_by_code[dim_id] = {}

    # Precompute strides for row-major decomposition.
    strides = [1] * len(sizes)
    for i in range(len(sizes) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]

    coicop_dim = dim_order.index("coicop")
    geo_dim = dim_order.index("geo")
    time_dim = dim_order.index("time")

    for flat_key, raw_value in payload["value"].items():
        if raw_value is None:
            continue
        try:
            flat_index = int(flat_key)
            index_value = float(raw_value)
        except (TypeError, ValueError):
            continue

        # Decompose flat index → per-dim positions.
        remaining = flat_index
        positions: list[int] = []
        for stride in strides:
            positions.append(remaining // stride)
            remaining = remaining % stride

        coicop_code = code_by_position["coicop"][positions[coicop_dim]]
        geo_code = code_by_position["geo"][positions[geo_dim]]
        period = code_by_position["time"][positions[time_dim]]
        coicop_label = label_by_code.get("coicop", {}).get(coicop_code, coicop_code)
        yield coicop_code, coicop_label, geo_code, period, index_value


# ----- period helpers -----

def _normalise_period(period: str) -> str:
    """Accept '2024-01', '2024M01', or '202401'; return canonical 'YYYY-MM'."""
    p = period.strip().upper().replace("M", "-")
    if len(p) == 6 and p.isdigit():
        return f"{p[:4]}-{p[4:]}"
    if len(p) == 7 and p[4] == "-":
        return p
    raise ValueError(f"unrecognised period format: {period!r}")


def _default_since() -> str:
    now = datetime.now(timezone.utc)
    year = now.year - 1 if now.month == 1 else now.year
    month = 12 if now.month == 1 else now.month - 1
    return f"{year:04d}-{month:02d}"


def _period_to_datetime(period: str) -> datetime:
    # Period is 'YYYY-MM'; we pin observed_at to the first day of the month UTC.
    return datetime.strptime(period, "%Y-%m").replace(tzinfo=timezone.utc)


# ----- CLI -----

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--since",
        help="Earliest period to ingest, format YYYY-MM (default: last 12 months).",
    )
    parser.add_argument(
        "--geo",
        action="append",
        help="Restrict to these country codes (repeat). Default: all Eurozone members.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and parse but do not write to the database.",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    geos = tuple(args.geo) if args.geo else None
    try:
        observations = fetch_observations(since=args.since, geos=geos)
    except Exception as exc:  # noqa: BLE001
        logger.error("Eurostat fetch failed: %s", exc)
        return 1

    logger.info("Fetched %d Eurostat observations", len(observations))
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
