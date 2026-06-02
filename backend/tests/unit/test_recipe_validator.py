from __future__ import annotations

from uuid import uuid4

from app.components.recipe_management.validator import (
    Constraint,
    Ingredient,
    compute_nutrition_per_100g,
    validate_composition,
)


def test_stir_fry_example_from_spec() -> None:
    protein = uuid4()
    veg = uuid4()
    carbs = uuid4()

    constraints = [
        Constraint(category_id=protein, min_fraction=0.20, max_fraction=0.30, is_required=True),
        Constraint(category_id=veg, min_fraction=0.40, max_fraction=0.60, is_required=True),
        Constraint(category_id=carbs, min_fraction=0.20, max_fraction=0.30, is_required=True),
    ]
    ingredients = [
        Ingredient(category_ids=(protein,), quantity_grams=300),
        Ingredient(category_ids=(veg,), quantity_grams=200),
        Ingredient(category_ids=(veg,), quantity_grams=100),
        Ingredient(category_ids=(carbs,), quantity_grams=200),
    ]
    violations = validate_composition(constraints, ingredients)

    violated_cats = {v.category_id for v in violations}
    assert protein in violated_cats  # 37.5% > 30%
    assert veg in violated_cats  # 37.5% < 40%
    assert carbs not in violated_cats  # 25% within bounds
    for v in violations:
        if v.category_id == protein:
            assert abs(v.actual_fraction - 0.375) < 1e-9
        if v.category_id == veg:
            assert abs(v.actual_fraction - 0.375) < 1e-9


def test_all_within_bounds_returns_no_violations() -> None:
    a = uuid4()
    constraints = [Constraint(category_id=a, min_fraction=0.0, max_fraction=1.0, is_required=False)]
    ingredients = [Ingredient(category_ids=(a,), quantity_grams=500)]
    assert validate_composition(constraints, ingredients) == []


def test_missing_required_category_flagged() -> None:
    protein = uuid4()
    veg = uuid4()
    constraints = [
        Constraint(category_id=protein, min_fraction=0.2, max_fraction=0.5, is_required=True),
    ]
    ingredients = [Ingredient(category_ids=(veg,), quantity_grams=300)]
    violations = validate_composition(constraints, ingredients)
    assert len(violations) == 1
    assert violations[0].is_required_missing is True
    assert violations[0].actual_fraction == 0.0


def test_optional_missing_category_not_flagged() -> None:
    protein = uuid4()
    constraints = [
        Constraint(category_id=protein, min_fraction=0.0, max_fraction=0.5, is_required=False)
    ]
    ingredients = [Ingredient(category_ids=(uuid4(),), quantity_grams=300)]
    # Not required and 0 <= 0 <= 0.5 → no violation
    assert validate_composition(constraints, ingredients) == []


def test_duplicate_ingredient_rows_aggregate() -> None:
    cat = uuid4()
    constraints = [
        Constraint(category_id=cat, min_fraction=0.5, max_fraction=1.0, is_required=True)
    ]
    ingredients = [
        Ingredient(category_ids=(cat,), quantity_grams=250),
        Ingredient(category_ids=(cat,), quantity_grams=250),
    ]
    # 500/500 = 1.0 — within bounds
    assert validate_composition(constraints, ingredients) == []


def test_empty_composition_short_circuits() -> None:
    assert (
        validate_composition([Constraint(uuid4(), 0.2, 0.5, True)], [])
        == []
    )


def test_ingredient_counts_against_ancestor_categories() -> None:
    # Beef is a child of Meat. A constraint on Meat should be satisfied
    # by an ingredient whose direct assignment is Beef — that's the
    # category-hierarchy invariant the validator must respect.
    meat = uuid4()
    beef = uuid4()
    constraints = [
        Constraint(category_id=meat, min_fraction=0.5, max_fraction=1.0, is_required=True),
    ]
    ingredients = [
        Ingredient(category_ids=(beef, meat), quantity_grams=400),
        Ingredient(category_ids=(uuid4(),), quantity_grams=100),
    ]
    # 400 / 500 = 0.8 of the dish is Meat (via Beef).
    violations = validate_composition(constraints, ingredients)
    assert violations == []


def test_ingredient_with_no_categories_counts_toward_total_but_no_bucket() -> None:
    """An ingredient that lacks a category assignment in the family
    (empty ``category_ids``) still contributes to the dish's total
    weight — so the denominator stays correct — but credits no
    constraint. A required Meat constraint with 100% uncategorized
    ingredients should surface as ``is_required_missing``.
    """
    meat = uuid4()
    constraints = [
        Constraint(category_id=meat, min_fraction=0.5, max_fraction=1.0, is_required=True),
    ]
    ingredients = [
        Ingredient(category_ids=(), quantity_grams=400),
        Ingredient(category_ids=(meat,), quantity_grams=100),
    ]
    # Only 100/500 = 20% of the dish is Meat — below the 50% min.
    violations = validate_composition(constraints, ingredients)
    assert len(violations) == 1
    assert violations[0].category_id == meat
    assert violations[0].is_required_missing is False
    assert abs(violations[0].actual_fraction - 0.2) < 1e-9


def test_constraint_on_child_does_not_match_unrelated_ingredient() -> None:
    # A Beef constraint is *not* satisfied by an ingredient assigned to
    # a sibling under Meat (e.g. Chicken). Ancestry only flows upward.
    meat = uuid4()
    beef = uuid4()
    chicken = uuid4()
    constraints = [
        Constraint(category_id=beef, min_fraction=0.5, max_fraction=1.0, is_required=True),
    ]
    ingredients = [Ingredient(category_ids=(chicken, meat), quantity_grams=500)]
    violations = validate_composition(constraints, ingredients)
    assert len(violations) == 1
    assert violations[0].is_required_missing is True


def test_nutrition_per_100g_weights_by_grams() -> None:
    # 100g of A at (10,20,5,100) + 100g of B at (20,10,10,200) in 200g total
    # per 100g total = ((10+20)/2, (20+10)/2, (5+10)/2, (100+200)/2)
    result = compute_nutrition_per_100g(
        [
            (100, {"protein": 10, "carbs": 20, "fat": 5, "calories": 100}),
            (100, {"protein": 20, "carbs": 10, "fat": 10, "calories": 200}),
        ],
        total_weight_grams=200,
    )
    assert abs(result["protein"] - 15) < 1e-9
    assert abs(result["carbs"] - 15) < 1e-9
    assert abs(result["fat"] - 7.5) < 1e-9
    assert abs(result["calories"] - 150) < 1e-9


def test_nutrition_per_100g_rejects_zero_weight() -> None:
    import pytest

    with pytest.raises(ValueError):
        compute_nutrition_per_100g([], total_weight_grams=0)


def test_nutrition_per_100g_accounts_for_evaporation() -> None:
    # 100g input A (10g protein / 100g), but only 80g output → 12.5g protein / 100g
    result = compute_nutrition_per_100g(
        [(100, {"protein": 10, "carbs": 0, "fat": 0, "calories": 0})],
        total_weight_grams=80,
    )
    assert abs(result["protein"] - 12.5) < 1e-9
