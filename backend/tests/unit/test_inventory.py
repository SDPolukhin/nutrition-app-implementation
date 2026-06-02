from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.components.inventory.schemas import (
    AddItemRequest,
    AddItemsRequest,
    RecordEventRequest,
)
from app.components.inventory.service import (
    _DECREMENTING_EVENTS,
    _USER_CREATABLE_EVENTS,
)


def test_event_type_ownership_contracts() -> None:
    # PURCHASED is no longer an event type at all — the food_items row
    # insert is itself the creation record per the inventory contract.
    assert "PURCHASED" not in _USER_CREATABLE_EVENTS
    assert "PURCHASED" not in _DECREMENTING_EVENTS

    # All current event types are user-creatable via record_event.
    assert "CONSUMED" in _USER_CREATABLE_EVENTS
    assert "COOKED_INTO" in _USER_CREATABLE_EVENTS
    assert "DISPOSED" in _USER_CREATABLE_EVENTS
    assert "OTHER" in _USER_CREATABLE_EVENTS

    # CONSUMED / COOKED_INTO / DISPOSED decrement remaining inventory.
    # OTHER is a free-form audit note and does not affect the balance.
    assert "OTHER" not in _DECREMENTING_EVENTS
    for ev in ("CONSUMED", "COOKED_INTO", "DISPOSED"):
        assert ev in _DECREMENTING_EVENTS


def test_add_item_requires_positive_quantity() -> None:
    AddItemRequest(
        food_type_id=uuid4(),
        acquired_date=date(2026, 4, 24),
        initial_quantity=500,
        unit="grams",
    )
    with pytest.raises(ValidationError):
        AddItemRequest(
            food_type_id=uuid4(),
            acquired_date=date(2026, 4, 24),
            initial_quantity=0,
            unit="grams",
        )
    with pytest.raises(ValidationError):
        AddItemRequest(
            food_type_id=uuid4(),
            acquired_date=date(2026, 4, 24),
            initial_quantity=-5,
            unit="grams",
        )


def test_add_item_restricts_unit_vocabulary() -> None:
    with pytest.raises(ValidationError):
        AddItemRequest(
            food_type_id=uuid4(),
            acquired_date=date(2026, 4, 24),
            initial_quantity=1,
            unit="pinch",
        )


def test_add_items_request_rejects_empty() -> None:
    with pytest.raises(ValidationError):
        AddItemsRequest(items=[])


def test_record_event_schema_accepts_valid_shape() -> None:
    RecordEventRequest(
        food_item_id=uuid4(),
        event_type="CONSUMED",
        quantity_affected=150,
        related_entity_type="meal",
        related_entity_id=uuid4(),
    )


def test_record_event_schema_rejects_non_positive_quantity() -> None:
    with pytest.raises(ValidationError):
        RecordEventRequest(
            food_item_id=uuid4(), event_type="CONSUMED", quantity_affected=0
        )


def test_record_event_schema_rejects_unknown_event_type() -> None:
    with pytest.raises(ValidationError):
        RecordEventRequest(
            food_item_id=uuid4(), event_type="EATEN", quantity_affected=10
        )


def test_record_event_schema_rejects_purchased() -> None:
    # PURCHASED is no longer a valid event type — the food_items row insert
    # is itself the creation record. Callers should never send PURCHASED.
    with pytest.raises(ValidationError):
        RecordEventRequest(
            food_item_id=uuid4(), event_type="PURCHASED", quantity_affected=10
        )


def test_record_event_schema_rejects_unknown_related_entity_type() -> None:
    with pytest.raises(ValidationError):
        RecordEventRequest(
            food_item_id=uuid4(),
            event_type="CONSUMED",
            quantity_affected=10,
            related_entity_type="purchase",
        )


def test_add_item_accepts_currency_code() -> None:
    item = AddItemRequest(
        food_type_id=uuid4(),
        acquired_date=date(2026, 4, 26),
        initial_quantity=500,
        unit="grams",
        purchase_price=3.98,
        currency_code="EUR",
    )
    assert item.currency_code == "EUR"


def test_add_item_currency_code_optional() -> None:
    # Omitting currency_code is valid; the inventory service falls back to
    # the family's stored default at write time.
    item = AddItemRequest(
        food_type_id=uuid4(),
        acquired_date=date(2026, 4, 26),
        initial_quantity=500,
        unit="grams",
    )
    assert item.currency_code is None


def test_add_item_rejects_malformed_currency_code() -> None:
    with pytest.raises(ValidationError):
        AddItemRequest(
            food_type_id=uuid4(),
            acquired_date=date(2026, 4, 26),
            initial_quantity=500,
            unit="grams",
            currency_code="eur",  # lowercase rejected
        )
