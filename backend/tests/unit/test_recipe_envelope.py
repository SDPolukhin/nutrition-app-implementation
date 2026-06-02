"""LP correctness tests for recipe_management.envelope.

Built on tiny hand-constructed templates with known optima so the
arithmetic is verifiable by hand. No DB, no fixtures.
"""
from __future__ import annotations

from uuid import uuid4

import pytest

from app.components.recipe_management.envelope import (
    CategoryStats,
    FoodMacros,
    Vertex,
    compute_envelope,
)
from app.components.recipe_management.validator import Constraint


def _food(
    name: str,
    *,
    protein: float = 0,
    carbs: float = 0,
    fat: float = 0,
    calories: float = 0,
    cost: float | None = None,
) -> FoodMacros:
    return FoodMacros(
        food_type_id=uuid4(),
        name=name,
        protein=protein,
        carbs=carbs,
        fat=fat,
        calories=calories,
        cost=cost,
    )


def _by_label(vertices: list[Vertex]) -> dict[str, Vertex]:
    return {v.label: v for v in vertices}


def test_empty_constraints_returns_no_vertices() -> None:
    assert compute_envelope([], []) == []


def test_infeasible_min_sum_returns_no_vertices() -> None:
    a, b = uuid4(), uuid4()
    constraints = [
        Constraint(a, 0.6, 1.0, True),
        Constraint(b, 0.6, 1.0, True),
    ]
    stats = [
        CategoryStats(a, [_food("A", protein=10)]),
        CategoryStats(b, [_food("B", protein=20)]),
    ]
    assert compute_envelope(constraints, stats) == []


def test_infeasible_max_sum_returns_no_vertices() -> None:
    a, b = uuid4(), uuid4()
    constraints = [
        Constraint(a, 0.0, 0.3, False),
        Constraint(b, 0.0, 0.3, False),
    ]
    stats = [
        CategoryStats(a, [_food("A", protein=10)]),
        CategoryStats(b, [_food("B", protein=20)]),
    ]
    assert compute_envelope(constraints, stats) == []


def test_required_category_without_foods_aborts() -> None:
    a, b = uuid4(), uuid4()
    constraints = [
        Constraint(a, 0.2, 0.5, True),
        Constraint(b, 0.2, 0.5, True),
    ]
    stats = [
        CategoryStats(a, [_food("A", protein=10)]),
        CategoryStats(b, []),  # required but empty
    ]
    assert compute_envelope(constraints, stats) == []


def test_optional_empty_category_is_silently_dropped() -> None:
    a, b = uuid4(), uuid4()
    constraints = [
        Constraint(a, 0.5, 1.0, True),
        Constraint(b, 0.0, 0.5, False),  # optional + empty → drop
    ]
    stats = [
        CategoryStats(a, [_food("A", protein=10, carbs=5, fat=1, calories=80)]),
        CategoryStats(b, []),
    ]
    vertices = compute_envelope(constraints, stats)
    # A's single food forced to 100% weight after dropping B.
    assert vertices
    for v in vertices:
        assert pytest.approx(v.protein_per_100g, rel=1e-6) == 10
        assert pytest.approx(v.carbs_per_100g, rel=1e-6) == 5
        assert pytest.approx(v.fat_per_100g, rel=1e-6) == 1


def test_max_protein_picks_top_protein_food_per_category_at_max_fraction() -> None:
    protein_cat, veg_cat = uuid4(), uuid4()
    # Protein category has two options: chicken (high protein) and tofu (low).
    # Vegetable category: spinach (almost no protein) and edamame (some protein).
    chicken = _food("Chicken", protein=30, carbs=0, fat=3, calories=160)
    tofu = _food("Tofu", protein=8, carbs=2, fat=4, calories=70)
    spinach = _food("Spinach", protein=3, carbs=4, fat=0, calories=23)
    edamame = _food("Edamame", protein=11, carbs=9, fat=5, calories=120)

    constraints = [
        Constraint(protein_cat, 0.20, 0.50, True),
        Constraint(veg_cat, 0.50, 0.80, True),
    ]
    stats = [
        CategoryStats(protein_cat, [tofu, chicken]),
        CategoryStats(veg_cat, [spinach, edamame]),
    ]
    vertices = _by_label(compute_envelope(constraints, stats))
    mp = vertices["max_protein"]
    # protein at its max share (0.50) × chicken (30) + veg at min share (0.50) × edamame (11)
    assert pytest.approx(mp.protein_per_100g, rel=1e-6) == 0.50 * 30 + 0.50 * 11


