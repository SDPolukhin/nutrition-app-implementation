from __future__ import annotations

import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


class OpenFoodFactsClient:
    """Thin wrapper around the OpenFoodFacts v0 product lookup API.

    Returns a normalized dict on hit, ``None`` on miss or any network error.
    Upstream callers persist the hit as a ``food_types`` row; on miss or
    error they surface the failure to the user so they can create a custom
    food type.
    """

    def __init__(self, client: httpx.Client | None = None) -> None:
        settings = get_settings()
        self._base = settings.openfoodfacts_base_url.rstrip("/")
        self._timeout = settings.openfoodfacts_timeout_seconds
        self._client = client

    def lookup(self, barcode: str) -> dict | None:
        url = f"{self._base}/product/{barcode}.json"
        try:
            if self._client is not None:
                response = self._client.get(url, timeout=self._timeout)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.get(url)
        except httpx.HTTPError as exc:
            logger.warning("OpenFoodFacts lookup failed for %s: %s", barcode, exc)
            return None

        if response.status_code != 200:
            return None
        body = response.json()
        if body.get("status") != 1:
            return None
        return self._extract(body.get("product") or {})

    @staticmethod
    def _extract(product: dict) -> dict:
        nutriments = product.get("nutriments") or {}

        def _int(val) -> int:
            try:
                return max(0, int(round(float(val))))
            except (TypeError, ValueError):
                return 0

        return {
            "name": product.get("product_name") or product.get("generic_name") or "Unknown",
            "external_id": product.get("_id") or product.get("id"),
            "protein_per_100g": _int(nutriments.get("proteins_100g")),
            "carbs_per_100g": _int(nutriments.get("carbohydrates_100g")),
            "fat_per_100g": _int(nutriments.get("fat_100g")),
            "calories_per_100g": _int(
                nutriments.get("energy-kcal_100g") or nutriments.get("energy_100g")
            ),
            "serving_size_g": _parse_serving_size_grams(product.get("serving_size")),
        }


def _parse_serving_size_grams(raw: str | None) -> float | None:
    if not raw:
        return None
    # Common formats: "30 g", "30g", "1 cup (240 g)". Strip to the first
    # numeric chunk followed by 'g'.
    import re

    match = re.search(r"(\d+(?:\.\d+)?)\s*g", raw)
    if match is None:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None
