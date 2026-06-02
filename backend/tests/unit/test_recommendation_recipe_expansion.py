"""Pure-logic tests for the recipe-vertex Candidate expansion in the
recommender. The DB-touching parts (BT row fetch, envelope cache
read-through) need a real Postgres and are covered by integration
tests; here we test the helpers and the composer's propagation of
recipe metadata.
"""
from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.components.recipe_management.envelope import (
    CategoryAssignment,
    Vertex,
)
from app.components.recipe_management.service import _hash_constraints
from app.components.recipe_management.models import TemplateIngredientConstraint
from app.components.recommendation.composer import (
    Candidate,
    compose_meal,
)
from app.components.recommendation.goals import MealTarget
from app.components.recommendation.service import (
    _VERTEX_HUMAN_LABEL,
    _instantiation_to_tuple,
    _synthetic_recipe_food_id,
)


def _constraint(category_id: UUID, *, mn: float, mx: float, req: bool) -> TemplateIngredientConstraint:
    return TemplateIngredientConstraint(
        id=uuid4(),
        template_id=uuid4(),
        category_id=category_id,
        min_fraction=mn,
        max_fraction=mx,
        is_required=req,
    )


def _target(**overrides) -> MealTarget:
    defaults = {"protein": 67.5, "carbs": 50.0, "fat": 20.4, "calories": 700.0}
    defaults.update(overrides)
    return MealTarget(
        **defaults,
        tolerances={"protein": 13.5, "carbs": 12.5, "fat": 5.1, "calories": 105.0},
    )


def test_synthetic_recipe_food_id_is_deterministic() -> None:
    tpl = uuid4()
    a = _synthetic_recipe_food_id(tpl, "max_protein")
    b = _synthetic_recipe_food_id(tpl, "max_protein")
    assert a == b


def test_synthetic_recipe_food_id_distinguishes_vertices() -> None:
    tpl = uuid4()
    seen = {
        _synthetic_recipe_food_id(tpl, label)
        for label in _VERTEX_HUMAN_LABEL.keys()
    }
    assert len(seen) == len(_VERTEX_HUMAN_LABEL)


def test_synthetic_recipe_food_id_distinguishes_templates() -> None:
    a = _synthetic_recipe_food_id(uuid4(), "balanced")
    b = _synthetic_recipe_food_id(uuid4(), "balanced")
    assert a != b


def test_hash_constraints_stable_across_input_order() -> None:
    c1 = uuid4()
    c2 = uuid4()
    forward = [
        _constraint(c1, mn=0.2, mx=0.4, req=True),
        _constraint(c2, mn=0.3, mx=0.5, req=False),
    ]
    reverse = [
        _constraint(c2, mn=0.3, mx=0.5, req=False),
        _constraint(c1, mn=0.2, mx=0.4, req=True),
    ]
    assert _hash_constraints(forward) == _hash_constraints(reverse)


def test_hash_constraints_changes_with_any_field() -> None:
    c1 = uuid4()
    base = [_constraint(c1, mn=0.2, mx=0.4, req=True)]
    base_hash = _hash_constraints(base)
    assert base_hash != _hash_constraints([_constraint(c1, mn=0.25, mx=0.4, req=True)])
    assert base_hash != _hash_constraints([_constraint(c1, mn=0.2, mx=0.5, req=True)])
    assert base_hash != _hash_constraints([_constraint(c1, mn=0.2, mx=0.4, req=False)])
    assert base_hash != _hash_constraints([_constraint(uuid4(), mn=0.2, mx=0.4, req=True)])


def test_instantiation_to_tuple_round_trips_vertex_assignments() -> None:
    cat = uuid4()
    food = uuid4()
    vertex = Vertex(
        label="max_protein",
        protein_per_100g=10,
        carbs_per_100g=5,
        fat_per_100g=2,
        calories_per_100g=80,
        cost_per_100g=1.5,
        assignments=[
            CategoryAssignment(
                category_id=cat,
                fraction=0.5,
                suggested_food_type_id=food,
                suggested_food_name="Chicken",
            )
        ],
    )
    out = _instantiation_to_tuple(vertex)
    assert out == ((str(cat), 0.5, str(food), "Chicken"),)


def test_composer_propagates_recipe_metadata_to_meal_components() -> None:
    template_id = uuid4()
    instantiation = ((str(uuid4()), 0.5, str(uuid4()), "Chicken"),)
    recipe = Candidate(
        food_type_id=_synthetic_recipe_food_id(template_id, "max_protein"),
        name="Stir Fry · protein-leaning",
        protein_per_100g=22.0,
        carbs_per_100g=18.0,
        fat_per_100g=5.0,
        calories_per_100g=200.0,
        cost_per_100g=1.5,
        mu=1.0,
        source="ranked",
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


def test_novel_recipe_source_propagates_through_composer() -> None:
    """A recipe vertex tagged source='novel' (predicted by ridge, no
    Bradley-Terry mu) must surface that tag on the resulting
    MealComponent so the response layer can distinguish ranked vs
    novel meal items.
    """
    template_id = uuid4()
    recipe = Candidate(
        food_type_id=_synthetic_recipe_food_id(template_id, "max_protein"),
        name="Pad Thai · protein-leaning",
        protein_per_100g=28.0,
        carbs_per_100g=20.0,
        fat_per_100g=6.0,
        calories_per_100g=240.0,
        cost_per_100g=1.8,
        mu=0.9,
        source="novel",
        recipe_template_id=template_id,
        recipe_vertex_label="max_protein",
        recipe_instantiation=(),
    )
    meals = compose_meal([recipe], _target(), num_alternatives=1)
    assert len(meals) == 1
    component = meals[0].components[0]
    assert component.source == "novel"
    assert component.recipe_template_id == template_id


def test_recipe_candidate_competes_with_food_candidate_on_mu() -> None:
    # Same protein-per-100g, recipe has higher mu → composer picks the recipe.
    template_id = uuid4()
    recipe = Candidate(
        food_type_id=_synthetic_recipe_food_id(template_id, "max_protein"),
        name="Stir Fry · protein-leaning",
        protein_per_100g=30.0,
        carbs_per_100g=10.0,
        fat_per_100g=5.0,
        calories_per_100g=200.0,
        cost_per_100g=2.0,
        mu=1.5,
        recipe_template_id=template_id,
        recipe_vertex_label="max_protein",
        recipe_instantiation=(),
    )
    plain = Candidate(
        food_type_id=uuid4(),
        name="Chicken",
        protein_per_100g=30.0,
        carbs_per_100g=0.0,
        fat_per_100g=3.0,
        calories_per_100g=160.0,
        cost_per_100g=1.5,
        mu=0.5,
    )
    meals = compose_meal([recipe, plain], _target(), num_alternatives=1)
    assert meals[0].components[0].recipe_template_id == template_id