def test_max_carbs_independent_of_max_protein_choice() -> None:
    # Mutual-exclusivity check: max_carbs and max_protein pick different
    # foods within the same category and end up at different fractions.
    protein_cat, carb_cat = uuid4(), uuid4()
    lean_chicken = _food("Lean chicken", protein=30, carbs=1)
    fatty_pork = _food("Fatty pork", protein=15, carbs=8)  # higher carbs
    rice = _food("Rice", protein=7, carbs=80)
    quinoa = _food("Quinoa", protein=14, carbs=64)
    constraints = [
        Constraint(protein_cat, 0.20, 0.40, True),
        Constraint(carb_cat, 0.60, 0.80, True),
    ]
    stats = [
        CategoryStats(protein_cat, [lean_chicken, fatty_pork]),
        CategoryStats(carb_cat, [rice, quinoa]),
    ]
    vertices = _by_label(compute_envelope(constraints, stats))
    mp = vertices["max_protein"]
    mc = vertices["max_carbs"]
    # max_protein pushes the protein-category share toward its max bound,
    # but max_carbs picks the carb-rich food within the protein category
    # and pushes the carb-category share toward its max.
    assert mp.protein_per_100g > mc.protein_per_100g
    assert mc.carbs_per_100g > mp.carbs_per_100g


def test_min_cost_uses_cheapest_food_per_category() -> None:
    a = uuid4()
    cheap = _food("Cheap", protein=10, calories=100, cost=0.5)
    pricey = _food("Pricey", protein=12, calories=120, cost=4.0)
    constraints = [Constraint(a, 1.0, 1.0, True)]
    stats = [CategoryStats(a, [cheap, pricey])]
    vertices = _by_label(compute_envelope(constraints, stats))
    assert "min_cost" in vertices
    assert pytest.approx(vertices["min_cost"].cost_per_100g, rel=1e-9) == 0.5


def test_min_cost_skipped_when_a_category_has_no_priced_food() -> None:
    a = uuid4()
    constraints = [Constraint(a, 1.0, 1.0, True)]
    stats = [CategoryStats(a, [_food("Unpriced", protein=10, calories=100, cost=None)])]
    vertices = _by_label(compute_envelope(constraints, stats))
    assert "min_cost" not in vertices
    # Non-cost vertices still computed with cost_per_100g = None.
    assert vertices["max_protein"].cost_per_100g is None


def test_balanced_vertex_sits_at_midpoint_when_feasible() -> None:
    a, b = uuid4(), uuid4()
    constraints = [
        Constraint(a, 0.4, 0.6, True),
        Constraint(b, 0.4, 0.6, True),
    ]
    stats = [
        CategoryStats(a, [_food("A", protein=10, calories=100)]),
        CategoryStats(b, [_food("B", protein=20, calories=200)]),
    ]
    vertices = _by_label(compute_envelope(constraints, stats))
    bal = vertices["balanced"]
    # Both midpoints are 0.5, which sums to 1 → no projection needed.
    # Protein = 0.5*10 + 0.5*20 = 15.
    assert pytest.approx(bal.protein_per_100g, rel=1e-6) == 15


def test_balanced_vertex_projects_when_midpoints_dont_sum_to_one() -> None:
    a, b = uuid4(), uuid4()
    # Midpoints: 0.7 and 0.7 (sum 1.4); LP projects back to the simplex.
    constraints = [
        Constraint(a, 0.5, 0.9, True),
        Constraint(b, 0.5, 0.9, True),
    ]
    stats = [
        CategoryStats(a, [_food("A", protein=10, calories=100)]),
        CategoryStats(b, [_food("B", protein=20, calories=200)]),
    ]
    vertices = _by_label(compute_envelope(constraints, stats))
    bal = vertices["balanced"]
    total = sum(a.fraction for a in bal.assignments)
    assert pytest.approx(total, abs=1e-6) == 1.0
    for a in bal.assignments:
        assert 0.5 - 1e-6 <= a.fraction <= 0.9 + 1e-6


def test_assignments_record_picked_food_and_fraction() -> None:
    protein_cat, veg_cat = uuid4(), uuid4()
    chicken = _food("Chicken", protein=30)
    spinach = _food("Spinach", protein=3, carbs=4)
    constraints = [
        Constraint(protein_cat, 0.30, 0.50, True),
        Constraint(veg_cat, 0.50, 0.70, True),
    ]
    stats = [
        CategoryStats(protein_cat, [chicken]),
        CategoryStats(veg_cat, [spinach]),
    ]
    vertices = _by_label(compute_envelope(constraints, stats))
    mp = vertices["max_protein"]
    chicken_pick = next(a for a in mp.assignments if a.category_id == protein_cat)
    assert chicken_pick.suggested_food_name == "Chicken"
    assert chicken_pick.fraction == pytest.approx(0.50, abs=1e-6)
