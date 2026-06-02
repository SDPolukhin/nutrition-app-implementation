"""Pure constraint validation for recipe templates.

Separated from the service layer so it can be tested without any DB
dependency. Inputs are plain dicts/tuples; outputs are the list of
violations in display-ready form.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Constraint:
    category_id: UUID
    min_fraction: float
    max_fraction: float
    is_required: bool


@dataclass(frozen=True)
class Ingredient:
    # Direct category plus every ancestor, leaf-to-root. Each entry
    # makes this ingredient count toward constraints declared on that
    # category — so a steak assigned to "Beef" with parent "Meat" passes
    # both a Beef constraint and a Meat constraint with the same weight.
    category_ids: tuple[UUID, ...]
    quantity_grams: float


@dataclass(frozen=True)
class Violation:
    category_id: UUID
    actual_fraction: float
    min_fraction: float | None
    max_fraction: float | None
    is_required_missing: bool


def validate_composition(
    constraints: list[Constraint],
    ingredients: list[Ingredient],
) -> list[Violation]:
    """Return the list of violations for the given ingredient composition.

    A violation is one of:
    - required category missing
    - actual fraction below the min for a declared constraint
    - actual fraction above the max for a declared constraint
    """
    total = sum(i.quantity_grams for i in ingredients)
    if total <= 0:
        return []

    # An ingredient's weight contributes to its directly-assigned
    # category *and* every ancestor. Total weight is still single-counted
    # (sum of distinct ingredients), so the resulting per-constraint
    # fractions correctly express "fraction of the dish that falls in
    # this category subtree".
    by_category: dict[UUID, float] = {}
    for ing in ingredients:
        for cid in ing.category_ids:
            by_category[cid] = by_category.get(cid, 0.0) + ing.quantity_grams

    violations: list[Violation] = []
    for c in constraints:
        weight = by_category.get(c.category_id, 0.0)
        fraction = weight / total
        if c.is_required and weight == 0:
            violations.append(
                Violation(
                    category_id=c.category_id,
                    actual_fraction=0.0,
                    min_fraction=c.min_fraction,
                    max_fraction=c.max_fraction,
                    is_required_missing=True,
                )
            )
            continue
        if fraction < c.min_fraction - 1e-9 or fraction > c.max_fraction + 1e-9:
            violations.append(
                Violation(
                    category_id=c.category_id,
                    actual_fraction=fraction,
                    min_fraction=c.min_fraction,
                    max_fraction=c.max_fraction,
                    is_required_missing=False,
                )
            )
    return violations


def compute_nutrition_per_100g(
    ingredients_with_nutrition: list[tuple[float, dict]],
    total_weight_grams: float,
) -> dict:
    """Compute the per-100g nutritional profile of a dish from its
    ingredients. Each tuple is ``(grams_of_ingredient, {"protein": x,
    "carbs": x, "fat": x, "calories": x} per 100g of that ingredient)``.
    """
    if total_weight_grams <= 0:
        raise ValueError("total_weight_grams must be > 0")
    totals = {"protein": 0.0, "carbs": 0.0, "fat": 0.0, "calories": 0.0}
    for grams, per100 in ingredients_with_nutrition:
        factor = grams / 100.0
        for key in totals:
            totals[key] += per100[key] * factor
    factor = 100.0 / total_weight_grams
    return {k: totals[k] * factor for k in totals}
