"""Thin wrapper around the Open Prices REST API (prices.openfoodfacts.org).

Open Prices is the OpenFoodFacts community's crowdsourced price-tracking
companion project. Records are keyed by product barcode and carry a
currency, store, and date. We use it as one of three price sources fed
into the PriceService (see components/food-database/component.md).

Failures return an empty list so the caller can fall back to other
sources silently.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OpenPricesRecord:
    """One Open Prices observation, normalised for our schema.

    `price_per_100g` is computed from the payload's `price` and the
    declared product quantity when available; the API does not publish a
    per-100g price directly.
    """

    barcode: str
    price_per_100g: float
    currency_code: str
    observed_at: datetime
    external_ref: str  # the Open Prices record id


class OpenPricesClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        settings = get_settings()
        self._base = settings.open_prices_base_url.rstrip("/")
        self._timeout = settings.open_prices_timeout_seconds
        self._allowed_currencies = set(settings.external_pricing_currencies)
        self._client = client

    def fetch_for_barcode(self, barcode: str) -> list[OpenPricesRecord]:
        """Return recent price observations for `barcode`.

        Filtering: only records whose currency is in
        `external_pricing_currencies` are returned, and only records whose
        normalised per-100g price is non-negative.
        """
        url = f"{self._base}/prices"
        params = {"product_code": barcode, "order_by": "-date"}
        try:
            response = self._get(url, params=params)
        except httpx.HTTPError as exc:
            logger.warning("Open Prices lookup failed for %s: %s", barcode, exc)
            return []

        if response.status_code != 200:
            return []
        body = response.json()
        items = body.get("items") if isinstance(body, dict) else body
        if not isinstance(items, list):
            return []

        records: list[OpenPricesRecord] = []
        for item in items:
            record = self._extract(barcode, item)
            if record is None:
                continue
            if record.currency_code not in self._allowed_currencies:
                continue
            records.append(record)
        return records

    def _get(self, url: str, *, params: dict) -> httpx.Response:
        if self._client is not None:
            return self._client.get(url, params=params, timeout=self._timeout)
        with httpx.Client(timeout=self._timeout) as client:
            return client.get(url, params=params)

    @staticmethod
    def _extract(barcode: str, item: dict) -> OpenPricesRecord | None:
        try:
            price = float(item.get("price"))
            currency = str(item.get("currency"))
            # Open Prices reports product_quantity in grams or millilitres
            # for the item being priced. When absent, the record is unusable
            # for a per-100g normalisation and we drop it.
            quantity = item.get("product_quantity") or item.get("quantity")
            if quantity is None:
                return None
            quantity = float(quantity)
            if quantity <= 0:
                return None
            per_100g = price / quantity * 100.0
            if per_100g < 0:
                return None

            date_str = item.get("date") or item.get("created")
            if not date_str:
                return None
            observed = _parse_date(date_str)
            if observed is None:
                return None

            ref = str(item.get("id") or item.get("price_id") or "")
            return OpenPricesRecord(
                barcode=barcode,
                price_per_100g=per_100g,
                currency_code=currency,
                observed_at=observed,
                external_ref=ref,
            )
        except (TypeError, ValueError):
            return None


def _parse_date(value: str) -> datetime | None:
    """Accept either an ISO date (YYYY-MM-DD) or ISO datetime; return UTC."""
    # ISO datetime first (with optional timezone)
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        pass
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
