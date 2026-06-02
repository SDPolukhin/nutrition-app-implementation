from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConstraintIn(BaseModel):
    category_id: UUID
    min_fraction: float = Field(ge=0, le=1)
    max_fraction: float = Field(ge=0, le=1)
    is_required: bool = False

    @model_validator(mode="after")
    def _validate_range(self) -> "ConstraintIn":
        if self.max_fraction < self.min_fraction:
            raise ValueError("max_fraction must be >= min_fraction")
        return self


class ConstraintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    template_id: UUID
    category_id: UUID
    min_fraction: float
    max_fraction: float
    is_required: bool


class CreateTemplateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    instructions: str | None = None
    # Optional category the template (and every dish cooked from it) is
    # filed under. Must belong to the active family if set.
    category_id: UUID | None = None
    constraints: list[ConstraintIn] = Field(default_factory=list)


class UpdateTemplateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    instructions: str | None = None
    category_id: UUID | None = None
    constraints: list[ConstraintIn] | None = None


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_by_user_id: UUID
    family_id: UUID
    name: str
    instructions: str | None
    is_shared_with_family: bool
    category_id: UUID | None
    created_at: datetime
    constraints: list[ConstraintOut]


class IngredientIn(BaseModel):
    food_item_id: UUID
    quantity_grams: float = Field(gt=0)


class ValidateRequest(BaseModel):
    ingredients: list[IngredientIn] = Field(min_length=1)


class ConstraintViolation(BaseModel):
    category_id: UUID
    category_name: str | None = None
    actual_fraction: float
    min_fraction: float | None = None
    max_fraction: float | None = None
    is_required_missing: bool = False


class ValidateResponse(BaseModel):
    valid: bool
    violations: list[ConstraintViolation]


class PrepareRequest(BaseModel):
    ingredients: list[IngredientIn] = Field(min_length=1)
    total_weight_grams: float = Field(gt=0)


class NutritionPer100gOut(BaseModel):
    protein: int
    carbs: int
    fat: int
    calories: int


class PrepareResponse(BaseModel):
    food_type_id: UUID
    food_item_id: UUID
    name: str
    origin: str = "PREPARED"
    total_weight_grams: float
    nutrition_per_100g: NutritionPer100gOut


class ShareResponse(BaseModel):
    id: UUID
    is_shared_with_family: bool


class EnvelopeAssignmentOut(BaseModel):
    category_id: UUID
    fraction: float
    suggested_food_type_id: UUID
    suggested_food_name: str


class EnvelopeVertexOut(BaseModel):
    label: str
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    calories_per_100g: float
    cost_per_100g: float | None
    assignments: list[EnvelopeAssignmentOut]


class EnvelopeResponse(BaseModel):
    template_id: UUID
    currency_code: str
    vertices: list[EnvelopeVertexOut]
