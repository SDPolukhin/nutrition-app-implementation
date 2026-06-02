from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ServingLabel = Literal["cup", "tablespoon", "teaspoon", "serving"]
FoodSource = Literal["openfoodfacts", "user_created", "prepared_dish", "seed"]


class NutritionPer100g(BaseModel):
    protein: int = Field(ge=0)
    carbs: int = Field(ge=0)
    fat: int = Field(ge=0)
    calories: int = Field(ge=0)


class NutritionScaled(BaseModel):
    grams: float
    protein: float
    carbs: float
    fat: float
    calories: float


class FoodTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    # ``name`` is the locale-resolved display name. Routers pass the
    # request's resolved locale into the service so this field is already
    # localized when it reaches the wire. The full translation dictionary
    # rides along in ``name_translations`` for clients that want to render
    # multiple languages from one response.
    name: str
    name_translations: dict[str, str] | None = None
    protein_per_100g: int
    carbs_per_100g: int
    fat_per_100g: int
    calories_per_100g: int
    source: FoodSource
    external_id: str | None
    barcode: str | None
    created_by_family_id: UUID | None
    recipe_template_id: UUID | None
    created_at: datetime


class CreateFoodTypeRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    protein_per_100g: int = Field(ge=0, le=100)
    carbs_per_100g: int = Field(ge=0, le=100)
    fat_per_100g: int = Field(ge=0, le=100)
    calories_per_100g: int = Field(ge=0, le=2000)
    barcode: str | None = None


class UpdateFoodTypeRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    protein_per_100g: int | None = Field(default=None, ge=0, le=100)
    carbs_per_100g: int | None = Field(default=None, ge=0, le=100)
    fat_per_100g: int | None = Field(default=None, ge=0, le=100)
    calories_per_100g: int | None = Field(default=None, ge=0, le=2000)
    barcode: str | None = None


class ServingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    food_type_id: UUID
    label: ServingLabel
    grams: float
    is_default: bool
    source: str


class AddServingRequest(BaseModel):
    label: ServingLabel
    grams: float = Field(gt=0, le=5000)
    is_default: bool = False
