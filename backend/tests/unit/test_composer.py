"""Pure-logic tests for the MILP meal composer.

Each test builds a small candidate pool by hand and checks the
composer's behaviour against deterministic expectations. No DB, no
fixtures, no mocks — the composer is a pure function over dataclasses.
"""
from __future__ import annotations

from uuid import uuid4

from app.components.recommendation.composer import (
    Candidate,
    ComposedMeal,
    aggregate_preference_percentile,
    compose_meal,
)
from app.components.recommendation.goals import MealTarget


def _target(**overrides) -> MealTarget:
    defaults = {"protein": 67.5, "carbs": 50.0, "fat": 20.4, "calories": 700.0}
    defaults.update(overrides)
    return MealTarget(
        **defaults,
        tolerances={"protein": 13.5, "carbs": 12.5, "fat": 5.1, "calories": 105.0},
    )


def _cand(
    name: str,
    *,
    protein: float = 0.0,
    carbs: float = 0.0,
    fat: float = 0.0,
    calories: float | None = None,
    cost: float = 1.0,
    mu: float = 0.0,
) -> Candidate:
    # Atwater-style calorie estimate when not specified, so meals
    # constructed from these fixtures stay plausible.
    if calories is None:
        calories = 4 * protein + 4 * carbs + 9 * fat
    return Candidate(
        food_type_id=uuid4(),
        name=name,
        protein_per_100g=protein,
        carbs_per_100g=carbs,
        fat_per_100g=fat,
        calories_per_100g=calories,
        cost_per_100g=cost,
        mu=mu,
    )


def _by_name(meal: ComposedMeal) -> dict[str, float]:
    return {c.name: c.grams for c in meal.components}


def test_returns_empty_when_no_candidates() -> None:
    assert compose_meal([], _target()) == []


def test_picks_high_preference_protein_over_low() -> None:
    low = _cand("Tofu", protein=20, mu=-1.0)
    high = _cand("Chicken", protein=30, mu=1.0)
    meals = compose_meal([low, high], _target(), num_alternatives=1)
    assert len(meals) == 1
    names = _by_name(meals[0])
    assert "Chicken" in names
    assert "Tofu" not in names


def test_chicken_beats_chips_at_protein_stage_despite_higher_mu_for_chips() -> None:
    """Regression for the bucket-removal: chips win nothing-special
    objectives, but at the protein stage chicken should dominate because
    chips' protein density is tiny — driving a large undershoot slack
    that overpowers the μ reward.
    """
    chips = _cand("Chips", protein=6, carbs=53, fat=35, mu=1.0)
    chicken = _cand("Chicken", protein=30, fat=3, mu=0.4)
    meals = compose_meal([chips, chicken], _target(), num_alternatives=1)
    assert len(meals) == 1
    names = _by_name(meals[0])
    assert "Chicken" in names


def test_multi_nutrient_food_reduces_downstream_carb_budget() -> None:
    """Lentils picked at the protein stage should subtract their carb
    contribution from the carbs budget, so the carbs stage either
    picks a smaller portion of rice or skips entirely.
    """
    lentils = _cand("Lentils", protein=25, carbs=60, fat=1, mu=1.5)
    rice = _cand("Rice", protein=7, carbs=77, fat=1, mu=0.5)
    chicken = _cand("Chicken", protein=30, fat=3, mu=0.0)
    # Lentils win protein (high μ + good density).
    meals = compose_meal([lentils, rice, chicken], _target(), num_alternatives=1)
    assert len(meals) == 1
    grams = _by_name(meals[0])
    assert "Lentils" in grams
    if "Rice" in grams:
        # Carbs target is 50g, lentils contribute roughly 60% of their
        # mass as carbs. A reasonable lentil portion already supplies a
        # large share of the carbs budget, so rice — if picked — must be
        # a small serving (well under what it would be without lentils).
        assert grams["Rice"] < 100.0


