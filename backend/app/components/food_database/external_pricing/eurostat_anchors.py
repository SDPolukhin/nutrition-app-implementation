"""Base-period anchor prices for Eurostat HICP food sub-indices.

HICP publishes an *index* (2015 = 100), not an absolute price level. To
turn an index value back into an EUR-per-100g figure we multiply by a
per-COICOP anchor that captures the EU-average retail price for that
food group in the base year.

The anchors below are approximate EU-27 averages for 2015 expressed in
EUR per 100 g. They are accurate to ~30%, sufficient for the
cost-efficiency tiebreaker in the Recommendation composer. A deployment
that needs tighter numbers can override this table via the
``EUROSTAT_ANCHORS_JSON`` environment variable (a path to a JSON file
with the same shape).

Source notes for the rough numbers:
  - CP0111 cereals: bread + flour + rice basket, ~EUR 0.30 / 100 g
  - CP0112 meat:    beef / pork / poultry blended, ~EUR 0.85 / 100 g
  - CP0113 fish:    fresh + frozen, ~EUR 1.10 / 100 g
  - CP0114 dairy:   milk / cheese / eggs basket, ~EUR 0.55 / 100 g
  - CP0115 oils:    cooking oil + butter, ~EUR 0.40 / 100 g
  - CP0116 fruit:   typical retail basket, ~EUR 0.25 / 100 g
  - CP0117 veg:     fresh + frozen, ~EUR 0.20 / 100 g
  - CP0118 sweets:  sugar + chocolate + confectionery, ~EUR 0.70 / 100 g
  - CP0119 other:   prepared foods, sauces, n.e.c., ~EUR 0.50 / 100 g
"""
from __future__ import annotations

import json
import logging
import os
from typing import Mapping

logger = logging.getLogger(__name__)


DEFAULT_ANCHORS_EUR_PER_100G_2015: Mapping[str, float] = {
    "CP0111": 0.30,
    "CP0112": 0.85,
    "CP0113": 1.10,
    "CP0114": 0.55,
    "CP0115": 0.40,
    "CP0116": 0.25,
    "CP0117": 0.20,
    "CP0118": 0.70,
    "CP0119": 0.50,
}


def load_anchors() -> Mapping[str, float]:
    """Return the anchor table, applying an env override when present."""
    path = os.environ.get("EUROSTAT_ANCHORS_JSON")
    if not path:
        return DEFAULT_ANCHORS_EUR_PER_100G_2015
    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
        if not isinstance(payload, dict):
            raise ValueError("anchors JSON must be an object")
        return {str(k): float(v) for k, v in payload.items()}
    except (OSError, ValueError) as exc:
        logger.warning(
            "Falling back to default Eurostat anchors (failed to read %s: %s)",
            path,
            exc,
        )
        return DEFAULT_ANCHORS_EUR_PER_100G_2015
