from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MealType = Literal["breakfast", "lunch", "dinner", "snack"]
Unit = Literal["grams", "cup", "tablespoon", "teaspoon", "serving"]


class GoalRequest(BaseModel):
    protein_target: int = Field(gt=0, le=1000)
    carbs_target: int = Field(gt=0, le=2000)
    fat_target: int = Field(gt=0, le=500)
    calories_target: int = Field(gt=0, le=10000)


class GoalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    protein_target: int
    carbs_target: int
    fat_target: int
    calories_target: int
    updated_at: datetime


class MealItemIn(BaseModel):
    food_item_id: UUID
    quantity_consumed: float = Field(gt=0)
    unit: Unit


class LogMealRequest(BaseModel):
    meal_type: MealType
    occurred_at: datetime
    notes: str | None = None
    items: list[MealItemIn] = Field(min_length=1, max_length=50)


class MealItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    meal_id: UUID
    food_item_id: UUID
    quantity_consumed: float
    unit: Unit
    quantity_grams: float


class MealOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    meal_type: MealType
    occurred_at: datetime
    notes: str | None
    created_at: datetime


class MealWithItems(MealOut):
    items: list[MealItemOut]


class DailyIntakeOut(BaseModel):
    date: date
    total_protein: float
    total_carbs: float
    total_fat: float
    total_calories: float
    meal_count: int


class IntakeSummary(BaseModel):
    start_date: date
    end_date: date
    days: list[DailyIntakeOut]
    avg_protein: float
    avg_carbs: float
    avg_fat: float
    avg_calories: float
