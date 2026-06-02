"""PriceService: aggregate price observations across sources, freshest wins.

Consumers (currently only Recommendation) call `get_prices_bulk` with a
list of food_type_ids and the active family's currency + region; the
service returns a `PriceObservation` per food_type (or `None` when no
source has data in the requested currency).

The hot path issues two SQL queries:
  1. SELECT from `food_prices` for receipt + open_prices observations
     (RLS scopes receipt rows to the caller's families automatically).
  2. SELECT from `external_category_prices` JOIN
     `food_type_external_category` for government observations. Missing
     mappings are filled in by the resolver lazily.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Sequence
from typing import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.components.food_database.category_resolver import ExternalCategoryResolver
from app.components.food_database.models import (
    ExternalCategoryPrice,
    FoodPrice,
    FoodType,
    FoodTypeExternalCategory,
)
from app.components.food_database.pricing import (
    PriceObservation,
    select_best,
)
from app.config import get_settings
from app.shared.auth import AuthContext

logger = logging.getLogger(__name__)

GOVERNMENT_SOURCES = ("usda_fmap", "eurostat_hicp", "rosstat")


class PriceService:
    def __init__(
        self,
        resolver: ExternalCategoryResolver | None = None,
    ) -> None:
        self._resolver = resolver or ExternalCategoryResolver()
        settings = get_settings()
        from datetime import timedelta
        self._tie_window = timedelta(days=settings.pricing_tie_window_days)

    def get_price(
        self,
        db: Session,
        food_type_id: UUID,
        *,
        currency: str,
        region: str | None,
        actor: AuthContext,
    ) -> PriceObservation | None:
        result = self.get_prices_bulk(
            db, [food_type_id], currency=currency, region=region, actor=actor
        )
        return result.get(food_type_id)

    def get_prices_bulk(
        self,
        db: Session,
        food_type_ids: Sequence[UUID],
        *,
        currency: str,
        region: str | None,
        actor: AuthContext,
    ) -> dict[UUID, PriceObservation | None]:
        if not food_type_ids:
            return {}

        observations: dict[UUID, list[PriceObservation]] = defaultdict(list)
        self._load_food_prices(
            db, food_type_ids, currency=currency, sink=observations
        )
        self._load_government_prices(
            db, food_type_ids, currency=currency, region=region, sink=observations
        )

        return {
            ft_id: select_best(
                observations.get(ft_id, []),
                currency=currency,
                tie_window=self._tie_window,
            )
            for ft_id in food_type_ids
        }

    # ----- internal -----

    def _load_food_prices(
        self,
        db: Session,
        food_type_ids: Sequence[UUID],
        *,
        currency: str,
        sink: dict[UUID, list[PriceObservation]],
    ) -> None:
        rows = db.execute(
            select(
                FoodPrice.food_type_id,
                FoodPrice.source,
                FoodPrice.currency_code,
                FoodPrice.price_per_100g,
                FoodPrice.observed_at,
            ).where(
                FoodPrice.food_type_id.in_(food_type_ids),
                FoodPrice.currency_code == currency,
            )
        ).all()
        for row in rows:
            sink[row.food_type_id].append(
                PriceObservation(
                    price_per_100g=float(row.price_per_100g),
                    currency_code=row.currency_code,
                    source=row.source,
                    observed_at=row.observed_at,
                )
            )

    def _load_government_prices(
        self,
        db: Session,
        food_type_ids: Sequence[UUID],
        *,
        currency: str,
        region: str | None,
        sink: dict[UUID, list[PriceObservation]],
    ) -> None:
        # Ensure every (food_type, source) pair has a cached resolution row.
        # Missing rows are resolved on demand; negative resolutions are cached
        # too so we don't re-run the embedding pipeline on every request.
        food_types = db.execute(
            select(FoodType).where(FoodType.id.in_(food_type_ids))
        ).scalars().all()
        cached_mappings = db.execute(
            select(
                FoodTypeExternalCategory.food_type_id,
                FoodTypeExternalCategory.source,
                FoodTypeExternalCategory.external_code,
                FoodTypeExternalCategory.resolution_model,
            ).where(FoodTypeExternalCategory.food_type_id.in_(food_type_ids))
        ).all()
        cached_keys = {
            (m.food_type_id, m.source): m for m in cached_mappings
        }

        # Resolve any (food_type, government_source) pair that's not cached.
        resolved: dict[tuple[UUID, str], str | None] = {}
        for ft in food_types:
            for source in GOVERNMENT_SOURCES:
                cached = cached_keys.get((ft.id, source))
                if cached is None:
                    mapping = self._resolver.resolve(db, ft, source)
                    resolved[(ft.id, source)] = mapping.external_code
                else:
                    resolved[(ft.id, source)] = cached.external_code

        # Group external_codes per source for batched price lookup.
        codes_by_source: dict[str, set[str]] = defaultdict(set)
        for (_, source), code in resolved.items():
            if code is not None:
                codes_by_source[source].add(code)

        # Build (source, external_code) → most-recent government price.
        # We only need the freshest observation per (source, external_code, region)
        # because `select_best` will pick across sources anyway.
        if not codes_by_source:
            return
        prices_by_key: dict[tuple[str, str], PriceObservation] = {}
        for source, codes in codes_by_source.items():
            for ec in self._fetch_external_prices(
                db, source=source, external_codes=codes,
                currency=currency, region=region,
            ):
                key = (source, ec.external_code)
                cur = prices_by_key.get(key)
                if cur is None or ec.observed_at > cur.observed_at:
                    prices_by_key[key] = PriceObservation(
                        price_per_100g=float(ec.price_per_100g),
                        currency_code=ec.currency_code,
                        source=source,  # type: ignore[arg-type]
                        observed_at=ec.observed_at,
                    )

        for (ft_id, source), code in resolved.items():
            if code is None:
                continue
            price = prices_by_key.get((source, code))
            if price is not None:
                sink[ft_id].append(price)

    def _fetch_external_prices(
        self,
        db: Session,
        *,
        source: str,
        external_codes: Iterable[str],
        currency: str,
        region: str | None,
    ) -> list[ExternalCategoryPrice]:
        """Pull the freshest observation per external_code, walking region granularity.

        For each external_code we look up rows in this preference order:
          1. Exact match on `region` (e.g. 'US-NE', 'DE-BY')
          2. The country prefix of `region` (e.g. 'US', 'DE') — this catches
             sources that publish at country granularity (Eurostat) when the
             family is configured with a subdivision.
          3. Country-wide rows (`region_code IS NULL`).

        When `region` is None, steps 1 and 2 are skipped.
        """
        country_prefix = (
            region.split("-", 1)[0] if region and "-" in region else None
        )
        # If the family's region is itself just a country code (e.g. 'DE'),
        # step 1 already covers it; no separate prefix lookup needed.

        regional: list[ExternalCategoryPrice] = []
        prefix_rows: list[ExternalCategoryPrice] = []
        if region is not None:
            regional = db.execute(
                select(ExternalCategoryPrice).where(
                    ExternalCategoryPrice.source == source,
                    ExternalCategoryPrice.external_code.in_(external_codes),
                    ExternalCategoryPrice.currency_code == currency,
                    ExternalCategoryPrice.region_code == region,
                )
            ).scalars().all()
            if country_prefix is not None and country_prefix != region:
                prefix_rows = db.execute(
                    select(ExternalCategoryPrice).where(
                        ExternalCategoryPrice.source == source,
                        ExternalCategoryPrice.external_code.in_(external_codes),
                        ExternalCategoryPrice.currency_code == currency,
                        ExternalCategoryPrice.region_code == country_prefix,
                    )
                ).scalars().all()
        country_wide = db.execute(
            select(ExternalCategoryPrice).where(
                ExternalCategoryPrice.source == source,
                ExternalCategoryPrice.external_code.in_(external_codes),
                ExternalCategoryPrice.currency_code == currency,
                ExternalCategoryPrice.region_code.is_(None),
            )
        ).scalars().all()

        # Walk granularity narrow → broad, keeping the narrowest match per code.
        result: list[ExternalCategoryPrice] = []
        seen: set[str] = set()
        for tier in (regional, prefix_rows, country_wide):
            for row in tier:
                if row.external_code in seen:
                    continue
                seen.add(row.external_code)
                result.append(row)
        return result
