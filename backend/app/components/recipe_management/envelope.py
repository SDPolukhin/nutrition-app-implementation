"""Macro-feasibility envelope for recipe templates.

A recipe template constrains category fractions (e.g. "20-30 % protein,
40-60 % vegetables, 20-30 % carbs") but does not pin down which specific
food fills each category. The set of (protein, carbs, fat, calories)
vectors achievable by *some* valid instantiation forms a polytope. This
module computes a small set of extremal vertices of that polytope so the
recommender can treat each as a distinct deterministic candidate.

The composer's ranking is linear in macros, so the optimum over a
polytope sits at a vertex — pre-enumerating 5-6 vertices loses no
optimality while keeping the composer's deterministic interface intact.

Pure module: takes plain dataclasses, returns plain dataclasses, no DB.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import numpy as np
from scipy.optimize import linprog

from app.components.recipe_management.validator import Constraint

VertexLabel = Literal[
    "max_protein", "max_carbs", "max_fat", "min_calories", "min_cost", "balanced"
]

_MACRO_KEYS = ("protein", "carbs", "fat", "calories")


@dataclass(frozen=True)
class FoodMacros:
    """Per-100 g macro and cost of a single food, in one category."""

    food_type_id: UUID
    name: str
    protein: float
    carbs: float
    fat: float
    calories: float
    cost: float | None  # None when no price is known in the active currency


@dataclass(frozen=True)
class CategoryStats:
    """The set of foods available in a single template-constrained category."""

    category_id: UUID
    foods: list[FoodMacros]


@dataclass(frozen=True)
class CategoryAssignment:
    """One row of a vertex's instantiation: how much of which food."""

    category_id: UUID
    fraction: float
    suggested_food_type_id: UUID
    suggested_food_name: str


@dataclass(frozen=True)
class Vertex:
    label: VertexLabel
    protein_per_100g: float
    carbs_per_100g: float
    fat_per_100g: float
    calories_per_100g: float
    cost_per_100g: float | None
    assignments: list[CategoryAssignment]


def compute_envelope(
    constraints: list[Constraint],
    category_stats: list[CategoryStats],
) -> list[Vertex]:
    """Return the vertex set for a template.

    Returns an empty list when the template cannot be instantiated:
    - no constraints declared (template has no envelope),
    - constraint fraction bounds are jointly infeasible (sum of mins > 1
      or sum of maxes < 1),
    - any required category has no available foods.

    Optional categories with zero foods are dropped from the LP (treated
    as forced to 0% weight) rather than failing the whole envelope.
    """
    if not constraints:
        return []

    stats_by_cat = {s.category_id: s for s in category_stats}

    usable: list[tuple[Constraint, CategoryStats]] = []
    for c in constraints:
        s = stats_by_cat.get(c.category_id)
        if s is None or not s.foods:
            if c.is_required or c.min_fraction > 0:
                # The template demands this category but we have no foods
                # to put in it. The envelope cannot be built.
                return []
            # Optional empty category: silently drop (0% weight).
            continue
        usable.append((c, s))

    if not usable:
        return []

    min_sum = sum(c.min_fraction for c, _ in usable)
    max_sum = sum(c.max_fraction for c, _ in usable)
    if min_sum > 1.0 + 1e-9 or max_sum < 1.0 - 1e-9:
        return []

    vertices: list[Vertex] = []
    for macro in ("protein", "carbs", "fat"):
        v = _solve_extremum(usable, objective_macro=macro, direction="max")
        if v is not None:
            vertices.append(v)
    cal_vertex = _solve_extremum(usable, objective_macro="calories", direction="min")
    if cal_vertex is not None:
        vertices.append(cal_vertex)
    cost_vertex = _solve_extremum(usable, objective_macro="cost", direction="min")
    if cost_vertex is not None:
        vertices.append(cost_vertex)
    balanced = _balanced_vertex(usable)
    if balanced is not None:
        vertices.append(balanced)
    return vertices


# ---------------------------------------------------------------------------


