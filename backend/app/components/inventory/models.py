from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

UNITS = ("grams", "cup", "tablespoon", "teaspoon", "serving")
ORIGINS = ("PURCHASED", "PREPARED", "MANUAL")
EVENT_TYPES = ("CONSUMED", "COOKED_INTO", "DISPOSED", "OTHER")


class FoodItem(Base):
    __tablename__ = "food_items"
    __table_args__ = (
        CheckConstraint("initial_quantity > 0", name="food_items_initial_qty_positive"),
        CheckConstraint("remaining_quantity >= 0", name="food_items_remaining_nonneg"),
        CheckConstraint(
            "remaining_quantity <= initial_quantity",
            name="food_items_remaining_le_initial",
        ),
        CheckConstraint(
            "unit IN ('grams', 'cup', 'tablespoon', 'teaspoon', 'serving')",
            name="food_items_unit_check",
        ),
        CheckConstraint(
            "origin IN ('PURCHASED', 'PREPARED', 'MANUAL')",
            name="food_items_origin_check",
        ),
        CheckConstraint(
            "cost IS NULL OR currency_code IS NOT NULL",
            name="food_items_currency_required_with_price",
        ),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    family_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.families.id"), nullable=False
    )
    food_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("food_db.food_types.id"), nullable=False
    )
    origin: Mapped[str] = mapped_column(String, nullable=False)
    acquired_date: Mapped[date] = mapped_column(Date, nullable=False)
    initial_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String, nullable=False)
    cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    receipt_line_item: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class InventoryEvent(Base):
    __tablename__ = "inventory_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('CONSUMED', 'COOKED_INTO', 'DISPOSED', 'OTHER')",
            name="inventory_events_type_check",
        ),
        CheckConstraint(
            "related_entity_type IN ('meal', 'food_item') OR related_entity_type IS NULL",
            name="inventory_events_related_entity_type_check",
        ),
        CheckConstraint("quantity_affected > 0", name="inventory_events_qty_positive"),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    food_item_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventory.food_items.id"),
        nullable=False,
    )
    family_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.families.id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String, nullable=False)
    quantity_affected: Mapped[float] = mapped_column(Float, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    related_entity_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    related_entity_type: Mapped[str | None] = mapped_column(String, nullable=True)
