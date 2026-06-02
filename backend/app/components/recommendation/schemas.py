from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

MealType = Literal["breakfast", "lunch", "dinner", "snack"]
ItemType = Literal["food_type", "recipe"]


class SuggestionResponseRequest(BaseModel):
    food_a_id: UUID
    food_a_type: ItemType = "food_type"
    food_b_id: UUID
    food_b_type: ItemType = "food_type"
    chosen_food_id: UUID

    @model_validator(mode="after")
    def _validate_chosen(self) -> "SuggestionResponseRequest":
        if self.chosen_food_id not in (self.food_a_id, self.food_b_id):
            raise ValueError("chosen_food_id must equal food_a_id or food_b_id")
        return self


class SuggestionPairOut(BaseModel):
    food_a: dict
    food_b: dict
    pair_kind: Literal["bootstrap", "heuristic", "diverse_uncertain"] = "heuristic"


class PreferenceScoreOut(BaseModel):
    food_id: UUID
    preference_score: float


class MealBreakdown(BaseModel):
    protein: float
    carbs: float
    fat: float
    calories: float


class RecommendRequest(BaseModel):
    meal_type: MealType
    previous_meals_today: list[MealBreakdown] = Field(default_factory=list)


class RecipeInstantiationItem(BaseModel):
    category_id: UUID
    fraction: float
    suggested_food_type_id: UUID
    suggested_food_name: str


class MealComponentOut(BaseModel):
    model_config = ConfigDict(extra="ignore")

    food_type_id: UUID
    food_type: str
    quantity: float
    unit: Literal["g"] = "g"
    source: Literal["ranked", "novel"] = "ranked"
    in_inventory: bool = False
    # When the component is a recipe vertex, ``food_type_id`` is a
    # deterministic synthetic UUID (uuid5(template_id, vertex_label))
    # and these fields carry the underlying recipe context so the
    # frontend can render the suggested ingredient breakdown instead
    # of treating it as a plain food.
    recipe_template_id: UUID | None = None
    recipe_vertex_label: str | None = None
    recipe_instantiation: list[RecipeInstantiationItem] | None = None


class RecommendedMeal(BaseModel):
    components: list[MealComponentOut]
    totals: MealBreakdown
    total_cost: float
    preference_score: float
    deviations: dict


class RecommendResponse(BaseModel):
    currency: str  # ISO 4217; the family's currency, in which all `total_cost` values are denominated.
    recommendations: list[RecommendedMeal]


class FitResponse(BaseModel):
    total_items: int
    iterations: int
    regression_items: int | None = None


class RegressionDiagnosticOut(BaseModel):
    n_training_items: int
    r2_in_sample: float | None
    ridge_lambda: float
    feature_dim: int
    model_name: str
    last_fit_timestamp: str
