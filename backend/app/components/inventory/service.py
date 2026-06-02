from __future__ import annotations

from datetime import UTC, date, datetime, time
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.components.food_database.models import FoodPrice
from app.components.inventory.models import FoodItem, InventoryEvent
from app.components.inventory.schemas import AddItemRequest, EventType, RelatedEntityType
from app.shared.auth import AuthContext
from app.shared.currency import DEFAULT_CURRENCY
from app.shared.exceptions import (
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
    ValidationFailedError,
)
from app.shared.uuid7 import uuid7

# Events that decrement remaining inventory. ``OTHER`` is recorded but does
# not affect the running balance — it is a free-form audit note.
_DECREMENTING_EVENTS: tuple[str, ...] = ("CONSUMED", "COOKED_INTO", "DISPOSED")

# All current event types are user-creatable; the set is kept as a separate
# constant so the public ``record_event`` API can validate input without
# leaking the schema-level CHECK constraint to callers.
_USER_CREATABLE_EVENTS: tuple[str, ...] = ("CONSUMED", "COOKED_INTO", "DISPOSED", "OTHER")


class InventoryService:
    # ----- adding items (PURCHASED) -----

    def add_items(
        self, db: Session, actor: AuthContext, payload: list[AddItemRequest]
    ) -> list[FoodItem]:
        # Currency snapshot: the application falls back to the family default
        # only when the caller supplies neither a currency_code nor a price.
        # When a price is present, ``currency_code`` MUST be set (CHECK
        # constraint enforces this at the DB level).
        family_currency, family_region = self._family_currency_region(db, actor.family_id)
        items: list[FoodItem] = []
        for entry in payload:
            currency_code = entry.currency_code or family_currency
            item = FoodItem(
                id=uuid7(),
                family_id=actor.family_id,
                food_type_id=entry.food_type_id,
                origin="PURCHASED",
                acquired_date=entry.acquired_date,
                initial_quantity=entry.initial_quantity,
                remaining_quantity=entry.initial_quantity,
                unit=entry.unit,
                cost=entry.cost,
                currency_code=currency_code,
                receipt_line_item=entry.receipt_line_item,
            )
            db.add(item)
            items.append(item)
            self._maybe_record_receipt_price(
                db, item, family_region=family_region
            )
        db.flush()
        return items

    def _maybe_record_receipt_price(
        self, db: Session, item: FoodItem, *, family_region: str | None
    ) -> None:
        """Denormalise a PURCHASED row into food_db.food_prices as a 'receipt' observation.

        Only fires when:
          - cost is set (a real price exists), AND
          - unit is 'grams' (per-100g normalisation is trivial). Other units
            (cup/tablespoon/teaspoon/serving) would require a StandardServing
            lookup to convert; out of scope for the initial pass.

        Idempotent against the unique constraint
        (food_type_id, source, family_id, currency_code, region_code, observed_at):
        if a row already exists for this exact key, we update price_per_100g
        and external_ref instead of inserting a duplicate.
        """
        if item.cost is None or item.currency_code is None:
            return
        if item.unit != "grams":
            return
        if item.initial_quantity <= 0:
            return

        per_100g = float(item.cost) / float(item.initial_quantity) * 100.0
        observed_at = datetime.combine(item.acquired_date, time.min, tzinfo=UTC)

        existing = db.scalar(
            select(FoodPrice).where(
                FoodPrice.food_type_id == item.food_type_id,
                FoodPrice.source == "receipt",
                FoodPrice.family_id == item.family_id,
                FoodPrice.currency_code == item.currency_code,
                (FoodPrice.region_code == family_region)
                if family_region is not None
                else FoodPrice.region_code.is_(None),
                FoodPrice.observed_at == observed_at,
            )
        )
        if existing is not None:
            existing.price_per_100g = per_100g
            existing.fetched_at = datetime.now(UTC)
            existing.external_ref = item.receipt_line_item
            return
        db.add(
            FoodPrice(
                id=uuid7(),
                food_type_id=item.food_type_id,
                source="receipt",
                family_id=item.family_id,
                currency_code=item.currency_code,
                region_code=family_region,
                price_per_100g=per_100g,
                observed_at=observed_at,
                external_ref=item.receipt_line_item,
            )
        )

    def create_prepared_dish_item(
        self,
        db: Session,
        actor: AuthContext,
        *,
        food_type_id: UUID,
        total_weight_grams: float,
        cost: float | None = None,
        currency_code: str | None = None,
        acquired_on: date | None = None,
    ) -> FoodItem:
        """Insert a food_items row for a newly prepared dish.

        Called by Recipe Management inside the request-scoped transaction.
        Per the Inventory contract there is no creation event — the row
        insert is itself the creation record. COOKED_INTO events against
        the source ingredients are recorded separately via
        ``record_event``. ``cost`` is the dish's COGS (sum of source
        ingredient cost shares); see Recipe Management's prepare_dish
        for the proration formula.
        """
        item = FoodItem(
            id=uuid7(),
            family_id=actor.family_id,
            food_type_id=food_type_id,
            origin="PREPARED",
            acquired_date=acquired_on or datetime.now(UTC).date(),
            initial_quantity=total_weight_grams,
            remaining_quantity=total_weight_grams,
            unit="grams",
            cost=cost,
            currency_code=currency_code,
        )
        db.add(item)
        db.flush()
        return item

    # ----- event log -----

    def record_event(
        self,
        db: Session,
        actor: AuthContext,
        *,
        food_item_id: UUID,
        event_type: EventType,
        quantity_affected: float,
        related_entity_type: RelatedEntityType | None = None,
        related_entity_id: UUID | None = None,
    ) -> InventoryEvent:
        if event_type not in _USER_CREATABLE_EVENTS:
            raise ValidationFailedError(
                f"Event type '{event_type}' cannot be created directly",
                {"event_type": event_type},
            )

        item = db.get(FoodItem, food_item_id)
        if item is None:
            raise ResourceNotFoundError("Food item not found")
        if item.family_id not in actor.user_family_ids:
            raise AuthorizationError("Food item belongs to another family")

        if event_type in _DECREMENTING_EVENTS:
            if quantity_affected > item.remaining_quantity + 1e-6:
                raise ValidationFailedError(
                    "Event quantity exceeds remaining inventory",
                    {
                        "food_item_id": str(food_item_id),
                        "remaining": float(item.remaining_quantity),
                        "requested": quantity_affected,
                    },
                )
            # Mutate the running balance in the same transaction as the
            # event insert. The audit log and the denormalized state stay
            # consistent because both writes commit together.
            item.remaining_quantity = float(item.remaining_quantity) - float(quantity_affected)

        event = InventoryEvent(
            id=uuid7(),
            food_item_id=item.id,
            family_id=item.family_id,
            event_type=event_type,
            quantity_affected=quantity_affected,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
        )
        db.add(event)
        db.flush()
        return event

    # ----- destructive corrections -----

    def delete_food_item(
        self, db: Session, actor: AuthContext, food_item_id: UUID
    ) -> None:
        """Hard-delete a food_items row plus all its inventory_events.

        This is a data-correction affordance for fixing erroneous entry,
        not a usage event — DISPOSED records that something existed and
        was thrown away, this pretends the row never existed at all.

        meal_items.food_item_id REFERENCES food_items(id) without an
        ON DELETE clause, so PostgreSQL's RESTRICT default blocks the
        delete if any meal logged consumption against this item. We
        translate that FK violation into a ConflictError telling the
        caller to delete the dependent meals first.
        """
        item = self.get_food_item(db, actor, food_item_id)
        db.execute(
            delete(InventoryEvent).where(
                InventoryEvent.food_item_id == food_item_id
            )
        )
        db.delete(item)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise ConflictError(
                "Item is referenced by logged meals; delete those meals first",
                {"food_item_id": str(food_item_id)},
            ) from exc

    # ----- queries -----

    def get_food_item(
        self, db: Session, actor: AuthContext, food_item_id: UUID
    ) -> FoodItem:
        item = db.get(FoodItem, food_item_id)
        if item is None:
            raise ResourceNotFoundError("Food item not found")
        if item.family_id not in actor.user_family_ids:
            raise AuthorizationError("Food item belongs to another family")
        return item

    def get_history(
        self, db: Session, actor: AuthContext, food_item_id: UUID
    ) -> list[InventoryEvent]:
        self.get_food_item(db, actor, food_item_id)
        return list(
            db.scalars(
                select(InventoryEvent)
                .where(InventoryEvent.food_item_id == food_item_id)
                .order_by(InventoryEvent.occurred_at)
            ).all()
        )

    def list_current_inventory(self, db: Session, actor: AuthContext) -> list[dict]:
        """Active inventory: items with stock remaining.

        Reads the denormalized ``remaining_quantity`` column directly. RLS
        constrains the result to families the user belongs to; the active
        family is filtered at the application layer.
        """
        rows = db.execute(
            select(
                FoodItem.id,
                FoodItem.food_type_id,
                FoodItem.remaining_quantity,
                FoodItem.unit,
                FoodItem.origin,
                FoodItem.acquired_date,
            )
            .where(
                FoodItem.family_id == actor.family_id,
                FoodItem.remaining_quantity > 0,
            )
        ).all()
        return [
            {
                "food_item_id": r.id,
                "food_type_id": r.food_type_id,
                "remaining_quantity": float(r.remaining_quantity),
                "unit": r.unit,
                "origin": r.origin,
                "acquired_date": r.acquired_date,
            }
            for r in rows
        ]

    def list_available_by_category(
        self, db: Session, actor: AuthContext, category_id: UUID
    ) -> list[dict]:
        """Return current inventory entries whose food_type is assigned
        to the given category *or any descendant* in the active family's
        taxonomy. The hierarchy expansion matches Categorization's own
        list_foods_in_category — listing "Meat" should surface the
        steak filed under Beef.
        """
        from app.components.categorization.models import FoodCategoryAssignment
        from app.components.categorization.service import CategorizationService

        subtree_ids = CategorizationService().subtree_category_ids(
            db, actor, category_id
        )

        category_food_types = (
            select(FoodCategoryAssignment.food_type_id)
            .where(
                FoodCategoryAssignment.family_id == actor.family_id,
                FoodCategoryAssignment.category_id.in_(subtree_ids),
            )
            .subquery()
        )

        rows = db.execute(
            select(
                FoodItem.id,
                FoodItem.food_type_id,
                FoodItem.remaining_quantity,
                FoodItem.unit,
                FoodItem.origin,
                FoodItem.acquired_date,
            )
            .join(
                category_food_types,
                category_food_types.c.food_type_id == FoodItem.food_type_id,
            )
            .where(
                FoodItem.family_id == actor.family_id,
                FoodItem.remaining_quantity > 0,
            )
        ).all()
        return [
            {
                "food_item_id": r.id,
                "food_type_id": r.food_type_id,
                "remaining_quantity": float(r.remaining_quantity),
                "unit": r.unit,
                "origin": r.origin,
                "acquired_date": r.acquired_date,
            }
            for r in rows
        ]

    # ----- internals -----

    def _family_currency(self, db: Session, family_id: UUID) -> str:
        currency, _ = self._family_currency_region(db, family_id)
        return currency

    def _family_currency_region(
        self, db: Session, family_id: UUID
    ) -> tuple[str, str | None]:
        """Return ``(currency_code, region_code)`` for the family.

        Falls back to the system default currency if the family record is
        missing; region is ``None`` in that case. Imported lazily to avoid
        a top-level import cycle.
        """
        from app.components.user.models import Family

        family = db.get(Family, family_id)
        if family is None:
            return DEFAULT_CURRENCY, None
        return family.currency_code, family.region_code


# Re-export for convenience in tests.
__all__ = ["InventoryService", "_DECREMENTING_EVENTS", "_USER_CREATABLE_EVENTS"]
