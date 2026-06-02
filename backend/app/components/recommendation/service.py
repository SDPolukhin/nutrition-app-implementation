from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.components.categorization.embedding import EmbeddingService, get_embedding_service
from app.components.categorization.service import CategorizationService
from app.components.food_database.models import FoodType, FoodTypeEmbedding
from app.components.food_database.price_service import PriceService
from app.components.food_database.service import FoodDatabaseService
from app.components.inventory.service import InventoryService
from app.components.nutrition.service import NutritionService
from app.components.recipe_management.envelope import Vertex
from app.components.recipe_management.models import (
    RecipeTemplate,
    RecipeTemplateEmbedding,
)
from app.components.recipe_management.service import RecipeManagementService
from app.components.recommendation.bradley_terry import (
    fit_bradley_terry,
    rank_to_percentile,
)
from app.components.recommendation.composer import Candidate, compose_meal
from app.components.recommendation.goals import DailyGoal, MealTarget, allocate
from app.components.recommendation.models import (
    BradleyTerryParameter,
    ModelMetadata,
    PreferenceComparison,
    PreferenceRegression,
    RecommendationHistory,
)
from app.components.recommendation.preference_regression import fit_ridge
from app.config import get_settings
from app.shared.auth import AuthContext
from app.shared.currency import DEFAULT_CURRENCY
from app.shared.exceptions import ResourceNotFoundError, ValidationFailedError
from app.shared.uuid7 import uuid7

ItemType = Literal["food_type", "recipe"]


# Vertex-label suffixes shown in the recommender UI. Short and
# self-explanatory; the frontend can localise these via the existing
# i18n catalog if desired.
_VERTEX_HUMAN_LABEL: dict[str, str] = {
    "max_protein": "protein-leaning",
    "max_carbs": "carb-leaning",
    "max_fat": "fat-leaning",
    "min_calories": "light",
    "min_cost": "budget",
    "balanced": "balanced",
}


def _is_finite_cost(value: float) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _synthetic_recipe_food_id(template_id: UUID, vertex_label: str) -> UUID:
    """Stable per-(template, vertex) UUID used as Candidate.food_type_id."""
    import uuid as _uuid

    return _uuid.uuid5(template_id, vertex_label)


def _instantiation_to_tuple(vertex: Vertex) -> tuple:
    return tuple(
        (
            str(a.category_id),
            float(a.fraction),
            str(a.suggested_food_type_id),
            a.suggested_food_name,
        )
        for a in vertex.assignments
    )


