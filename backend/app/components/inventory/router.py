from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.components.inventory.schemas import (
    AddItemsRequest,
    CurrentInventoryRow,
    EventOut,
    FoodItemOut,
    RecordEventRequest,
)
from app.components.inventory.service import InventoryService
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.post("/items", response_model=list[FoodItemOut], status_code=status.HTTP_201_CREATED)
def add_items(
    payload: AddItemsRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> list[FoodItemOut]:
    items = service.add_items(db, auth, payload.items)
    return [FoodItemOut.model_validate(i) for i in items]


@router.get("/items", response_model=list[CurrentInventoryRow])
def list_inventory(
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> list[CurrentInventoryRow]:
    return [CurrentInventoryRow(**r) for r in service.list_current_inventory(db, auth)]


@router.get("/items/{item_id}", response_model=FoodItemOut)
def get_item(
    item_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> FoodItemOut:
    return FoodItemOut.model_validate(service.get_food_item(db, auth, item_id))


@router.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_item(
    item_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> None:
    """Hard-delete a food_items row (data-correction). Distinct from
    DISPOSED, which is a usage event recording loss.
    """
    service.delete_food_item(db, auth, item_id)


@router.get("/items/{item_id}/history", response_model=list[EventOut])
def item_history(
    item_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> list[EventOut]:
    return [EventOut.model_validate(e) for e in service.get_history(db, auth, item_id)]


@router.post("/events", response_model=EventOut, status_code=status.HTTP_201_CREATED)
def record_event(
    payload: RecordEventRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> EventOut:
    event = service.record_event(
        db,
        auth,
        food_item_id=payload.food_item_id,
        event_type=payload.event_type,
        quantity_affected=payload.quantity_affected,
        related_entity_type=payload.related_entity_type,
        related_entity_id=payload.related_entity_id,
    )
    return EventOut.model_validate(event)


@router.get("/available", response_model=list[CurrentInventoryRow])
def list_available(
    category_id: UUID = Query(...),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: InventoryService = Depends(InventoryService),
) -> list[CurrentInventoryRow]:
    return [
        CurrentInventoryRow(**r)
        for r in service.list_available_by_category(db, auth, category_id)
    ]
