from __future__ import annotations

from uuid import uuid4

import numpy as np

from app.components.recommendation.cold_start import (
    MACRO_ORDER,
    BootstrapFood,
    pick_bootstrap_pair,
)


def _food(name: str, macro: str) -> BootstrapFood:
    return BootstrapFood(food_type_id=uuid4(), name=name, macro=macro)


def test_returns_none_when_under_two_exemplars_in_any_macro() -> None:
    rng = np.random.default_rng(0)
    out = pick_bootstrap_pair(
        exemplars_by_macro={"protein": [_food("chicken", "protein")]},
        already_compared_food_ids=set(),
        rng=rng,
    )
    assert out is None


def test_picks_from_first_macro_with_two_or_more() -> None:
    rng = np.random.default_rng(0)
    out = pick_bootstrap_pair(
        exemplars_by_macro={
            "protein": [_food("chicken", "protein"), _food("salmon", "protein")],
            "carbs": [_food("rice", "carbs"), _food("oats", "carbs")],
        },
        already_compared_food_ids=set(),
        rng=rng,
    )
    assert out is not None
    a, b = out
    assert a.macro == "protein" and b.macro == "protein"


def test_skips_macros_with_only_compared_foods() -> None:
    chicken = _food("chicken", "protein")
    salmon = _food("salmon", "protein")
    rice = _food("rice", "carbs")
    oats = _food("oats", "carbs")
    rng = np.random.default_rng(0)
    out = pick_bootstrap_pair(
        exemplars_by_macro={
            "protein": [chicken, salmon],
            "carbs": [rice, oats],
        },
        already_compared_food_ids={chicken.food_type_id, salmon.food_type_id},
        rng=rng,
    )
    assert out is not None
    assert {x.macro for x in out} == {"carbs"}


def test_macro_order_is_stable() -> None:
    assert MACRO_ORDER == ("protein", "carbs", "fats")


def test_picked_pair_has_distinct_ids() -> None:
    rng = np.random.default_rng(0)
    chicken = _food("chicken", "protein")
    salmon = _food("salmon", "protein")
    tofu = _food("tofu", "protein")
    for _ in range(20):
        out = pick_bootstrap_pair(
            exemplars_by_macro={"protein": [chicken, salmon, tofu]},
            already_compared_food_ids=set(),
            rng=rng,
        )
        assert out is not None
        a, b = out
        assert a.food_type_id != b.food_type_id


def test_skips_pairs_in_recent_pair_keys() -> None:
    rng = np.random.default_rng(0)
    chicken = _food("chicken", "protein")
    salmon = _food("salmon", "protein")
    out = pick_bootstrap_pair(
        exemplars_by_macro={"protein": [chicken, salmon]},
        already_compared_food_ids=set(),
        rng=rng,
        recent_pair_keys={frozenset({chicken.food_type_id, salmon.food_type_id})},
    )
    # Only viable pair in the only macro was just shown — return None
    # rather than re-asking.
    assert out is None


def test_falls_back_to_other_pair_when_first_pair_recent() -> None:
    rng = np.random.default_rng(0)
    chicken = _food("chicken", "protein")
    salmon = _food("salmon", "protein")
    tofu = _food("tofu", "protein")
    out = pick_bootstrap_pair(
        exemplars_by_macro={"protein": [chicken, salmon, tofu]},
        already_compared_food_ids=set(),
        rng=rng,
        recent_pair_keys={frozenset({chicken.food_type_id, salmon.food_type_id})},
    )
    assert out is not None
    pair_ids = {x.food_type_id for x in out}
    assert pair_ids != {chicken.food_type_id, salmon.food_type_id}