def test_alternatives_have_distinct_protein_anchors() -> None:
    a = _cand("Chicken", protein=30, mu=1.0)
    b = _cand("Tofu", protein=20, mu=0.5)
    c = _cand("Salmon", protein=22, fat=13, mu=0.2)
    meals = compose_meal([a, b, c], _target(), num_alternatives=3)
    # At least two distinct proteins across the alternatives. (The
    # MILP may skip an alternative if no remaining protein is a viable
    # pick; we don't require all three.)
    protein_picks = [m.components[0].name for m in meals if m.components]
    assert len(set(protein_picks)) >= 2


def test_calorie_ceiling_respected() -> None:
    # 700 ± 105 = max 805 kcal.
    chicken = _cand("Chicken", protein=30, fat=3, mu=1.0)
    rice = _cand("Rice", carbs=77, fat=1, protein=7, mu=0.8)
    oil = _cand("Olive oil", fat=100, mu=0.5)
    meals = compose_meal([chicken, rice, oil], _target(), num_alternatives=1)
    assert len(meals) == 1
    assert meals[0].total_calories <= 805 + 1e-3


def test_stage_skipped_when_budget_already_low() -> None:
    """If the fat budget after protein + carbs is < 2g (threshold),
    the fat stage skips and no fat component is added."""
    chicken = _cand("Chicken", protein=30, fat=3, mu=1.0)
    rice = _cand("Rice", carbs=77, fat=1, protein=7, mu=0.5)
    # No high-fat candidate offered, but the chicken already brings
    # ~9g of fat at a 300g serving; with a small target the fat stage
    # should skip.
    target = MealTarget(
        protein=67.5,
        carbs=50.0,
        fat=4.0,
        calories=700.0,
        tolerances={"protein": 13.5, "carbs": 12.5, "fat": 1.0, "calories": 105.0},
    )
    meals = compose_meal([chicken, rice], target, num_alternatives=1)
    assert len(meals) == 1
    fat_picks = [c for c in meals[0].components if c.primary_nutrient == "fat"]
    assert fat_picks == []


def test_missing_price_does_not_drop_candidate() -> None:
    # Sole candidate has unknown price (+inf); composer must still
    # produce a meal, treating the price as a large finite penalty.
    chicken = _cand("Chicken", protein=30, mu=1.0, cost=float("inf"))
    meals = compose_meal([chicken], _target(), num_alternatives=1)
    assert len(meals) == 1
    # Cost falls back to the in-module MISSING_PRICE_PROXY (100/100g);
    # at a few hundred grams the meal cost is large but finite.
    assert meals[0].total_cost > 0


def test_aggregate_preference_percentile() -> None:
    meal = ComposedMeal()
    meal.aggregate_mu = 0.5
    # 0.5 sits at the 4-of-5 percentile in this distribution.
    assert aggregate_preference_percentile(meal, [-1.0, -0.5, 0.0, 0.5, 1.0]) == 80.0
    assert aggregate_preference_percentile(meal, []) == 50.0


def test_recipe_metadata_is_preserved() -> None:
    template_id = uuid4()
    instantiation = ((str(uuid4()), 0.5, str(uuid4()), "Chicken"),)
    recipe = Candidate(
        food_type_id=uuid4(),
        name="Stir Fry · protein-leaning",
        protein_per_100g=22.0,
        carbs_per_100g=18.0,
        fat_per_100g=5.0,
        calories_per_100g=200.0,
        cost_per_100g=1.5,
        mu=1.0,
        recipe_template_id=template_id,
        recipe_vertex_label="max_protein",
        recipe_instantiation=instantiation,
    )
    meals = compose_meal([recipe], _target(), num_alternatives=1)
    assert len(meals) == 1
    first = meals[0].components[0]
    assert first.recipe_template_id == template_id
    assert first.recipe_vertex_label == "max_protein"
    assert first.recipe_instantiation == instantiation
