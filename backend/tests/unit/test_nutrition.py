from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.components.nutrition.schemas import (
    GoalRequest,
    LogMealRequest,
    MealItemIn,
)


def test_goal_request_enforces_positive_targets() -> None:
    GoalRequest(protein_target=150, carbs_target=200, fat_target=60, calories_target=2000)
    with pytest.raises(ValidationError):
        GoalRequest(protein_target=0, carbs_target=200, fat_target=60, calories_target=2000)
    with pytest.raises(ValidationError):
        GoalRequest(protein_target=-10, carbs_target=200, fat_target=60, calories_target=2000)


def test_goal_request_upper_bounds() -> None:
    # Sanity caps to catch obvious unit mistakes (e.g., passing kg as g).
    with pytest.raises(ValidationError):
        GoalRequest(
            protein_target=2000, carbs_target=200, fat_target=60, calories_target=2000
        )


def test_log_meal_requires_at_least_one_item() -> None:
    with pytest.raises(ValidationError):
        LogMealRequest(
            meal_type="dinner",
            occurred_at=datetime(2026, 4, 24, 19, 0, tzinfo=timezone.utc),
            items=[],
        )


def test_log_meal_requires_valid_meal_type() -> None:
    with pytest.raises(ValidationError):
        LogMealRequest(
            meal_type="brunch",
            occurred_at=datetime(2026, 4, 24, 19, 0, tzinfo=timezone.utc),
            items=[MealItemIn(food_item_id=uuid4(), quantity_consumed=100, unit="grams")],
        )


def test_meal_item_rejects_non_positive_quantity() -> None:
    with pytest.raises(ValidationError):
        MealItemIn(food_item_id=uuid4(), quantity_consumed=0, unit="grams")


def test_meal_item_restricts_unit_vocabulary() -> None:
    MealItemIn(food_item_id=uuid4(), quantity_consumed=1, unit="cup")
    with pytest.raises(ValidationError):
        MealItemIn(food_item_id=uuid4(), quantity_consumed=1, unit="pinch")