def _solve_extremum(
    usable: list[tuple[Constraint, CategoryStats]],
    *,
    objective_macro: str,
    direction: Literal["min", "max"],
) -> Vertex | None:
    """LP-solve one extremum vertex.

    For each category, the food picked is the one that *extremises the
    objective macro within that category* — because the LP's contribution
    from category c is ``x_c · (per-100g objective of the picked food)``
    and the objective is monotone in each ``x_c``, picking the per-food
    extremum first and then optimising the fractions yields the joint
    optimum (the LP has a separable structure across categories).

    Returns None if the objective requires data we don't have (e.g.
    cost is unavailable for any food in some required category) or the
    LP is infeasible.
    """
    picks: list[tuple[Constraint, FoodMacros]] = []
    for constraint, stats in usable:
        chosen = _pick_food_for_objective(stats.foods, objective_macro, direction)
        if chosen is None:
            # Missing data for this objective (cost-only case). Skip
            # this whole vertex — we can't faithfully compute it.
            return None
        picks.append((constraint, chosen))

    coefficients = np.array(
        [_food_metric(food, objective_macro) for _, food in picks], dtype=float
    )

    # linprog minimises, so flip sign for maximisation.
    c_vec = -coefficients if direction == "max" else coefficients
    bounds = [(c.min_fraction, c.max_fraction) for c, _ in picks]
    n = len(picks)
    A_eq = np.ones((1, n))
    b_eq = np.array([1.0])

    result = linprog(
        c=c_vec,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    if not result.success:
        return None

    fractions = np.clip(result.x, 0.0, 1.0)
    label: VertexLabel
    if objective_macro == "cost":
        label = "min_cost"
    elif objective_macro == "calories":
        label = "min_calories"
    elif direction == "max":
        label = f"max_{objective_macro}"  # type: ignore[assignment]
    else:
        # Defensive: future-direction combinations not currently used.
        return None
    return _build_vertex(label, picks, fractions)


def _balanced_vertex(
    usable: list[tuple[Constraint, CategoryStats]],
) -> Vertex | None:
    """Vertex at the centre of the fraction box, with median-calorie foods.

    The centroid of the box may violate the ``sum = 1`` constraint, so
    we project it back onto the simplex by an LP that minimises the
    L1 deviation from the midpoints subject to the fraction bounds and
    the sum constraint. Picked foods are the median-calorie food in
    each category (closest-to-typical, not extremal).
    """
    picks: list[tuple[Constraint, FoodMacros]] = []
    for constraint, stats in usable:
        chosen = _pick_food_for_objective(stats.foods, "calories", "median")
        if chosen is None:
            return None
        picks.append((constraint, chosen))

    n = len(picks)
    midpoints = np.array(
        [(c.min_fraction + c.max_fraction) / 2.0 for c, _ in picks]
    )

    # LP variables: [x_0..x_{n-1}, t_0..t_{n-1}] where t_i ≥ |x_i - mid_i|
    # via two ≤ constraints: x_i - t_i ≤ mid_i and -x_i - t_i ≤ -mid_i.
    c_vec = np.concatenate([np.zeros(n), np.ones(n)])
    A_ub = np.zeros((2 * n, 2 * n))
    b_ub = np.zeros(2 * n)
    for i in range(n):
        A_ub[i, i] = 1.0
        A_ub[i, n + i] = -1.0
        b_ub[i] = midpoints[i]
        A_ub[n + i, i] = -1.0
        A_ub[n + i, n + i] = -1.0
        b_ub[n + i] = -midpoints[i]
    A_eq = np.zeros((1, 2 * n))
    A_eq[0, :n] = 1.0
    b_eq = np.array([1.0])
    bounds = [(c.min_fraction, c.max_fraction) for c, _ in picks] + [
        (0.0, None) for _ in range(n)
    ]

    result = linprog(
        c=c_vec, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=bounds, method="highs"
    )
    if not result.success:
        return None
    fractions = np.clip(result.x[:n], 0.0, 1.0)
    return _build_vertex("balanced", picks, fractions)


def _pick_food_for_objective(
    foods: list[FoodMacros],
    macro: str,
    direction: Literal["min", "max", "median"],
) -> FoodMacros | None:
    candidates = [f for f in foods if _food_metric(f, macro) is not None]
    if not candidates:
        return None
    keyed = sorted(candidates, key=lambda f: _food_metric(f, macro))  # type: ignore[arg-type, return-value]
    if direction == "max":
        return keyed[-1]
    if direction == "min":
        return keyed[0]
    return keyed[len(keyed) // 2]


def _food_metric(food: FoodMacros, macro: str) -> float | None:
    if macro == "cost":
        return food.cost
    return getattr(food, macro)


def _build_vertex(
    label: VertexLabel,
    picks: list[tuple[Constraint, FoodMacros]],
    fractions: np.ndarray,
) -> Vertex:
    totals = {k: 0.0 for k in _MACRO_KEYS}
    cost_total = 0.0
    cost_known = True
    assignments: list[CategoryAssignment] = []
    for (constraint, food), frac in zip(picks, fractions, strict=True):
        for k in _MACRO_KEYS:
            totals[k] += getattr(food, k) * frac
        if food.cost is None:
            cost_known = False
        else:
            cost_total += food.cost * frac
        assignments.append(
            CategoryAssignment(
                category_id=constraint.category_id,
                fraction=float(frac),
                suggested_food_type_id=food.food_type_id,
                suggested_food_name=food.name,
            )
        )
    return Vertex(
        label=label,
        protein_per_100g=totals["protein"],
        carbs_per_100g=totals["carbs"],
        fat_per_100g=totals["fat"],
        calories_per_100g=totals["calories"],
        cost_per_100g=cost_total if cost_known else None,
        assignments=assignments,
    )


