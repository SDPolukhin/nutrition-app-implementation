from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.components.food_database.models import (
    FoodPrice,
    FoodType,
    StandardServing,
)
from app.components.food_database.open_prices_client import OpenPricesClient
from app.components.food_database.openfoodfacts import OpenFoodFactsClient
from app.components.food_database.schemas import ServingLabel
from app.config import get_settings
from app.shared.auth import AuthContext
from app.shared.exceptions import (
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
    ValidationFailedError,
)
from app.shared.locale import DEFAULT_LOCALE
from app.shared.uuid7 import uuid7

logger = logging.getLogger(__name__)


class FoodDatabaseService:
    def __init__(
        self,
        openfoodfacts: OpenFoodFactsClient | None = None,
        open_prices: OpenPricesClient | None = None,
    ) -> None:
        self._openfoodfacts = openfoodfacts or OpenFoodFactsClient()
        self._open_prices = open_prices or OpenPricesClient()

    # ----- food types -----

    def search_by_name(self, db: Session, query: str, *, limit: int = 20) -> list[FoodType]:
        if not query:
            return []
        # pg_trgm similarity search; the index created in the migration
        # backs this query. For portability we use ILIKE here.
        like = f"%{query}%"
        return list(
            db.scalars(
                select(FoodType).where(FoodType.name.ilike(like)).order_by(FoodType.name).limit(limit)
            ).all()
        )

    def get_food_type(self, db: Session, food_type_id: UUID) -> FoodType:
        obj = db.get(FoodType, food_type_id)
        if obj is None:
            raise ResourceNotFoundError("Food type not found")
        return obj

    @staticmethod
    def localized_name(food: FoodType, locale: str = DEFAULT_LOCALE) -> str:
        """Return the food's name in the requested locale.

        Falls back to ``food.name`` when ``name_translations`` is NULL or
        does not carry the requested locale. ``name`` itself is always
        the canonical English form (and the value indexed by pg_trgm), so
        the fallback is always populated.
        """
        translations = food.name_translations
        if translations:
            value = translations.get(locale) or translations.get(DEFAULT_LOCALE)
            if value:
                return value
        return food.name

    def create_user_food_type(
        self,
        db: Session,
        actor: AuthContext,
        *,
        name: str,
        protein_per_100g: int,
        carbs_per_100g: int,
        fat_per_100g: int,
        calories_per_100g: int,
        barcode: str | None = None,
    ) -> FoodType:
        food = FoodType(
            id=uuid7(),
            name=name,
            protein_per_100g=protein_per_100g,
            carbs_per_100g=carbs_per_100g,
            fat_per_100g=fat_per_100g,
            calories_per_100g=calories_per_100g,
            source="user_created",
            barcode=barcode,
            created_by_family_id=actor.family_id,
        )
        db.add(food)
        db.flush()
        return food

    def update_user_food_type(
        self,
        db: Session,
        actor: AuthContext,
        food_type_id: UUID,
        *,
        name: str | None = None,
        protein_per_100g: int | None = None,
        carbs_per_100g: int | None = None,
        fat_per_100g: int | None = None,
        calories_per_100g: int | None = None,
        barcode: str | None = None,
    ) -> FoodType:
        """Mutate an editable food_type. Globals (created_by_family_id IS
        NULL) and prepared-dish stand-ins (recipe_template_id IS NOT NULL)
        are read-only — the former because they're shared, the latter
        because their macros are derived from a recipe and updated by
        Recipe Management instead.
        """
        food = self.get_food_type(db, food_type_id)
        if food.created_by_family_id is None:
            raise AuthorizationError("Global food types cannot be edited")
        if food.created_by_family_id != actor.family_id:
            raise AuthorizationError("Food type belongs to another family")
        if food.recipe_template_id is not None:
            raise ValidationFailedError(
                "Prepared-dish food types are managed by their recipe template",
                {"food_type_id": str(food_type_id)},
            )

        if name is not None:
            food.name = name
        if protein_per_100g is not None:
            food.protein_per_100g = protein_per_100g
        if carbs_per_100g is not None:
            food.carbs_per_100g = carbs_per_100g
        if fat_per_100g is not None:
            food.fat_per_100g = fat_per_100g
        if calories_per_100g is not None:
            food.calories_per_100g = calories_per_100g
        if barcode is not None:
            food.barcode = barcode or None
        db.flush()
        return food

    def create_prepared_dish(
        self,
        db: Session,
        actor: AuthContext,
        *,
        name: str,
        nutrition_per_100g: dict,
        recipe_template_id: UUID,
    ) -> FoodType:
        food = FoodType(
            id=uuid7(),
            name=name,
            protein_per_100g=int(round(nutrition_per_100g["protein"])),
            carbs_per_100g=int(round(nutrition_per_100g["carbs"])),
            fat_per_100g=int(round(nutrition_per_100g["fat"])),
            calories_per_100g=int(round(nutrition_per_100g["calories"])),
            source="prepared_dish",
            recipe_template_id=recipe_template_id,
            created_by_family_id=actor.family_id,
        )
        db.add(food)
        db.flush()
        return food

    def fork_as_family_override(
        self, db: Session, actor: AuthContext, food_type_id: UUID
    ) -> FoodType:
        """Clone a global food_type into a family-scoped copy the active
        family can edit.

        Use case: the OpenFoodFacts entry for a product is close but not
        right (label says one thing, the can in your hand says another),
        and the user wants to override macros / rename without affecting
        other families. Standard servings are copied too. Barcodes can
        coexist because the schema's UNIQUE (barcode, created_by_family_id)
        treats (barcode, NULL) and (barcode, family_id) as distinct.

        Family-owned rows and prepared-dish stand-ins are rejected — the
        former because there's nothing to fork (just call PATCH), the
        latter because their macros are derived from a recipe.
        """
        source = self.get_food_type(db, food_type_id)
        if source.created_by_family_id is not None:
            raise ConflictError(
                "Food type is already family-scoped; edit it directly",
                {"food_type_id": str(food_type_id)},
            )
        if source.recipe_template_id is not None:
            raise ValidationFailedError(
                "Prepared-dish food types cannot be forked",
                {"food_type_id": str(food_type_id)},
            )

        if source.barcode is not None:
            # Barcode-keyed dedup: refuse a second fork of the same product
            # for the same family — the existing override is what the
            # caller wants to edit.
            existing = db.scalar(
                select(FoodType).where(
                    FoodType.created_by_family_id == actor.family_id,
                    FoodType.barcode == source.barcode,
                )
            )
            if existing is not None:
                raise ConflictError(
                    "An override for this food already exists for the active family",
                    {"food_type_id": str(existing.id)},
                )

        copy = FoodType(
            id=uuid7(),
            name=source.name,
            name_translations=source.name_translations,
            protein_per_100g=source.protein_per_100g,
            carbs_per_100g=source.carbs_per_100g,
            fat_per_100g=source.fat_per_100g,
            calories_per_100g=source.calories_per_100g,
            source="user_created",
            barcode=source.barcode,
            created_by_family_id=actor.family_id,
        )
        db.add(copy)
        db.flush()

        for serving in self.list_servings(db, source.id):
            db.add(
                StandardServing(
                    id=uuid7(),
                    food_type_id=copy.id,
                    label=serving.label,
                    grams=serving.grams,
                    is_default=serving.is_default,
                    source="user_created",
                )
            )
        db.flush()
        return copy

    # ----- barcodes -----

    def lookup_barcode(self, db: Session, actor: AuthContext, barcode: str) -> FoodType | None:
        # Prefer family-specific entry, then any global entry.
        rows = db.scalars(
            select(FoodType)
            .where(FoodType.barcode == barcode)
            .order_by(
                desc((FoodType.created_by_family_id == actor.family_id)),
                FoodType.created_at,
            )
        ).all()
        if rows:
            food = rows[0]
            self._maybe_refresh_open_prices(db, food)
            return food

        data = self._openfoodfacts.lookup(barcode)
        if data is None:
            return None

        food = FoodType(
            id=uuid7(),
            name=data["name"],
            protein_per_100g=data["protein_per_100g"],
            carbs_per_100g=data["carbs_per_100g"],
            fat_per_100g=data["fat_per_100g"],
            calories_per_100g=data["calories_per_100g"],
            source="openfoodfacts",
            external_id=data.get("external_id"),
            barcode=barcode,
            created_by_family_id=None,
        )
        db.add(food)
        db.flush()

        serving_grams = data.get("serving_size_g")
        if serving_grams:
            db.add(
                StandardServing(
                    id=uuid7(),
                    food_type_id=food.id,
                    label="serving",
                    grams=float(serving_grams),
                    is_default=True,
                    source="openfoodfacts",
                )
            )
            db.flush()

        self._maybe_refresh_open_prices(db, food)
        return food

    def _maybe_refresh_open_prices(self, db: Session, food: FoodType) -> None:
        """Fetch Open Prices for this barcode when the cache is empty or stale.

        Stale = no `food_prices` row with `source='open_prices'` newer than
        `open_prices_ttl_days` ago. Failures are logged and swallowed —
        Open Prices is one source among three; the request still succeeds
        if it's unavailable.
        """
        if not food.barcode:
            return
        settings = get_settings()
        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.open_prices_ttl_days)
        latest = db.scalar(
            select(func.max(FoodPrice.fetched_at)).where(
                FoodPrice.food_type_id == food.id,
                FoodPrice.source == "open_prices",
            )
        )
        if latest is not None and latest >= cutoff:
            return

        try:
            records = self._open_prices.fetch_for_barcode(food.barcode)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Open Prices refresh failed for %s: %s", food.barcode, exc)
            return

        for record in records:
            existing = db.scalar(
                select(FoodPrice).where(
                    FoodPrice.food_type_id == food.id,
                    FoodPrice.source == "open_prices",
                    FoodPrice.family_id.is_(None),
                    FoodPrice.currency_code == record.currency_code,
                    FoodPrice.region_code.is_(None),
                    FoodPrice.observed_at == record.observed_at,
                )
            )
            if existing is not None:
                existing.price_per_100g = record.price_per_100g
                existing.fetched_at = datetime.now(timezone.utc)
                existing.external_ref = record.external_ref
                continue
            db.add(
                FoodPrice(
                    id=uuid7(),
                    food_type_id=food.id,
                    source="open_prices",
                    family_id=None,
                    currency_code=record.currency_code,
                    region_code=None,
                    price_per_100g=record.price_per_100g,
                    observed_at=record.observed_at,
                    external_ref=record.external_ref,
                )
            )
        db.flush()

    # ----- servings -----

    def list_servings(self, db: Session, food_type_id: UUID) -> list[StandardServing]:
        self.get_food_type(db, food_type_id)
        return list(
            db.scalars(
                select(StandardServing)
                .where(StandardServing.food_type_id == food_type_id)
                .order_by(StandardServing.label)
            ).all()
        )

    def add_serving(
        self,
        db: Session,
        food_type_id: UUID,
        *,
        label: ServingLabel,
        grams: float,
        is_default: bool = False,
    ) -> StandardServing:
        self.get_food_type(db, food_type_id)
        existing = db.scalar(
            select(StandardServing).where(
                StandardServing.food_type_id == food_type_id,
                StandardServing.label == label,
            )
        )
        if existing is not None:
            raise ConflictError(f"Serving '{label}' already defined")

        if is_default:
            self._clear_default(db, food_type_id)

        serving = StandardServing(
            id=uuid7(),
            food_type_id=food_type_id,
            label=label,
            grams=grams,
            is_default=is_default,
            source="user_created",
        )
        db.add(serving)
        db.flush()
        return serving

    def delete_serving(self, db: Session, food_type_id: UUID, serving_id: UUID) -> None:
        serving = db.get(StandardServing, serving_id)
        if serving is None or serving.food_type_id != food_type_id:
            raise ResourceNotFoundError("Serving not found")
        db.delete(serving)
        db.flush()

    def resolve_serving_grams(
        self, db: Session, food_type_id: UUID, label: ServingLabel
    ) -> float:
        """Return the weight in grams for the named serving on this food type.

        Called by the Nutrition component when logging meals in non-gram units.
        """
        row = db.scalar(
            select(StandardServing).where(
                StandardServing.food_type_id == food_type_id,
                StandardServing.label == label,
            )
        )
        if row is None:
            raise ValidationFailedError(
                f"No serving definition '{label}' for this food type",
                {"food_type_id": str(food_type_id), "label": label},
            )
        return row.grams

    # ----- nutrition queries -----

    def nutrition_per_100g(self, db: Session, food_type_id: UUID) -> dict:
        food = self.get_food_type(db, food_type_id)
        return {
            "protein": food.protein_per_100g,
            "carbs": food.carbs_per_100g,
            "fat": food.fat_per_100g,
            "calories": food.calories_per_100g,
        }

    def nutrition_for_serving(
        self, db: Session, food_type_id: UUID, label: ServingLabel
    ) -> dict:
        grams = self.resolve_serving_grams(db, food_type_id, label)
        base = self.nutrition_per_100g(db, food_type_id)
        factor = grams / 100.0
        return {
            "grams": grams,
            "protein": base["protein"] * factor,
            "carbs": base["carbs"] * factor,
            "fat": base["fat"] * factor,
            "calories": base["calories"] * factor,
        }

    # ----- internal -----

    def _clear_default(self, db: Session, food_type_id: UUID) -> None:
        current = db.scalar(
            select(StandardServing).where(
                StandardServing.food_type_id == food_type_id,
                StandardServing.is_default.is_(True),
            )
        )
        if current is not None:
            current.is_default = False
            db.flush()
