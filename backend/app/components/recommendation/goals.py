"""Daily-to-meal goal allocation.

Standard percentages per the spec (Mamerow 2014; Jakubowicz 2013;
Christie 2018). When previous meals are logged, the allocation for
the remaining meal is computed by subtraction with an expanded
tolerance band to allow flexibility (Tamiz 1998).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

MealType = Literal["breakfast", "lunch", "dinner", "snack"]


# Distribution percentages; snack is handled separately below.
ALLOCATION = {
    "breakfast": {"protein": 0.25, "carbs": 0.40, "fat": 0.33, "calories": 0.30},
    "lunch":     {"protein": 0.30, "carbs": 0.35, "fat": 0.33, "calories": 0.35},
    "dinner":    {"protein": 0.45, "carbs": 0.25, "fat": 0.34, "calories": 0.35},
}

# Snacks: small allowance — 10% of daily targets across all nutrients.
_SNACK_FRACTION = 0.10

# System-wide tolerance bands (± fraction of target).
TOLERANCE = {"protein": 0.20, "carbs": 0.25, "fat": 0.25, "calories": 0.15}


@dataclass(frozen=True)
class DailyGoal:
    protein: float
    carbs: float
    fat: float
    calories: float


@dataclass(frozen=True)
class MealTarget:
    protein: float
    carbs: float
    fat: float
    calories: float
    tolerances: dict  # per-nutrient absolute tolerance in same units

    def upper(self, nutrient: str) -> float:
        return getattr(self, nutrient) + self.tolerances[nutrient]

    def lower(self, nutrient: str) -> float:
        return max(0.0, getattr(self, nutrient) - self.tolerances[nutrient])


def allocate(
    goal: DailyGoal,
    meal_type: MealType,
    previous_meals: list[dict] | None = None,
) -> MealTarget:
    """Return the meal-level targets for the named meal.

    If previous meals are provided, use a dynamic subtraction (rolling
    horizon) with slightly expanded tolerances; otherwise use the static
    allocation percentages.
    """
    if meal_type == "snack":
        fractions = {k: _SNACK_FRACTION for k in ("protein", "carbs", "fat", "calories")}
    else:
        fractions = ALLOCATION[meal_type]

    static_target = {
        "protein": goal.protein * fractions["protein"],
        "carbs": goal.carbs * fractions["carbs"],
        "fat": goal.fat * fractions["fat"],
        "calories": goal.calories * fractions["calories"],
    }

    if not previous_meals:
        return MealTarget(
            protein=static_target["protein"],
            carbs=static_target["carbs"],
            fat=static_target["fat"],
            calories=static_target["calories"],
            tolerances={
                n: static_target[n] * TOLERANCE[n]
                for n in ("protein", "carbs", "fat", "calories")
            },
        )

    consumed = {"protein": 0.0, "carbs": 0.0, "fat": 0.0, "calories": 0.0}
    for meal in previous_meals:
        for k in consumed:
            consumed[k] += float(meal.get(k, 0) or 0)

    remaining = {
        "protein": max(0.0, goal.protein - consumed["protein"]),
        "carbs": max(0.0, goal.carbs - consumed["carbs"]),
        "fat": max(0.0, goal.fat - consumed["fat"]),
        "calories": max(0.0, goal.calories - consumed["calories"]),
    }

    # Tolerance: max(daily * 0.25, remaining * 0.35) per the spec.
    tolerances = {
        n: max(
            getattr(goal, n) * 0.25,
            remaining[n] * 0.35,
        )
        for n in ("protein", "carbs", "fat", "calories")
    }

    return MealTarget(
        protein=remaining["protein"],
        carbs=remaining["carbs"],
        fat=remaining["fat"],
        calories=remaining["calories"],
        tolerances=tolerances,
    )
