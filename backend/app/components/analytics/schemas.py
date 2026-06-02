from __future__ import annotations

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DateRange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date


class CostByCategoryEntry(BaseModel):
    # category_id is null on the "uncategorized" pseudo-row. parent_category_id
    # is null on roots and on the uncategorized row. The frontend uses these
    # to build a hierarchical drill-down chart.
    category_id: UUID | None = None
    parent_category_id: UUID | None = None
    name: str
    total_cost: float
    percentage: float


class CostByCategoryResponse(BaseModel):
    categories: list[CostByCategoryEntry]
    total_cost: float


class NutritionByCategoryEntry(BaseModel):
    # Same pattern as CostByCategoryEntry: category_id is null on the
    # synthetic "Uncategorized" row; parent_category_id is null on roots
    # and on Uncategorized. The frontend uses these to drill into the
    # category hierarchy across all macro charts simultaneously.
    category_id: UUID | None = None
    parent_category_id: UUID | None = None
    name: str
    protein: float
    carbs: float
    fat: float
    calories: float


class NutritionByCategoryResponse(BaseModel):
    categories: list[NutritionByCategoryEntry]


class CategoryFoodEntry(BaseModel):
    """Per-food breakdown within a single category (or the uncategorized
    bucket). Returned by ``/dashboards/category-foods``, used by the
    "info" affordance on the analytics legend so a user can drill from a
    category slice down to the foods driving it. ``meal_count`` is the
    number of distinct meals in which the food was consumed during the
    window; ``total_cost`` only reflects purchases acquired within the
    window so the contribution number stays consistent with the donut.
    """

    food_type_id: UUID
    food_name: str
    total_cost: float
    total_protein: float
    total_carbs: float
    total_fat: float
    total_calories: float
    meal_count: int


class CategoryFoodsResponse(BaseModel):
    foods: list[CategoryFoodEntry]


class WasteRateCategoryEntry(BaseModel):
    category: str
    waste_rate: float


class WasteRateResponse(BaseModel):
    overall_waste_rate: float
    by_category: list[WasteRateCategoryEntry]


class CostEfficiencyFoodEntry(BaseModel):
    food: str
    cost_per_gram_protein: float


class CostEfficiencyResponse(BaseModel):
    cost_per_calorie: float
    cost_per_gram_protein: float
    by_food: list[CostEfficiencyFoodEntry]


class WeeklyTrendPoint(BaseModel):
    week_start: date
    value: float


class WeeklyTrendResponse(BaseModel):
    metric: str
    weeks: list[WeeklyTrendPoint]


TrendMetric = Literal["total_cost", "total_calories", "meal_count"]

# `recipes` aggregates prepared dishes under their own (recipe-template)
# category; `ingredients` walks them through COOKED_INTO to leaf raw
# ingredients and reattributes the shares.
BreakdownMode = Literal["recipes", "ingredients"]