class RecommendationService:
    def __init__(
        self,
        inventory: InventoryService | None = None,
        food_db: FoodDatabaseService | None = None,
        nutrition: NutritionService | None = None,
        categorization: CategorizationService | None = None,
        price_service: PriceService | None = None,
        embedding_service: EmbeddingService | None = None,
        recipe_service: RecipeManagementService | None = None,
    ) -> None:
        self._inventory = inventory or InventoryService()
        self._food_db = food_db or FoodDatabaseService()
        self._nutrition = nutrition or NutritionService()
        self._categorization = categorization or CategorizationService()
        self._price_service = price_service or PriceService()
        self._embedding_service = embedding_service or get_embedding_service()
        self._recipe_service = recipe_service or RecipeManagementService()

    # ----- comparisons -----

    def record_suggestion_response(
        self,
        db: Session,
        actor: AuthContext,
        *,
        food_a_id: UUID,
        food_a_type: ItemType,
        food_b_id: UUID,
        food_b_type: ItemType,
        chosen_food_id: UUID,
    ) -> PreferenceComparison:
        if chosen_food_id not in (food_a_id, food_b_id):
            raise ValidationFailedError("chosen_food_id must match one of the pair")

        comparison = PreferenceComparison(
            id=uuid7(),
            user_id=actor.user_id,
            food_a_id=food_a_id,
            food_a_type=food_a_type,
            food_b_id=food_b_id,
            food_b_type=food_b_type,
            chosen_food_id=chosen_food_id,
        )
        db.add(comparison)
        db.flush()

        meta = db.get(ModelMetadata, actor.user_id)
        if meta is None:
            meta = ModelMetadata(
                user_id=actor.user_id,
                total_comparisons=0,
                last_fit_comparison_count=0,
            )
            db.add(meta)
        meta.total_comparisons += 1

        settings = get_settings()
        if meta.total_comparisons - meta.last_fit_comparison_count >= settings.bradley_terry_refit_threshold:
            self._fit_model(db, actor.user_id)

        db.flush()
        return comparison

    def next_suggestion_pair(
        self, db: Session, actor: AuthContext
    ) -> tuple[dict, dict, str] | None:
        """Return a probe pair plus a ``pair_kind`` tag.

        Three regimes, gated on how much observed-mu data the user has:

        - ``"diverse_uncertain"``: regression is fit; pair one high-
          predicted-mu food with one from the under-explored region of
          the embedding space (Yum-me Alg. 4 analog).
        - ``"heuristic"``: BT data exists but the regression has not
          been fit yet. Falls back to the simple "two recent uncompared
          meals" rule.
        - ``"bootstrap"``: zero observed mu yet. Returned by
          ``_cold_start_pair`` (added in a later increment); for now
          falls back to heuristic, which gracefully returns ``None``
          when there is no consumption history either.

        All three selectors avoid pairs the user has already been shown
        within ``suggestion_session_window_minutes`` so the same pair is
        not asked twice in a row before BT refits (which would otherwise
        only happen every ``bradley_terry_refit_threshold`` comparisons).
        """
        recent_pair_keys = self._recent_pair_keys(db, actor.user_id)

        reg = db.get(PreferenceRegression, actor.user_id)
        if reg is not None and reg.feature_dim > 0:
            pair = self._diverse_uncertain_pair(db, actor, reg, recent_pair_keys)
            if pair is not None:
                a, b = pair
                return (
                    {"id": a["id"], "name": a["name"]},
                    {"id": b["id"], "name": b["name"]},
                    "diverse_uncertain",
                )

        ranked_count = db.scalar(
            select(func.count())
            .select_from(BradleyTerryParameter)
            .where(
                BradleyTerryParameter.user_id == actor.user_id,
                BradleyTerryParameter.item_type == "food_type",
            )
        ) or 0

        if ranked_count == 0:
            bootstrap = self._bootstrap_pair(db, actor, recent_pair_keys)
            if bootstrap is not None:
                a, b = bootstrap
                return (
                    {"id": a["id"], "name": a["name"]},
                    {"id": b["id"], "name": b["name"]},
                    "bootstrap",
                )

        heuristic = self._heuristic_recent_pair(db, actor, recent_pair_keys)
        if heuristic is not None:
            a, b = heuristic
            return (
                {"id": a["id"], "name": a["name"]},
                {"id": b["id"], "name": b["name"]},
                "heuristic",
            )
        return None

    def _recent_pair_keys(
        self, db: Session, user_id: UUID
    ) -> set[frozenset[UUID]]:
        """Pair keys the user has been asked about within the session window.

        Returned as ``frozenset({food_a_id, food_b_id})`` so orientation
        and item type don't matter — pairs are identity-based on UUIDs.
        Empty set when the window is non-positive (allows tests to
        disable dedup by overriding the setting).
        """
        window = get_settings().suggestion_session_window_minutes
        if window <= 0:
            return set()
        cutoff = datetime.now(UTC) - timedelta(minutes=window)
        rows = db.execute(
            select(
                PreferenceComparison.food_a_id, PreferenceComparison.food_b_id
            ).where(
                PreferenceComparison.user_id == user_id,
                PreferenceComparison.occurred_at >= cutoff,
            )
        ).all()
        return {frozenset({row.food_a_id, row.food_b_id}) for row in rows}

    def _bootstrap_pair(
        self,
        db: Session,
        actor: AuthContext,
        recent_pair_keys: set[frozenset[UUID]],
    ) -> tuple[dict, dict] | None:
        """Resolve curated exemplar names against the catalog and pick a
        same-macro pair. Returns ``None`` if too few exemplars exist in
        the local FoodType catalog yet — the heuristic path will then
        attempt a fallback.
        """
        import numpy as np

        from app.components.food_database.models import FoodType
        from app.components.recommendation.cold_start import (
            EXEMPLAR_NAMES,
            BootstrapFood,
            pick_bootstrap_pair,
        )

        # Pull catalog rows whose name (case-insensitively) matches any
        # of the curated exemplars across every macro.
        wanted_names: set[str] = set()
        for names in EXEMPLAR_NAMES.values():
            wanted_names.update(names)

        rows = db.execute(
            select(FoodType.id, FoodType.name).where(
                func.lower(FoodType.name).in_(wanted_names)
            )
        ).all()
        if not rows:
            return None

        food_id_by_lower_name: dict[str, tuple[UUID, str]] = {}
        for row in rows:
            key = row.name.lower()
            food_id_by_lower_name.setdefault(key, (row.id, row.name))

        # The curated EXEMPLAR_NAMES list is authoritative for the
        # macro tag — we trust it rather than re-resolving each food
        # against the family's free-form category taxonomy. The
        # recommendation composer itself no longer uses macro buckets.
        exemplars_by_macro: dict[str, list[BootstrapFood]] = {}
        for macro, names in EXEMPLAR_NAMES.items():
            bucket: list[BootstrapFood] = []
            for name in names:
                pair = food_id_by_lower_name.get(name)
                if pair is None:
                    continue
                food_id, display_name = pair
                bucket.append(
                    BootstrapFood(
                        food_type_id=food_id, name=display_name, macro=macro
                    )
                )
            exemplars_by_macro[macro] = bucket

        # Exclude any food the user has already been compared on.
        compared_ids: set[UUID] = set(
            db.scalars(
                select(BradleyTerryParameter.item_id).where(
                    BradleyTerryParameter.user_id == actor.user_id,
                    BradleyTerryParameter.item_type == "food_type",
                )
            ).all()
        )

        rng = np.random.default_rng()
        picked = pick_bootstrap_pair(
            exemplars_by_macro=exemplars_by_macro,
            already_compared_food_ids=compared_ids,
            rng=rng,
            recent_pair_keys=recent_pair_keys,
        )
        if picked is None:
            return None
        a, b = picked
        return (
            {"id": a.food_type_id, "name": a.name},
            {"id": b.food_type_id, "name": b.name},
        )

    def _heuristic_recent_pair(
        self,
        db: Session,
        actor: AuthContext,
        recent_pair_keys: set[frozenset[UUID]],
    ) -> tuple[dict, dict] | None:
        from app.components.food_database.models import FoodType
        from app.components.inventory.models import FoodItem
        from app.components.nutrition.models import Meal, MealItem

        compared_food_ids = set(
            db.scalars(
                select(BradleyTerryParameter.item_id).where(
                    BradleyTerryParameter.user_id == actor.user_id,
                    BradleyTerryParameter.item_type == "food_type",
                )
            ).all()
        )

        rows = db.execute(
            select(FoodType.id, FoodType.name, func.max(Meal.occurred_at).label("last_eaten"))
            .join(FoodItem, FoodItem.food_type_id == FoodType.id)
            .join(MealItem, MealItem.food_item_id == FoodItem.id)
            .join(Meal, Meal.id == MealItem.meal_id)
            .where(Meal.user_id == actor.user_id)
            .group_by(FoodType.id, FoodType.name)
            .order_by(func.max(Meal.occurred_at).desc())
            .limit(20)
        ).all()
        uncompared = [r for r in rows if r.id not in compared_food_ids]
        if len(uncompared) < 2:
            return None
        # Walk pairs in recency order (rows are already ordered by
        # ``max(occurred_at) desc``) and return the first whose key
        # isn't in the session window. The BT refit threshold can hide
        # a fresh comparison from ``compared_food_ids`` for up to
        # ``bradley_terry_refit_threshold`` calls, so without this
        # filter the deterministic top-2 pick would keep re-offering
        # the same pair within a session.
        for i in range(len(uncompared)):
            for j in range(i + 1, len(uncompared)):
                a, b = uncompared[i], uncompared[j]
                if frozenset({a.id, b.id}) in recent_pair_keys:
                    continue
                return (
                    {"id": a.id, "name": a.name},
                    {"id": b.id, "name": b.name},
                )
        return None

    def _diverse_uncertain_pair(
        self,
        db: Session,
        actor: AuthContext,
        reg: PreferenceRegression,
        recent_pair_keys: set[frozenset[UUID]],
    ) -> tuple[dict, dict] | None:
        """Yum-me Alg. 4 analog over the cached food-name embeddings.

        Builds ``ProbeCandidate`` rows for foods in the BT-ranked set
        (``has_observed_mu=True``) and a bounded ANN slice of the rest
        (un-observed, ranked by cosine distance from the observed
        centroid). Calls ``probe_selector.select_probe_pair`` for the
        actual pick. The ANN slice mirrors ``_predict_novel_mu``'s
        pruning step — same index, same currency-free shape since
        probe selection is independent of cost.
        """
        import numpy as np

        from app.components.food_database.models import FoodType, FoodTypeEmbedding
        from app.components.recommendation.probe_selector import (
            ProbeCandidate,
            select_probe_pair,
        )

        ranked_ids: set[UUID] = set(
            db.scalars(
                select(BradleyTerryParameter.item_id).where(
                    BradleyTerryParameter.user_id == actor.user_id,
                    BradleyTerryParameter.item_type == "food_type",
                )
            ).all()
        )
        if not ranked_ids:
            return None

        ranked_embeddings = self._ensure_food_embeddings(db, ranked_ids)
        if not ranked_embeddings:
            return None

        ranked_matrix = np.asarray(list(ranked_embeddings.values()), dtype=np.float64)
        centroid = ranked_matrix.mean(axis=0)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
        centroid_list = centroid.tolist()

        weights = np.asarray(reg.weights, dtype=np.float64)
        if weights.shape[0] != ranked_matrix.shape[1]:
            return None

        ann_rows = db.execute(
            select(
                FoodType.id,
                FoodType.name,
                FoodTypeEmbedding.embedding,
            )
            .join(FoodTypeEmbedding, FoodTypeEmbedding.food_type_id == FoodType.id)
            .where(FoodTypeEmbedding.food_type_id.notin_(ranked_ids))
            .order_by(FoodTypeEmbedding.embedding.cosine_distance(centroid_list))
            .limit(500)
        ).all()
        if not ann_rows:
            return None

        ranked_food_rows = db.execute(
            select(FoodType.id, FoodType.name).where(FoodType.id.in_(ranked_ids))
        ).all()
        name_by_id = {row.id: row.name for row in ranked_food_rows}

        probes: list[ProbeCandidate] = []
        for food_id, vec in ranked_embeddings.items():
            probes.append(
                ProbeCandidate(
                    food_type_id=food_id,
                    name=name_by_id.get(food_id, ""),
                    feature=np.asarray(vec, dtype=np.float64),
                    has_observed_mu=True,
                    predicted_mu=0.0,
                )
            )
        for row in ann_rows:
            vec = np.asarray(list(row.embedding), dtype=np.float64)
            probes.append(
                ProbeCandidate(
                    food_type_id=row.id,
                    name=row.name,
                    feature=vec,
                    has_observed_mu=False,
                    predicted_mu=float(vec @ weights),
                )
            )

        rng = np.random.default_rng()
        chosen = select_probe_pair(
            probes, rng=rng, recent_pair_keys=recent_pair_keys
        )
        if chosen is None:
            return None
        a, b = chosen
        return (
            {"id": a.food_type_id, "name": a.name},
            {"id": b.food_type_id, "name": b.name},
        )

    def fit(self, db: Session, actor: AuthContext) -> tuple[int, int, int | None]:
        total, iters = self._fit_model(db, actor.user_id)
        meta = db.get(ModelMetadata, actor.user_id)
        regression_n = meta.regression_n_items if meta is not None else None
        return total, iters, regression_n

    def regression_diagnostic(
        self, db: Session, actor: AuthContext
    ) -> PreferenceRegression | None:
        return db.get(PreferenceRegression, actor.user_id)

    def preference_score(
        self, db: Session, actor: AuthContext, food_id: UUID
    ) -> float:
        mu_rows = db.execute(
            select(BradleyTerryParameter.item_id, BradleyTerryParameter.mu).where(
                BradleyTerryParameter.user_id == actor.user_id
            )
        ).all()
        if not mu_rows:
            raise ResourceNotFoundError("No preference model data for user")

        mus = [row.mu for row in mu_rows]
        item_ids = [row.item_id for row in mu_rows]
        if food_id not in item_ids:
            raise ResourceNotFoundError("Food has no preference score")

        import numpy as np

        percentiles = rank_to_percentile(np.array(mus))
        idx = item_ids.index(food_id)
        return float(percentiles[idx])

    # ----- recommendation -----

    def recommend(
        self,
        db: Session,
        actor: AuthContext,
        *,
        meal_type: str,
        previous_meals_today: list[dict],
    ) -> tuple[str, list[dict]]:
        goal = self._nutrition.get_goal(db, actor)
        if goal is None:
            raise ValidationFailedError("User has no nutrition goals set")

        target = allocate(
            DailyGoal(
                protein=goal.protein_target,
                carbs=goal.carbs_target,
                fat=goal.fat_target,
                calories=goal.calories_target,
            ),
            meal_type,
            previous_meals_today,
        )

        # Resolve the family's preferred currency + region once. The
        # candidate filter excludes items in other currencies so cost
        # comparisons stay meaningful; region is forwarded to the
        # PriceService so government-source rows can pick the right
        # sub-national series. The response echoes the currency so the
        # frontend can render `total_cost` correctly.
        from app.components.user.models import Family

        family = db.get(Family, actor.family_id)
        if family is None:
            currency = DEFAULT_CURRENCY
            region: str | None = None
        else:
            currency = family.currency_code
            region = family.region_code

        candidates = self._load_candidates(db, actor, currency=currency, region=region)
        if not candidates:
            return currency, []

        composed = compose_meal(candidates, target)
        if not composed:
            return currency, []

        mu_rows = db.execute(
            select(BradleyTerryParameter.mu).where(
                BradleyTerryParameter.user_id == actor.user_id
            )
        ).all()
        mu_distribution = [row.mu for row in mu_rows]

        results: list[dict] = []
        for meal in composed:
            results.append(self._format_meal(meal, target, mu_distribution))

        # Persist history.
        for result in results:
            db.add(
                RecommendationHistory(
                    id=uuid7(),
                    user_id=actor.user_id,
                    meal_type=meal_type,
                    recommended_at=datetime.now(UTC),
                    recommended_meal=result,
                )
            )
        db.flush()

        return currency, results

    # ----- internals -----

    def _ensure_food_embeddings(
        self, db: Session, food_type_ids: Iterable[UUID]
    ) -> dict[UUID, list[float]]:
        """Return cached name embeddings, encoding any missing/stale rows.

        Mirrors CategorizationService._backfill_missing_embeddings. The
        embedding model name is taken from settings; rows produced by a
        different model are treated as stale and re-encoded. Failures of
        the heavy sentence-transformers backend are swallowed so callers
        can degrade gracefully — the returned mapping simply omits the
        food in that case, and downstream features can fall back to
        observed-mu-only behaviour.
        """
        ids = list({fid for fid in food_type_ids})
        if not ids:
            return {}

        model_name = get_settings().embedding_model_name
        rows = db.execute(
            select(
                FoodType.id,
                FoodType.name,
                FoodTypeEmbedding.embedding,
                FoodTypeEmbedding.model_name,
            )
            .outerjoin(FoodTypeEmbedding, FoodTypeEmbedding.food_type_id == FoodType.id)
            .where(FoodType.id.in_(ids))
        ).all()

        result: dict[UUID, list[float]] = {}
        stale: list[tuple[UUID, str]] = []
        for row in rows:
            if row.embedding is not None and row.model_name == model_name:
                result[row.id] = list(row.embedding)
            else:
                stale.append((row.id, row.name))

        if not stale:
            return result

        try:
            vectors = self._embedding_service.embed_many([name for _, name in stale])
        except Exception:  # pragma: no cover - heavy dep not available
            return result

        for (food_type_id, _name), vec in zip(stale, vectors, strict=True):
            existing = db.get(FoodTypeEmbedding, food_type_id)
            if existing is None:
                db.add(
                    FoodTypeEmbedding(
                        food_type_id=food_type_id,
                        embedding=vec,
                        model_name=model_name,
                    )
                )
            else:
                existing.embedding = vec
                existing.model_name = model_name
            result[food_type_id] = list(vec)
        db.flush()
        return result

    def _ensure_recipe_embeddings(
        self, db: Session, template_ids: Iterable[UUID]
    ) -> dict[UUID, list[float]]:
        """Return cached name embeddings for templates, backfilling stale rows.

        Mirrors ``_ensure_food_embeddings`` for recipe templates. The
        ridge regression trains and predicts over a unified name-embedding
        space; food and recipe vectors are drawn from the same encoder
        with the same dimension, so the two embedding tables differ only
        in the foreign key.
        """
        ids = list({tid for tid in template_ids})
        if not ids:
            return {}

        model_name = get_settings().embedding_model_name
        rows = db.execute(
            select(
                RecipeTemplate.id,
                RecipeTemplate.name,
                RecipeTemplateEmbedding.embedding,
                RecipeTemplateEmbedding.model_name,
            )
            .outerjoin(
                RecipeTemplateEmbedding,
                RecipeTemplateEmbedding.template_id == RecipeTemplate.id,
            )
            .where(RecipeTemplate.id.in_(ids))
        ).all()

        result: dict[UUID, list[float]] = {}
        stale: list[tuple[UUID, str]] = []
        for row in rows:
            if row.embedding is not None and row.model_name == model_name:
                result[row.id] = list(row.embedding)
            else:
                stale.append((row.id, row.name))

        if not stale:
            return result

        try:
            vectors = self._embedding_service.embed_many([name for _, name in stale])
        except Exception:  # pragma: no cover - heavy dep not available
            return result

        for (template_id, _name), vec in zip(stale, vectors, strict=True):
            existing = db.get(RecipeTemplateEmbedding, template_id)
            if existing is None:
                db.add(
                    RecipeTemplateEmbedding(
                        template_id=template_id,
                        embedding=vec,
                        model_name=model_name,
                    )
                )
            else:
                existing.embedding = vec
                existing.model_name = model_name
            result[template_id] = list(vec)
        db.flush()
        return result

    def _load_candidates(
        self, db: Session, actor: AuthContext, *, currency: str, region: str | None
    ) -> list[Candidate]:
        """Build the recommendation candidate pool.

        Candidates come from two sources, combined into one list:

        - **Ranked**: foods for which the user has a Bradley-Terry mu in
          ``bradley_terry_parameters``. The mu is the observed value.
        - **Novel**: foods from the broader catalog scored by the per-user
          ridge predictor (``preference_regression.weights``). Only
          produced when a regression row exists for the user.

        The active family's inventory is consulted only to set the
        informational ``in_inventory`` flag on each candidate — it never
        filters or reorders. Foods with all-zero macros are dropped
        (degenerate; cannot contribute to any nutrient stage). Cost per
        100g comes from PriceService in the family currency; foods with
        no price observation get ``+inf``, which the composer maps to a
        large finite penalty so they're picked last when nothing
        cheaper is available.
        """
        import numpy as np

        from app.components.food_database.models import FoodType

        # 1. Ranked food_types with observed mu.
        ranked_rows = db.execute(
            select(BradleyTerryParameter.item_id, BradleyTerryParameter.mu).where(
                BradleyTerryParameter.user_id == actor.user_id,
                BradleyTerryParameter.item_type == "food_type",
            )
        ).all()
        ranked_mu: dict[UUID, float] = {row.item_id: float(row.mu) for row in ranked_rows}
        ranked_ids = set(ranked_mu)

        # 2. Inventory (informational).
        inventory_ids = self._load_active_inventory_food_ids(
            db, actor.family_id, currency
        )

        # 3. Novel set, only when regression has been fit.
        novel_mu: dict[UUID, float] = {}
        novel_recipe_mu: dict[UUID, float] = {}
        reg = db.get(PreferenceRegression, actor.user_id)
        if reg is not None and reg.feature_dim > 0:
            weights = np.asarray(reg.weights, dtype=np.float64)
            novel_mu = self._predict_novel_mu(
                db,
                actor=actor,
                weights=weights,
                ranked_ids=ranked_ids,
                currency=currency,
            )
            ranked_template_ids = {
                row.item_id
                for row in db.execute(
                    select(BradleyTerryParameter.item_id).where(
                        BradleyTerryParameter.user_id == actor.user_id,
                        BradleyTerryParameter.item_type == "recipe",
                    )
                ).all()
            }
            novel_recipe_mu = self._predict_novel_recipe_mu(
                db,
                actor=actor,
                weights=weights,
                ranked_template_ids=ranked_template_ids,
            )

        all_ids: list[UUID] = list(ranked_ids | set(novel_mu))
        if not all_ids:
            return []

        food_rows = db.execute(
            select(
                FoodType.id,
                FoodType.name,
                FoodType.protein_per_100g,
                FoodType.carbs_per_100g,
                FoodType.fat_per_100g,
                FoodType.calories_per_100g,
            ).where(FoodType.id.in_(all_ids))
        ).all()
        food_by_id = {row.id: row for row in food_rows}

        prices = self._price_service.get_prices_bulk(
            db,
            all_ids,
            currency=currency,
            region=region,
            actor=actor,
        )

        candidates: list[Candidate] = []
        for food_id in all_ids:
            food = food_by_id.get(food_id)
            if food is None:
                continue
            if (
                float(food.protein_per_100g) <= 0
                and float(food.carbs_per_100g) <= 0
                and float(food.fat_per_100g) <= 0
            ):
                continue
            if food_id in ranked_mu:
                mu = ranked_mu[food_id]
                source: Literal["ranked", "novel"] = "ranked"
            else:
                mu = novel_mu[food_id]
                source = "novel"
            price = prices.get(food_id)
            cost_per_100g = price.price_per_100g if price is not None else float("inf")
            candidates.append(
                Candidate(
                    food_type_id=food.id,
                    name=food.name,
                    protein_per_100g=float(food.protein_per_100g),
                    carbs_per_100g=float(food.carbs_per_100g),
                    fat_per_100g=float(food.fat_per_100g),
                    calories_per_100g=float(food.calories_per_100g),
                    cost_per_100g=cost_per_100g,
                    mu=mu,
                    source=source,
                    in_inventory=food_id in inventory_ids,
                )
            )

        candidates.extend(
            self._load_recipe_candidates(
                db,
                actor,
                currency=currency,
                region=region,
                novel_mu_by_template=novel_recipe_mu,
            )
        )
        return candidates

    def _load_recipe_candidates(
        self,
        db: Session,
        actor: AuthContext,
        *,
        currency: str,
        region: str | None,
        novel_mu_by_template: dict[UUID, float] | None = None,
    ) -> list[Candidate]:
        """Expand recipe-BT and novel-predicted recipes into vertex Candidates.

        Every vertex for a template shares that template's mu (a
        preference for "stir fry" is a preference for the dish, not for
        one particular protein-leaning instantiation). Ranked templates
        carry observed Bradley-Terry mu; novel templates carry the
        ridge-predicted mu and the resulting Candidates are tagged
        ``source='novel'``. Each vertex enters the MILP candidate pool
        with its own full per-100g macro vector and competes with whole
        foods on equal footing — no bucket assignment is needed.
        """
        recipe_rows = db.execute(
            select(BradleyTerryParameter.item_id, BradleyTerryParameter.mu).where(
                BradleyTerryParameter.user_id == actor.user_id,
                BradleyTerryParameter.item_type == "recipe",
            )
        ).all()
        ranked_mu: dict[UUID, float] = {
            row.item_id: float(row.mu) for row in recipe_rows
        }

        novel_mu = dict(novel_mu_by_template or {})
        # Defensive: a freshly-fit user could in principle have both a
        # ranked mu and a novel prediction for the same template if
        # ``ranked_template_ids`` was computed before a concurrent
        # comparison landed. Observed mu wins.
        for tid in ranked_mu:
            novel_mu.pop(tid, None)

        all_template_ids = list(ranked_mu) + list(novel_mu)
        if not all_template_ids:
            return []

        templates = db.scalars(
            select(RecipeTemplate).where(
                RecipeTemplate.id.in_(all_template_ids),
                RecipeTemplate.family_id == actor.family_id,
            )
        ).all()
        name_by_id = {t.id: t.name for t in templates}

        candidates: list[Candidate] = []
        sources: list[tuple[UUID, float, Literal["ranked", "novel"]]] = (
            [(tid, mu, "ranked") for tid, mu in ranked_mu.items()]
            + [(tid, mu, "novel") for tid, mu in novel_mu.items()]
        )
        for template_id, mu, source in sources:
            if template_id not in name_by_id:
                # Stale BT row from a former family or a deleted
                # template — and on the novel path the same race
                # against RLS scoping. Silently skip; fitting will
                # eventually drop the orphan BT row via the on-delete
                # cascade once the user records another comparison.
                continue
            try:
                vertices = self._recipe_service.get_or_refresh_envelope(
                    db, actor, template_id, currency=currency, region=region
                )
            except ResourceNotFoundError:
                continue
            template_name = name_by_id[template_id]
            for vertex in vertices:
                cost = (
                    float("inf")
                    if vertex.cost_per_100g is None
                    else float(vertex.cost_per_100g)
                )
                human_label = _VERTEX_HUMAN_LABEL.get(vertex.label, vertex.label)
                candidates.append(
                    Candidate(
                        food_type_id=_synthetic_recipe_food_id(template_id, vertex.label),
                        name=f"{template_name} · {human_label}",
                        protein_per_100g=vertex.protein_per_100g,
                        carbs_per_100g=vertex.carbs_per_100g,
                        fat_per_100g=vertex.fat_per_100g,
                        calories_per_100g=vertex.calories_per_100g,
                        cost_per_100g=cost,
                        mu=mu,
                        source=source,
                        in_inventory=False,
                        recipe_template_id=template_id,
                        recipe_vertex_label=vertex.label,
                        recipe_instantiation=_instantiation_to_tuple(vertex),
                    )
                )
        return candidates

    def _load_active_inventory_food_ids(
        self, db: Session, family_id: UUID, currency: str
    ) -> set[UUID]:
        """Return food_type_ids the family currently has positive remaining
        quantity of in the requested currency. Informational only — used
        to set ``Candidate.in_inventory``, not to filter the pool.
        """
        from app.components.inventory.models import FoodItem, InventoryEvent

        decr = (
            select(
                InventoryEvent.food_item_id,
                func.coalesce(func.sum(InventoryEvent.quantity_affected), 0).label("decr_total"),
            )
            .where(InventoryEvent.event_type.in_(("CONSUMED", "COOKED_INTO", "DISPOSED")))
            .group_by(InventoryEvent.food_item_id)
            .subquery()
        )

        rows = db.execute(
            select(
                FoodItem.food_type_id,
                FoodItem.initial_quantity,
                func.coalesce(decr.c.decr_total, 0).label("decr_total"),
            )
            .outerjoin(decr, decr.c.food_item_id == FoodItem.id)
            .where(
                FoodItem.family_id == family_id,
                FoodItem.currency_code == currency,
            )
        ).all()

        ids: set[UUID] = set()
        for row in rows:
            if float(row.initial_quantity) - float(row.decr_total) > 0:
                ids.add(row.food_type_id)
        return ids

    def _predict_novel_mu(
        self,
        db: Session,
        *,
        actor: AuthContext,
        weights,  # numpy array
        ranked_ids: set[UUID],
        currency: str,
        ann_candidate_limit: int = 2000,
        final_top_k: int = 500,
    ) -> dict[UUID, float]:
        """Score catalog foods the user has not been compared on.

        Step 1: restrict to FoodTypes that have either a PriceService
        observation in the active currency or any FoodCategoryAssignment
        (the latter is a 'this food was validated by some family' proxy
        that prevents the pool from being polluted by half-imported
        OpenFoodFacts entries that no one has ever touched).

        Step 2: ANN-prune to the ``ann_candidate_limit`` foods closest
        (cosine distance) to the centroid of the user's ranked-item
        embeddings. Keeps prediction work bounded even for huge catalogs.

        Step 3: predict mu via ``weights · embedding``; return the top
        ``final_top_k`` by predicted mu. No per-category cap is applied
        — the MILP composer chooses freely across the full pool.
        """
        import numpy as np

        from app.components.categorization.models import FoodCategoryAssignment
        from app.components.food_database.models import FoodPrice, FoodTypeEmbedding

        if not ranked_ids:
            return {}

        ranked_embeddings = self._ensure_food_embeddings(db, ranked_ids)
        if not ranked_embeddings:
            return {}

        ranked_matrix = np.asarray(
            list(ranked_embeddings.values()), dtype=np.float64
        )
        centroid = ranked_matrix.mean(axis=0)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
        centroid_list = centroid.tolist()

        priced = select(FoodPrice.food_type_id).where(
            FoodPrice.currency_code == currency
        )
        categorised = select(FoodCategoryAssignment.food_type_id)

        ann_rows = db.execute(
            select(FoodTypeEmbedding.food_type_id, FoodTypeEmbedding.embedding)
            .where(
                FoodTypeEmbedding.food_type_id.notin_(ranked_ids),
                FoodTypeEmbedding.food_type_id.in_(priced.union(categorised)),
            )
            .order_by(FoodTypeEmbedding.embedding.cosine_distance(centroid_list))
            .limit(ann_candidate_limit)
        ).all()
        if not ann_rows:
            return {}

        ids = [row.food_type_id for row in ann_rows]
        X = np.asarray([list(row.embedding) for row in ann_rows], dtype=np.float64)
        if X.shape[1] != weights.shape[0]:
            # Embedding dimension drift (model swap). Don't pretend a
            # stale predictor knows anything about new embeddings.
            return {}
        scores = X @ weights

        # Top-K by predicted mu.
        if scores.shape[0] > final_top_k:
            top_idx = np.argpartition(-scores, final_top_k - 1)[:final_top_k]
        else:
            top_idx = np.arange(scores.shape[0])
        return {ids[i]: float(scores[i]) for i in top_idx}

    def _predict_novel_recipe_mu(
        self,
        db: Session,
        *,
        actor: AuthContext,
        weights,  # numpy array
        ranked_template_ids: set[UUID],
    ) -> dict[UUID, float]:
        """Score recipe templates the user has not been compared on.

        Templates are family-scoped and few enough per family that no
        ANN-prune step is needed — we simply embed every template the
        active family can see (its own plus those shared with it) that
        the user has no Bradley-Terry mu for, and predict mu via the
        same ridge weights used for food candidates. Vertex expansion
        happens later in ``_load_recipe_candidates``.
        """
        import numpy as np

        unseen_rows = db.execute(
            select(RecipeTemplate.id).where(
                RecipeTemplate.family_id == actor.family_id,
                RecipeTemplate.id.notin_(ranked_template_ids),
            )
        ).all()
        unseen_ids = [row.id for row in unseen_rows]
        if not unseen_ids:
            return {}

        embeddings = self._ensure_recipe_embeddings(db, unseen_ids)
        if not embeddings:
            return {}

        ids = [tid for tid in unseen_ids if tid in embeddings]
        X = np.asarray([embeddings[tid] for tid in ids], dtype=np.float64)
        if X.shape[1] != weights.shape[0]:
            # Embedding dimension drift (model swap); refuse to extrapolate.
            return {}
        scores = X @ weights
        return {ids[i]: float(scores[i]) for i in range(len(ids))}

    def _format_meal(
        self,
        meal,  # noqa: ANN001
        target: MealTarget,
        mu_distribution: list[float],
    ) -> dict:
        from app.components.recommendation.composer import (
            aggregate_preference_percentile,
        )

        pref_score = aggregate_preference_percentile(meal, mu_distribution)
        # UUIDs are stringified before this dict is returned: the same
        # dict is both echoed via the API response (Pydantic accepts
        # str for UUID fields) and stored in ``RecommendationHistory.
        # recommended_meal`` (a JSONB column whose serializer is the
        # stdlib ``json`` encoder, which can't dump UUID objects).
        return {
            "components": [
                {
                    "food_type_id": str(c.food_type_id),
                    "food_type": c.name,
                    "quantity": round(c.grams, 1),
                    "unit": "g",
                    "source": c.source,
                    "in_inventory": c.in_inventory,
                    "recipe_template_id": (
                        None
                        if c.recipe_template_id is None
                        else str(c.recipe_template_id)
                    ),
                    "recipe_vertex_label": c.recipe_vertex_label,
                    "recipe_instantiation": (
                        None
                        if c.recipe_instantiation is None
                        else [
                            {
                                "category_id": a[0],
                                "fraction": a[1],
                                "suggested_food_type_id": a[2],
                                "suggested_food_name": a[3],
                            }
                            for a in c.recipe_instantiation
                        ]
                    ),
                }
                for c in meal.components
            ],
            "totals": {
                "protein": round(meal.total_protein, 1),
                "carbs": round(meal.total_carbs, 1),
                "fat": round(meal.total_fat, 1),
                "calories": round(meal.total_calories, 1),
            },
            # When any component has no known price (PriceService returned None),
            # its cost_per_100g is +inf; the resulting total_cost is infinite and
            # is not meaningful to render. Report `None` so the frontend can show
            # "price unavailable" instead of a misleading number.
            "total_cost": (
                None
                if not _is_finite_cost(meal.total_cost)
                else round(meal.total_cost, 2)
            ),
            "preference_score": round(pref_score, 1),
            "deviations": {
                "protein_dev": abs(meal.total_protein - target.protein),
                "carbs_dev": abs(meal.total_carbs - target.carbs),
                "fat_dev": abs(meal.total_fat - target.fat),
                "calories_dev": abs(meal.total_calories - target.calories),
            },
        }

    def _fit_model(self, db: Session, user_id: UUID) -> tuple[int, int]:
        rows = db.execute(
            select(
                PreferenceComparison.food_a_id,
                PreferenceComparison.food_a_type,
                PreferenceComparison.food_b_id,
                PreferenceComparison.food_b_type,
                PreferenceComparison.chosen_food_id,
            ).where(PreferenceComparison.user_id == user_id)
        ).all()

        item_index: dict[tuple[str, UUID], int] = {}
        ordered_items: list[tuple[str, UUID]] = []
        for row in rows:
            for item in (
                (row.food_a_type, row.food_a_id),
                (row.food_b_type, row.food_b_id),
            ):
                if item not in item_index:
                    item_index[item] = len(ordered_items)
                    ordered_items.append(item)

        comparisons: list[tuple[int, int]] = []
        for row in rows:
            a_idx = item_index[(row.food_a_type, row.food_a_id)]
            b_idx = item_index[(row.food_b_type, row.food_b_id)]
            winner = a_idx if row.chosen_food_id == row.food_a_id else b_idx
            loser = b_idx if winner == a_idx else a_idx
            comparisons.append((winner, loser))

        result = fit_bradley_terry(len(ordered_items), comparisons)

        # Upsert parameters.
        for idx, (item_type, item_id) in enumerate(ordered_items):
            row = db.get(BradleyTerryParameter, (user_id, item_id, item_type))
            mu_value = float(result.mu[idx])
            if row is None:
                db.add(
                    BradleyTerryParameter(
                        user_id=user_id,
                        item_id=item_id,
                        item_type=item_type,
                        mu=mu_value,
                    )
                )
            else:
                row.mu = mu_value
                row.last_updated = datetime.now(UTC)

        meta = db.get(ModelMetadata, user_id)
        if meta is None:
            meta = ModelMetadata(user_id=user_id)
            db.add(meta)
        meta.last_fit_timestamp = datetime.now(UTC)
        meta.last_fit_comparison_count = meta.total_comparisons
        meta.convergence_iterations = result.iterations

        self._fit_regression(
            db,
            user_id,
            ordered_items=ordered_items,
            mu_values=result.mu,
            meta=meta,
        )

        db.flush()
        return len(ordered_items), result.iterations

    def _fit_regression(
        self,
        db: Session,
        user_id: UUID,
        *,
        ordered_items: list[tuple[str, UUID]],
        mu_values,  # noqa: ANN001 - numpy array
        meta: ModelMetadata,
    ) -> None:
        """Fit a ridge regression mu_hat = w · embedding(name).

        Trained over the union of food-name and recipe-template-name
        embeddings — both are drawn from the same encoder with the same
        dimension, so the model learns a single name → mu map that
        generalises across item types. Skipped when there are too few
        embedded items or when all mu values collapse to ~0 (a
        degenerate BT fit yields no usable signal). On skip we delete
        any existing preference_regression row so a stale predictor
        never lingers.
        """
        import numpy as np

        settings = get_settings()

        food_type_indices = [
            idx for idx, (item_type, _) in enumerate(ordered_items) if item_type == "food_type"
        ]
        food_type_ids = [ordered_items[idx][1] for idx in food_type_indices]
        recipe_indices = [
            idx for idx, (item_type, _) in enumerate(ordered_items) if item_type == "recipe"
        ]
        recipe_ids = [ordered_items[idx][1] for idx in recipe_indices]

        # Pre-flight on the BT signal across all item types: we want
        # enough rows *and* a non-trivial mu spread to bother fitting.
        all_indices = food_type_indices + recipe_indices
        if len(all_indices) < settings.ridge_min_training_items or not np.any(
            np.abs(np.asarray([mu_values[i] for i in all_indices])) > 1e-9
        ):
            existing = db.get(PreferenceRegression, user_id)
            if existing is not None:
                db.delete(existing)
            meta.regression_last_fit_timestamp = None
            meta.regression_n_items = None
            return

        food_embeddings = self._ensure_food_embeddings(db, food_type_ids)
        recipe_embeddings = self._ensure_recipe_embeddings(db, recipe_ids)
        # Keep only items we actually have a vector for (heavy backend
        # may be unavailable in some environments; degrade gracefully).
        usable_idx: list[tuple[int, UUID, str]] = []
        for idx, item_id in zip(food_type_indices, food_type_ids, strict=True):
            if item_id in food_embeddings:
                usable_idx.append((idx, item_id, "food_type"))
        for idx, item_id in zip(recipe_indices, recipe_ids, strict=True):
            if item_id in recipe_embeddings:
                usable_idx.append((idx, item_id, "recipe"))

        if len(usable_idx) < settings.ridge_min_training_items:
            existing = db.get(PreferenceRegression, user_id)
            if existing is not None:
                db.delete(existing)
            meta.regression_last_fit_timestamp = None
            meta.regression_n_items = None
            return

        X = np.asarray(
            [
                (food_embeddings if kind == "food_type" else recipe_embeddings)[item_id]
                for _idx, item_id, kind in usable_idx
            ],
            dtype=np.float64,
        )
        y = np.asarray(
            [float(mu_values[idx]) for idx, _item_id, _kind in usable_idx],
            dtype=np.float64,
        )

        fit = fit_ridge(X, y, ridge_lambda=settings.ridge_lambda)

        existing = db.get(PreferenceRegression, user_id)
        weights_list = fit.weights.tolist()
        if existing is None:
            db.add(
                PreferenceRegression(
                    user_id=user_id,
                    weights=weights_list,
                    feature_dim=X.shape[1],
                    ridge_lambda=fit.ridge_lambda,
                    n_training_items=fit.n_items,
                    r2_in_sample=fit.r2_in_sample,
                    model_name=settings.embedding_model_name,
                )
            )
        else:
            existing.weights = weights_list
            existing.feature_dim = X.shape[1]
            existing.ridge_lambda = fit.ridge_lambda
            existing.n_training_items = fit.n_items
            existing.r2_in_sample = fit.r2_in_sample
            existing.model_name = settings.embedding_model_name
            existing.last_fit_timestamp = datetime.now(UTC)

        meta.regression_last_fit_timestamp = datetime.now(UTC)
        meta.regression_n_items = fit.n_items
