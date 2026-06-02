from __future__ import annotations

from app.components.recommendation.goals import ALLOCATION, DailyGoal, allocate


def test_dinner_allocation_matches_spec() -> None:
    goal = DailyGoal(protein=150, carbs=200, fat=60, calories=2000)
    target = allocate(goal, "dinner")
    assert abs(target.protein - 150 * 0.45) < 1e-9
    assert abs(target.carbs - 200 * 0.25) < 1e-9
    assert abs(target.fat - 60 * 0.34) < 1e-9
    assert abs(target.calories - 2000 * 0.35) < 1e-9


def test_breakfast_allocation_front_loads_carbs() -> None:
    goal = DailyGoal(protein=150, carbs=200, fat=60, calories=2000)
    target = allocate(goal, "breakfast")
    assert target.carbs > target.protein  # front-loaded carbs


def test_dynamic_allocation_subtracts_previous_meals() -> None:
    goal = DailyGoal(protein=150, carbs=200, fat=60, calories=2000)
    previous = [
        {"protein": 30, "carbs": 45, "fat": 15, "calories": 420},
        {"protein": 40, "carbs": 50, "fat": 18, "calories": 480},
    ]
    target = allocate(goal, "dinner", previous)
    assert target.protein == 150 - 30 - 40
    assert target.carbs == 200 - 45 - 50
    assert target.calories == 2000 - 420 - 480


def test_dynamic_allocation_never_negative() -> None:
    goal = DailyGoal(protein=50, carbs=50, fat=50, calories=500)
    previous = [{"protein": 100, "carbs": 100, "fat": 100, "calories": 1000}]
    target = allocate(goal, "dinner", previous)
    assert target.protein == 0
    assert target.carbs == 0
    assert target.fat == 0
    assert target.calories == 0


def test_tolerance_bands_are_reasonable() -> None:
    goal = DailyGoal(protein=150, carbs=200, fat=60, calories=2000)
    static = allocate(goal, "dinner")
    # Spec: ±20% for protein, ±25% carbs/fat, ±15% calories.
    assert static.tolerances["protein"] == static.protein * 0.20
    assert static.tolerances["carbs"] == static.carbs * 0.25
    assert static.tolerances["calories"] == static.calories * 0.15


def test_static_allocation_sums_to_one_on_calories() -> None:
    cals = sum(ALLOCATION[m]["calories"] for m in ("breakfast", "lunch", "dinner"))
    assert abs(cals - 1.0) < 1e-9


def test_snack_uses_reduced_fraction() -> None:
    goal = DailyGoal(protein=100, carbs=200, fat=50, calories=2000)
    target = allocate(goal, "snack")
    # Snack should be the smallest of any meal.
    dinner = allocate(goal, "dinner")
    assert target.calories < dinner.calories
    assert target.protein < dinner.protein
