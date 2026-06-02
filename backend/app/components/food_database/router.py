from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.components.food_database.schemas import (
    AddServingRequest,
    CreateFoodTypeRequest,
    FoodTypeOut,
    NutritionPer100g,
    NutritionScaled,
    ServingLabel,
    ServingOut,
    UpdateFoodTypeRequest,
)
from app.components.food_database.dependencies import get_food_database_service
from app.components.food_database.service import FoodDatabaseService
from app.database import get_db
from app.middleware.auth import get_current_auth_context
from app.shared.auth import AuthContext
from app.shared.exceptions import ResourceNotFoundError
from app.shared.locale import get_locale

router = APIRouter(tags=["food-database"])


def _serialize(food, locale: str) -> FoodTypeOut:
    """Build a FoodTypeOut with the locale-resolved display name.

    ``FoodType.name`` is the canonical English form (also the pg_trgm
    search target). The wire response's ``name`` is locale-resolved via
    ``localized_name`` so the frontend doesn't need to know about
    ``name_translations``. The full translation dictionary still rides
    along for clients that want to render multiple languages.
    """
    return FoodTypeOut(
        id=food.id,
        name=FoodDatabaseService.localized_name(food, locale),
        name_translations=food.name_translations,
        protein_per_100g=food.protein_per_100g,
        carbs_per_100g=food.carbs_per_100g,
        fat_per_100g=food.fat_per_100g,
        calories_per_100g=food.calories_per_100g,
        source=food.source,
        external_id=food.external_id,
        barcode=food.barcode,
        created_by_family_id=food.created_by_family_id,
        recipe_template_id=food.recipe_template_id,
        created_at=food.created_at,
    )


@router.get("/foods", response_model=list[FoodTypeOut])
def search_foods(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
    locale: str = Depends(get_locale),
) -> list[FoodTypeOut]:
    return [_serialize(f, locale) for f in service.search_by_name(db, q, limit=limit)]


@router.get("/foods/{food_id}", response_model=FoodTypeOut)
def get_food(
    food_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
    locale: str = Depends(get_locale),
) -> FoodTypeOut:
    return _serialize(service.get_food_type(db, food_id), locale)


@router.post("/foods", response_model=FoodTypeOut, status_code=status.HTTP_201_CREATED)
def create_food(
    payload: CreateFoodTypeRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
    locale: str = Depends(get_locale),
) -> FoodTypeOut:
    food = service.create_user_food_type(
        db,
        auth,
        name=payload.name,
        protein_per_100g=payload.protein_per_100g,
        carbs_per_100g=payload.carbs_per_100g,
        fat_per_100g=payload.fat_per_100g,
        calories_per_100g=payload.calories_per_100g,
        barcode=payload.barcode,
    )
    return _serialize(food, locale)


@router.post(
    "/foods/{food_id}/fork",
    response_model=FoodTypeOut,
    status_code=status.HTTP_201_CREATED,
)
def fork_food(
    food_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
    locale: str = Depends(get_locale),
) -> FoodTypeOut:
    """Create a family-scoped editable copy of a global food type.
    Standard servings are copied. The caller can then PATCH the copy.
    """
    copy = service.fork_as_family_override(db, auth, food_id)
    return _serialize(copy, locale)


@router.patch("/foods/{food_id}", response_model=FoodTypeOut)
def update_food(
    food_id: UUID,
    payload: UpdateFoodTypeRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
    locale: str = Depends(get_locale),
) -> FoodTypeOut:
    food = service.update_user_food_type(
        db,
        auth,
        food_id,
        name=payload.name,
        protein_per_100g=payload.protein_per_100g,
        carbs_per_100g=payload.carbs_per_100g,
        fat_per_100g=payload.fat_per_100g,
        calories_per_100g=payload.calories_per_100g,
        barcode=payload.barcode,
    )
    return _serialize(food, locale)


@router.get("/foods/barcode/{barcode}", response_model=FoodTypeOut)
def lookup_barcode(
    barcode: str,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
    locale: str = Depends(get_locale),
) -> FoodTypeOut:
    food = service.lookup_barcode(db, auth, barcode)
    if food is None:
        raise ResourceNotFoundError("No food matches this barcode")
    return _serialize(food, locale)


@router.get("/foods/{food_id}/servings", response_model=list[ServingOut])
def list_servings(
    food_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
) -> list[ServingOut]:
    return [ServingOut.model_validate(s) for s in service.list_servings(db, food_id)]


@router.post(
    "/foods/{food_id}/servings",
    response_model=ServingOut,
    status_code=status.HTTP_201_CREATED,
)
def add_serving(
    food_id: UUID,
    payload: AddServingRequest,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
) -> ServingOut:
    serving = service.add_serving(
        db,
        food_id,
        label=payload.label,
        grams=payload.grams,
        is_default=payload.is_default,
    )
    return ServingOut.model_validate(serving)


@router.delete(
    "/foods/{food_id}/servings/{serving_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
)
def delete_serving(
    food_id: UUID,
    serving_id: UUID,
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
) -> None:
    service.delete_serving(db, food_id, serving_id)


@router.get("/foods/{food_id}/nutrition")
def get_nutrition(
    food_id: UUID,
    serving: ServingLabel | None = Query(default=None),
    auth: AuthContext = Depends(get_current_auth_context),
    db: Session = Depends(get_db),
    service: FoodDatabaseService = Depends(get_food_database_service),
) -> NutritionPer100g | NutritionScaled:
    if serving is None:
        return NutritionPer100g(**service.nutrition_per_100g(db, food_id))
    return NutritionScaled(**service.nutrition_for_serving(db, food_id, serving))
