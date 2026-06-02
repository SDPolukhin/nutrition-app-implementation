"""Bootstrap suggestion-pair selector for users with no comparison data.

When a user has zero observed mu values the ridge regression has no
training data and the diverse+uncertain probe selector has no centroid
to anchor against. We need a way to bootstrap preference data without
inventing a separate quiz UI — the existing ``/preferences/suggestions``
endpoint just returns these bootstrap pairs until the user has enough
data for the regression to kick in.

Bootstrap pairs are drawn from a small curated list of catalog
exemplars per macro role (protein / carbs / fats). The strategy is
round-robin across macros, pairing two foods within the same macro so
the comparison is informative (chicken vs salmon is more
discriminating than chicken vs olive oil). The macro tagging here is
internal to the bootstrap — it does not rely on the user's free-form
category taxonomy.

The catalog exemplars are matched against actual ``FoodType`` rows by
a case-insensitive name lookup. Foods missing from the catalog are
skipped silently; pairs require two viable exemplars in the same
macro.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import numpy as np


@dataclass(frozen=True)
class BootstrapFood:
    food_type_id: UUID
    name: str
    macro: str  # "protein" | "carbs" | "fats"


# Macros ordered by how informative an early pairwise comparison in
# that macro tends to be for downstream meal composition. Protein is
# the meal anchor, so we ask about proteins first.
MACRO_ORDER = ("protein", "carbs", "fats")


# Curated seed list. Keep names lowercase for case-insensitive matching;
# the actual user-facing name comes from the matched FoodType row.
EXEMPLAR_NAMES: dict[str, tuple[str, ...]] = {
    "protein": (
        "chicken breast",
        "salmon",
        "tofu",
        "lentils",
        "eggs",
        "beef",
        "chickpeas",
    ),
    "carbs": (
        "white rice",
        "brown rice",
        "oats",
        "pasta",
        "bread",
        "potatoes",
        "quinoa",
    ),
    "fats": (
        "olive oil",
        "butter",
        "avocado",
        "almonds",
    ),
}


def pick_bootstrap_pair(
    *,
    exemplars_by_macro: dict[str, list[BootstrapFood]],
    already_compared_food_ids: set[UUID],
    rng: np.random.Generator,
    recent_pair_keys: set[frozenset[UUID]] | None = None,
) -> tuple[BootstrapFood, BootstrapFood] | None:
    """Return two same-macro exemplars not yet compared, or ``None``.

    Walks ``MACRO_ORDER`` in a deterministic loop and returns the first
    macro for which at least two un-compared exemplars exist. Within
    that macro the two foods are drawn at random via ``rng`` so the
    bootstrap doesn't always ask "chicken breast vs salmon" first.

    ``recent_pair_keys`` (optional) holds pair keys already shown to
    the user within the active session window; pairs matching a key
    are skipped so the same bootstrap pair isn't re-asked back-to-back.
    """
    forbidden = recent_pair_keys or set()
    for macro in MACRO_ORDER:
        pool = [
            food
            for food in exemplars_by_macro.get(macro, [])
            if food.food_type_id not in already_compared_food_ids
        ]
        if len(pool) < 2:
            continue
        # Random permutation so the first viable pair encountered is
        # not always the same (a, b). Enumerate pairs in that order and
        # take the first not in ``recent_pair_keys``.
        order = [int(i) for i in rng.permutation(len(pool))]
        for i_pos in range(len(order)):
            for j_pos in range(i_pos + 1, len(order)):
                a, b = pool[order[i_pos]], pool[order[j_pos]]
                if frozenset({a.food_type_id, b.food_type_id}) in forbidden:
                    continue
                return a, b
    return None
