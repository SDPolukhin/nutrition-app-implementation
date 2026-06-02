from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.currency import CURRENCY_PATTERN

Unit = Literal["grams", "cup", "tablespoon", "teaspoon", "serving"]
EventType = Literal["CONSUMED", "COOKED_INTO", "DISPOSED", "OTHER"]
Origin = Literal["PURCHASED", "PREPARED", "MANUAL"]
RelatedEntityType = Literal["meal", "food_item"]


class AddItemRequest(BaseModel):
    food_type_id: UUID
    acquired_date: date
    initial_quantity: float = Field(gt=0)
    unit: Unit
    cost: float | None = Field(default=None, ge=0)
    currency_code: str | None = Field(default=None, pattern=CURRENCY_PATTERN)
    receipt_line_item: str | None = None


class AddItemsRequest(BaseModel):
    items: list[AddItemRequest] = Field(min_length=1, max_length=500)


class FoodItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    family_id: UUID
    food_type_id: UUID
    origin: Origin
    acquired_date: date
    initial_quantity: float
    remaining_quantity: float
    unit: Unit
    cost: float | None
    currency_code: str | None
    receipt_line_item: str | None
    created_at: datetime


class CurrentInventoryRow(BaseModel):
    food_item_id: UUID
    food_type_id: UUID
    remaining_quantity: float
    unit: Unit
    origin: Origin
    acquired_date: date


class RecordEventRequest(BaseModel):
    food_item_id: UUID
    event_type: EventType
    quantity_affected: float = Field(gt=0)
    related_entity_type: RelatedEntityType | None = None
    related_entity_id: UUID | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    food_item_id: UUID
    family_id: UUID
    event_type: EventType
    quantity_affected: float
    occurred_at: datetime
    related_entity_id: UUID | None
    related_entity_type: RelatedEntityType | None
