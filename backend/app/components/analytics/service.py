from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.components.categorization.models import Category, FoodCategoryAssignment
from app.components.food_database.models import FoodType
from app.components.inventory.models import FoodItem, InventoryEvent
from app.components.nutrition.models import Meal, MealItem
from app.shared.auth import AuthContext
from app.shared.exceptions import ValidationFailedError

logger = logging.getLogger(__name__)

BreakdownMode = Literal["recipes", "ingredients"]

# Recursion guard for prepared-dish ingredient expansion. Real chains
# (raw → cooked rice → fried rice) rarely exceed depth 3-4; cap at 10
# so a defective data path can't lock up a request.
MAX_EXPANSION_DEPTH = 10


@dataclass(frozen=True)
class ExpandedLeaf:
    """One terminal ingredient reached by recursively walking the
    COOKED_INTO graph from a given food_item. The math each caller does
    with it is the same: multiply the share-per-parent-gram by the
    consumed quantity to get the realized contribution.
    """

    leaf_food_type_id: UUID
    leaf_food_type_name: str
    leaf_category_id: UUID | None
    leaf_parent_category_id: UUID | None
    # Grams of this leaf inside one gram of the input food_item. For
    # raw inputs this is 1.0; for prepared dishes it's the product of
    # source-fractions along the cook chain.
    leaf_grams_per_parent_gram: float
    leaf_cost_per_leaf_gram: float  # 0 when the leaf has no cost
    leaf_protein_per_100g: float
    leaf_carbs_per_100g: float
    leaf_fat_per_100g: float
    leaf_calories_per_100g: float


@dataclass
class _ExpansionContext:
    """Per-request scratch state for the leaf-expansion recursion.

    The cache keys on food_item_id since the same source might appear
    as an ingredient in multiple cooks during one request. Cached
    expansions are the leaves PER GRAM of the parent food_item, so
    callers multiply by their own consumed grams without further
    bookkeeping.
    """

    cache: dict[UUID, list[ExpandedLeaf]] = field(default_factory=dict)


class AnalyticsService:
    """Read-only analytics queries across the component schemas.

    All queries are scoped to the caller's active family (inventory /
    cost aggregates) or user (nutrition / meal aggregates) and rely on
    the standard RLS policies for defense-in-depth.
    """

    # ----- cost & nutrition by category -----

    def cost_by_category(
        self,
        db: Session,
        actor: AuthContext,
        start: date,
        end: date,
        breakdown_mode: BreakdownMode = "recipes",
    ) -> dict:
        """Cost is reckoned from meals, not from purchases.

        Each meal_item realizes a slice of the consumed food_item's
        cost: ``meal_item.quantity_grams × food_item.cost /
        food_item.initial_quantity``. Bulk purchases amortize across the
        meals that actually eat the food, so a 5 kg sack of rice doesn't
        spike one week's chart and vanish from the next.

        - ``recipes`` mode (default) groups by the consumed food's own
          category. Prepared dishes — which now carry a ``cost`` set at
          prepare time — land in the recipe's category.
        - ``ingredients`` mode expands prepared dishes through their
          COOKED_INTO chain to leaf raw ingredients and re-attributes
          the meal's cost share across the leaves' categories.
        """
        self._validate_range(start, end)
        start_dt = datetime.combine(start, datetime.min.time())
        end_dt = datetime.combine(end, datetime.max.time())

        if breakdown_mode == "recipes":
            return self._cost_by_category_recipes(db, actor, start_dt, end_dt)
        return self._cost_by_category_ingredients(db, actor, start_dt, end_dt)

    def _cost_by_category_recipes(
        self,
        db: Session,
        actor: AuthContext,
        start_dt: datetime,
        end_dt: datetime,
    ) -> dict:
        # Per-meal cost share, grouped by the food's own category. Uses
        # an outer join so meal_items whose food_type has no assignment
        # collapse into a single Uncategorized bucket.
        rows = db.execute(
            select(
                Category.id,
                Category.parent_category_id,
                Category.name,
                func.coalesce(
                    func.sum(
                        MealItem.quantity_grams
                        * FoodItem.cost
                        / func.nullif(FoodItem.initial_quantity, 0)
                    ),
                    0,
                ).label("total_cost"),
            )
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .join(FoodItem, FoodItem.id == MealItem.food_item_id)
            .outerjoin(
                FoodCategoryAssignment,
                (FoodCategoryAssignment.food_type_id == FoodItem.food_type_id)
                & (FoodCategoryAssignment.family_id == FoodItem.family_id),
            )
            .outerjoin(Category, Category.id == FoodCategoryAssignment.category_id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
                FoodItem.cost.isnot(None),
            )
            .group_by(Category.id, Category.parent_category_id, Category.name)
        ).all()

        categories: list[dict] = []
        total = 0.0
        uncategorized_total = 0.0
        for r in rows:
            value = float(r.total_cost or 0.0)
            total += value
            if r.id is None:
                uncategorized_total += value
            else:
                categories.append(
                    {
                        "category_id": r.id,
                        "parent_category_id": r.parent_category_id,
                        "name": r.name,
                        "total_cost": value,
                        "percentage": 0.0,  # filled in below
                    }
                )
        if uncategorized_total > 0:
            categories.append(
                {
                    "category_id": None,
                    "parent_category_id": None,
                    "name": "Uncategorized",
                    "total_cost": uncategorized_total,
                    "percentage": 0.0,
                }
            )
        categories.sort(key=lambda c: c["total_cost"], reverse=True)
        if total > 0:
            for c in categories:
                c["percentage"] = c["total_cost"] / total * 100.0
        return {"total_cost": total, "categories": categories}

    def _cost_by_category_ingredients(
        self,
        db: Session,
        actor: AuthContext,
        start_dt: datetime,
        end_dt: datetime,
    ) -> dict:
        # Per-meal cost share, but every meal_item is recursively expanded
        # into its leaf ingredients and the share is reattributed to the
        # leaves' categories.
        meal_item_rows = db.execute(
            select(MealItem.food_item_id, MealItem.quantity_grams)
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
            )
        ).all()

        ctx = _ExpansionContext()
        # category_id (or None) → (parent_category_id, name, total_cost)
        accum: dict[UUID | None, tuple[UUID | None, str, float]] = {}
        for row in meal_item_rows:
            leaves = self._expand_food_item_to_leaves(
                db, actor, row.food_item_id, ctx=ctx
            )
            for leaf in leaves:
                cost_share = (
                    float(row.quantity_grams)
                    * leaf.leaf_grams_per_parent_gram
                    * leaf.leaf_cost_per_leaf_gram
                )
                if cost_share <= 0:
                    continue
                key = leaf.leaf_category_id
                if key in accum:
                    parent_id, name, prev = accum[key]
                    accum[key] = (parent_id, name, prev + cost_share)
                else:
                    name = (
                        self._lookup_category_name(db, leaf.leaf_category_id)
                        if leaf.leaf_category_id is not None
                        else "Uncategorized"
                    )
                    accum[key] = (leaf.leaf_parent_category_id, name, cost_share)

        total = sum(v[2] for v in accum.values())
        categories = [
            {
                "category_id": cid,
                "parent_category_id": parent,
                "name": name,
                "total_cost": value,
                "percentage": (value / total * 100.0) if total > 0 else 0.0,
            }
            for cid, (parent, name, value) in accum.items()
        ]
        categories.sort(key=lambda c: c["total_cost"], reverse=True)
        return {"total_cost": total, "categories": categories}

    # ----- leaf-expansion helpers (shared by ingredients-mode endpoints) -----

    def _expand_food_item_to_leaves(
        self,
        db: Session,
        actor: AuthContext,
        food_item_id: UUID,
        depth: int = 0,
        ctx: _ExpansionContext | None = None,
    ) -> list[ExpandedLeaf]:
        """Walk the COOKED_INTO chain from ``food_item_id`` and return
        the leaf raw ingredients with cumulative cost/macro/share data.

        The recursion bottoms out at food_items whose food_type is not a
        prepared dish (``recipe_template_id IS NULL``) or that lack
        COOKED_INTO source events. Cycles can't exist by construction
        (cooks are append-only and reference older food_items) but the
        depth cap (``MAX_EXPANSION_DEPTH``) is a defensive guard.

        Per-request memoization (``ctx.cache``) keeps the recursion at
        O(events) even when the same source food_item appears under
        multiple parents in one analytics call.
        """
        if ctx is None:
            ctx = _ExpansionContext()
        cached = ctx.cache.get(food_item_id)
        if cached is not None:
            return cached
        if depth > MAX_EXPANSION_DEPTH:
            logger.warning(
                "Aborting ingredient expansion at depth %d for food_item %s",
                depth,
                food_item_id,
            )
            ctx.cache[food_item_id] = []
            return []

        row = db.execute(
            select(
                FoodItem.id,
                FoodItem.cost,
                FoodItem.initial_quantity,
                FoodType.id.label("food_type_id"),
                FoodType.name.label("food_type_name"),
                FoodType.recipe_template_id,
                FoodType.protein_per_100g,
                FoodType.carbs_per_100g,
                FoodType.fat_per_100g,
                FoodType.calories_per_100g,
                FoodCategoryAssignment.category_id,
                Category.parent_category_id,
            )
            .select_from(FoodItem)
            .join(FoodType, FoodType.id == FoodItem.food_type_id)
            .outerjoin(
                FoodCategoryAssignment,
                (FoodCategoryAssignment.food_type_id == FoodItem.food_type_id)
                & (FoodCategoryAssignment.family_id == FoodItem.family_id),
            )
            .outerjoin(Category, Category.id == FoodCategoryAssignment.category_id)
            .where(FoodItem.id == food_item_id)
        ).one_or_none()
        if row is None:
            ctx.cache[food_item_id] = []
            return []

        # Is this a leaf? — either truly raw, or a prepared dish that
        # somehow has no source events (defensive; treat as a leaf so we
        # still account for its cost/macros).
        if row.recipe_template_id is None:
            return self._yield_self_as_leaf(row, food_item_id, ctx)

        cook_events = db.execute(
            select(
                InventoryEvent.food_item_id,
                InventoryEvent.quantity_affected,
            )
            .where(
                InventoryEvent.related_entity_id == food_item_id,
                InventoryEvent.event_type == "COOKED_INTO",
            )
        ).all()
        if not cook_events:
            return self._yield_self_as_leaf(row, food_item_id, ctx)

        parent_initial = float(row.initial_quantity) if row.initial_quantity else 0.0
        if parent_initial <= 0:
            return self._yield_self_as_leaf(row, food_item_id, ctx)

        result: list[ExpandedLeaf] = []
        for ev in cook_events:
            source_share = float(ev.quantity_affected) / parent_initial
            sub_leaves = self._expand_food_item_to_leaves(
                db, actor, ev.food_item_id, depth=depth + 1, ctx=ctx
            )
            for leaf in sub_leaves:
                result.append(
                    ExpandedLeaf(
                        leaf_food_type_id=leaf.leaf_food_type_id,
                        leaf_food_type_name=leaf.leaf_food_type_name,
                        leaf_category_id=leaf.leaf_category_id,
                        leaf_parent_category_id=leaf.leaf_parent_category_id,
                        leaf_grams_per_parent_gram=(
                            leaf.leaf_grams_per_parent_gram * source_share
                        ),
                        leaf_cost_per_leaf_gram=leaf.leaf_cost_per_leaf_gram,
                        leaf_protein_per_100g=leaf.leaf_protein_per_100g,
                        leaf_carbs_per_100g=leaf.leaf_carbs_per_100g,
                        leaf_fat_per_100g=leaf.leaf_fat_per_100g,
                        leaf_calories_per_100g=leaf.leaf_calories_per_100g,
                    )
                )
        ctx.cache[food_item_id] = result
        return result

    def _yield_self_as_leaf(
        self, row, food_item_id: UUID, ctx: _ExpansionContext
    ) -> list[ExpandedLeaf]:
        cost_per_gram = 0.0
        if row.cost is not None and row.initial_quantity:
            try:
                cost_per_gram = float(row.cost) / float(row.initial_quantity)
            except ZeroDivisionError:
                cost_per_gram = 0.0
        leaf = ExpandedLeaf(
            leaf_food_type_id=row.food_type_id,
            leaf_food_type_name=row.food_type_name,
            leaf_category_id=row.category_id,
            leaf_parent_category_id=row.parent_category_id,
            leaf_grams_per_parent_gram=1.0,
            leaf_cost_per_leaf_gram=cost_per_gram,
            leaf_protein_per_100g=float(row.protein_per_100g or 0),
            leaf_carbs_per_100g=float(row.carbs_per_100g or 0),
            leaf_fat_per_100g=float(row.fat_per_100g or 0),
            leaf_calories_per_100g=float(row.calories_per_100g or 0),
        )
        ctx.cache[food_item_id] = [leaf]
        return [leaf]

    def _lookup_category_name(self, db: Session, category_id: UUID) -> str:
        row = db.execute(
            select(Category.name).where(Category.id == category_id)
        ).first()
        return row.name if row is not None else "?"

    def nutrition_by_category(
        self, db: Session, actor: AuthContext, start: date, end: date,
        breakdown_mode: BreakdownMode = "recipes",
    ) -> dict:
        """Aggregate macros and calories per category in the meal window.

        In ``recipes`` mode (default), the consumed food's own category
        owns its full macro contribution — prepared dishes appear as
        themselves. In ``ingredients`` mode, every prepared dish is
        expanded through its COOKED_INTO chain to leaf raw ingredients
        and the macros are reattributed proportionally to leaves'
        categories.
        """
        self._validate_range(start, end)
        start_dt = datetime.combine(start, datetime.min.time())
        end_dt = datetime.combine(end, datetime.max.time())

        if breakdown_mode == "ingredients":
            return self._nutrition_by_category_ingredients(
                db, actor, start_dt, end_dt
            )

        rows = db.execute(
            select(
                Category.id,
                Category.parent_category_id,
                Category.name,
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.protein_per_100g / 100.0), 0
                ).label("protein"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.carbs_per_100g / 100.0), 0
                ).label("carbs"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.fat_per_100g / 100.0), 0
                ).label("fat"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.calories_per_100g / 100.0), 0
                ).label("calories"),
            )
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .join(FoodItem, FoodItem.id == MealItem.food_item_id)
            .join(FoodType, FoodType.id == FoodItem.food_type_id)
            .join(
                FoodCategoryAssignment,
                (FoodCategoryAssignment.food_type_id == FoodType.id)
                & (FoodCategoryAssignment.family_id == FoodItem.family_id),
            )
            .join(Category, Category.id == FoodCategoryAssignment.category_id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
            )
            .group_by(Category.id, Category.parent_category_id, Category.name)
            .order_by(Category.name)
        ).all()

        # Compute uncategorized totals by joining MealItem → FoodItem →
        # FoodType and LEFT JOINing FoodCategoryAssignment; an absent
        # assignment means the food is uncategorized. We sum directly
        # rather than running a "total − categorized" subtraction because
        # the per-row contributions are nonlinear (different macros).
        unc_row = db.execute(
            select(
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.protein_per_100g / 100.0), 0
                ).label("protein"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.carbs_per_100g / 100.0), 0
                ).label("carbs"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.fat_per_100g / 100.0), 0
                ).label("fat"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.calories_per_100g / 100.0), 0
                ).label("calories"),
            )
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .join(FoodItem, FoodItem.id == MealItem.food_item_id)
            .join(FoodType, FoodType.id == FoodItem.food_type_id)
            .outerjoin(
                FoodCategoryAssignment,
                (FoodCategoryAssignment.food_type_id == FoodType.id)
                & (FoodCategoryAssignment.family_id == FoodItem.family_id),
            )
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
                FoodCategoryAssignment.food_type_id.is_(None),
            )
        ).one()

        categories = [
            {
                "category_id": r.id,
                "parent_category_id": r.parent_category_id,
                "name": r.name,
                "protein": float(r.protein),
                "carbs": float(r.carbs),
                "fat": float(r.fat),
                "calories": float(r.calories),
            }
            for r in rows
        ]
        if (
            float(unc_row.protein) > 0
            or float(unc_row.carbs) > 0
            or float(unc_row.fat) > 0
            or float(unc_row.calories) > 0
        ):
            categories.append(
                {
                    "category_id": None,
                    "parent_category_id": None,
                    "name": "Uncategorized",
                    "protein": float(unc_row.protein),
                    "carbs": float(unc_row.carbs),
                    "fat": float(unc_row.fat),
                    "calories": float(unc_row.calories),
                }
            )
        return {"categories": categories}

    def _nutrition_by_category_ingredients(
        self,
        db: Session,
        actor: AuthContext,
        start_dt: datetime,
        end_dt: datetime,
    ) -> dict:
        """Macro aggregation that walks each meal_item to its leaf
        ingredients via the COOKED_INTO graph. The leaves' macros are
        weighted by ``meal_item.quantity_grams × leaf_grams_per_parent_gram``.
        """
        rows = db.execute(
            select(MealItem.food_item_id, MealItem.quantity_grams)
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
            )
        ).all()

        ctx = _ExpansionContext()
        accum: dict[UUID | None, dict] = {}
        for row in rows:
            leaves = self._expand_food_item_to_leaves(
                db, actor, row.food_item_id, ctx=ctx
            )
            for leaf in leaves:
                grams = float(row.quantity_grams) * leaf.leaf_grams_per_parent_gram
                if grams <= 0:
                    continue
                key = leaf.leaf_category_id
                entry = accum.get(key)
                if entry is None:
                    entry = {
                        "category_id": leaf.leaf_category_id,
                        "parent_category_id": leaf.leaf_parent_category_id,
                        "name": (
                            self._lookup_category_name(db, leaf.leaf_category_id)
                            if leaf.leaf_category_id is not None
                            else "Uncategorized"
                        ),
                        "protein": 0.0,
                        "carbs": 0.0,
                        "fat": 0.0,
                        "calories": 0.0,
                    }
                    accum[key] = entry
                entry["protein"] += grams * leaf.leaf_protein_per_100g / 100.0
                entry["carbs"] += grams * leaf.leaf_carbs_per_100g / 100.0
                entry["fat"] += grams * leaf.leaf_fat_per_100g / 100.0
                entry["calories"] += grams * leaf.leaf_calories_per_100g / 100.0
        return {"categories": list(accum.values())}

    # ----- per-category food drill-down -----

    def category_foods(
        self,
        db: Session,
        actor: AuthContext,
        *,
        category_id: "UUID | None",
        start: date,
        end: date,
        breakdown_mode: BreakdownMode = "recipes",
    ) -> dict:
        """Foods that contribute to a single category over the window.

        In ``recipes`` mode, includes foods (raw or prepared dish)
        whose own category falls in the subtree of ``category_id`` (or
        the uncategorized bucket if ``category_id`` is None).
        In ``ingredients`` mode, prepared dishes are expanded through
        COOKED_INTO, and the result is the leaf raw ingredients whose
        category falls in the requested subtree.
        """
        from uuid import UUID as _UUID
        from app.components.categorization.models import (
            Category,
            FoodCategoryAssignment,
        )

        self._validate_range(start, end)
        start_dt = datetime.combine(start, datetime.min.time())
        end_dt = datetime.combine(end, datetime.max.time())

        if breakdown_mode == "ingredients":
            return self._category_foods_ingredients(
                db, actor, category_id=category_id, start_dt=start_dt, end_dt=end_dt
            )

        # Resolve which food_type_ids belong to this category (or the
        # uncategorized bucket). We do this once, then filter both the
        # cost and the macro queries against the resulting list.
        if category_id is None:
            categorized_ids = set(
                db.scalars(
                    select(FoodCategoryAssignment.food_type_id).where(
                        FoodCategoryAssignment.family_id == actor.family_id
                    )
                ).all()
            )
            # food_type_ids are not enumerated up-front for uncategorized —
            # we just LEFT-JOIN-anti-match in each aggregate query.
            scope_filter_cost = ~FoodItem.food_type_id.in_(categorized_ids) if categorized_ids else None
            scope_filter_macros = scope_filter_cost
        else:
            # Subtree expansion: respect the category hierarchy so a
            # click on "Meat" drills into Beef as well.
            from app.components.categorization.service import CategorizationService

            subtree = CategorizationService().subtree_category_ids(
                db, actor, category_id
            )
            food_ids_in_scope = set(
                db.scalars(
                    select(FoodCategoryAssignment.food_type_id).where(
                        FoodCategoryAssignment.family_id == actor.family_id,
                        FoodCategoryAssignment.category_id.in_(subtree),
                    )
                ).all()
            )
            if not food_ids_in_scope:
                return {"foods": []}
            scope_filter_cost = FoodItem.food_type_id.in_(food_ids_in_scope)
            scope_filter_macros = scope_filter_cost

        # Cost contributions: sum of cost for inventory items
        # acquired in the window, per food.
        cost_query = (
            select(
                FoodItem.food_type_id,
                func.coalesce(func.sum(FoodItem.cost), 0).label("total_cost"),
            )
            .where(
                FoodItem.family_id == actor.family_id,
                FoodItem.acquired_date >= start,
                FoodItem.acquired_date <= end,
            )
            .group_by(FoodItem.food_type_id)
        )
        if scope_filter_cost is not None:
            cost_query = cost_query.where(scope_filter_cost)
        elif category_id is None:
            # No categorized ids at all → every food is uncategorized;
            # no filter needed.
            pass
        cost_rows = db.execute(cost_query).all()

        # Macro contributions: sum of macros from meal items in the window.
        macro_query = (
            select(
                FoodType.id.label("food_type_id"),
                FoodType.name.label("food_name"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.protein_per_100g / 100.0), 0
                ).label("protein"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.carbs_per_100g / 100.0), 0
                ).label("carbs"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.fat_per_100g / 100.0), 0
                ).label("fat"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * FoodType.calories_per_100g / 100.0), 0
                ).label("calories"),
                func.count(func.distinct(Meal.id)).label("meal_count"),
            )
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .join(FoodItem, FoodItem.id == MealItem.food_item_id)
            .join(FoodType, FoodType.id == FoodItem.food_type_id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
            )
            .group_by(FoodType.id, FoodType.name)
        )
        if scope_filter_macros is not None:
            macro_query = macro_query.where(scope_filter_macros)
        macro_rows = db.execute(macro_query).all()

        # Merge cost rows (food_type_id → total_cost) with macro rows
        # (food_type_id → name + macros). A food appears in the result
        # if it shows up in either query.
        cost_by_id: dict[_UUID, float] = {
            r.food_type_id: float(r.total_cost) for r in cost_rows
        }
        merged: dict[_UUID, dict] = {}
        for r in macro_rows:
            merged[r.food_type_id] = {
                "food_type_id": r.food_type_id,
                "food_name": r.food_name,
                "total_cost": cost_by_id.pop(r.food_type_id, 0.0),
                "total_protein": float(r.protein),
                "total_carbs": float(r.carbs),
                "total_fat": float(r.fat),
                "total_calories": float(r.calories),
                "meal_count": int(r.meal_count),
            }
        # Anything left in cost_by_id is a food that was purchased in
        # the window but not eaten — still surface it so the user can
        # categorize "the bag of rice I bought but haven't opened."
        if cost_by_id:
            name_rows = db.execute(
                select(FoodType.id, FoodType.name).where(
                    FoodType.id.in_(list(cost_by_id.keys()))
                )
            ).all()
            name_by_id = {r.id: r.name for r in name_rows}
            for fid, cost in cost_by_id.items():
                merged[fid] = {
                    "food_type_id": fid,
                    "food_name": name_by_id.get(fid, "?"),
                    "total_cost": cost,
                    "total_protein": 0.0,
                    "total_carbs": 0.0,
                    "total_fat": 0.0,
                    "total_calories": 0.0,
                    "meal_count": 0,
                }

        foods = sorted(
            merged.values(),
            key=lambda r: r["total_cost"],
            reverse=True,
        )
        return {"foods": foods}

    def _category_foods_ingredients(
        self,
        db: Session,
        actor: AuthContext,
        *,
        category_id: "UUID | None",
        start_dt: datetime,
        end_dt: datetime,
    ) -> dict:
        """Ingredient-mode foods list: walk each meal_item to its leaf
        ingredients, then filter to those whose category falls inside
        the requested subtree (or that have no category, for the
        Uncategorized bucket).
        """
        from app.components.categorization.service import CategorizationService

        in_scope: set[UUID] | None
        if category_id is None:
            in_scope = None  # accept only leaves with leaf_category_id is None
        else:
            in_scope = set(
                CategorizationService().subtree_category_ids(db, actor, category_id)
            )

        rows = db.execute(
            select(MealItem.food_item_id, MealItem.quantity_grams, Meal.id.label("meal_id"))
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
                Meal.occurred_at <= end_dt,
            )
        ).all()

        ctx = _ExpansionContext()
        merged: dict[UUID, dict] = {}
        seen_meals: dict[UUID, set[UUID]] = {}
        for row in rows:
            leaves = self._expand_food_item_to_leaves(
                db, actor, row.food_item_id, ctx=ctx
            )
            for leaf in leaves:
                if in_scope is None:
                    if leaf.leaf_category_id is not None:
                        continue
                else:
                    if (
                        leaf.leaf_category_id is None
                        or leaf.leaf_category_id not in in_scope
                    ):
                        continue
                grams = float(row.quantity_grams) * leaf.leaf_grams_per_parent_gram
                cost_share = grams * leaf.leaf_cost_per_leaf_gram
                entry = merged.get(leaf.leaf_food_type_id)
                if entry is None:
                    entry = {
                        "food_type_id": leaf.leaf_food_type_id,
                        "food_name": leaf.leaf_food_type_name,
                        "total_cost": 0.0,
                        "total_protein": 0.0,
                        "total_carbs": 0.0,
                        "total_fat": 0.0,
                        "total_calories": 0.0,
                        "meal_count": 0,
                    }
                    merged[leaf.leaf_food_type_id] = entry
                    seen_meals[leaf.leaf_food_type_id] = set()
                entry["total_cost"] += cost_share
                entry["total_protein"] += grams * leaf.leaf_protein_per_100g / 100.0
                entry["total_carbs"] += grams * leaf.leaf_carbs_per_100g / 100.0
                entry["total_fat"] += grams * leaf.leaf_fat_per_100g / 100.0
                entry["total_calories"] += grams * leaf.leaf_calories_per_100g / 100.0
                seen_meals[leaf.leaf_food_type_id].add(row.meal_id)
        for fid, meals in seen_meals.items():
            merged[fid]["meal_count"] = len(meals)
        foods = sorted(
            merged.values(), key=lambda r: r["total_cost"], reverse=True
        )
        return {"foods": foods}

    # ----- waste -----

    def waste_rate(
        self, db: Session, actor: AuthContext, start: date, end: date
    ) -> dict:
        self._validate_range(start, end)
        # Disposed grams / purchased grams over the window, per category.
        # Limit to events that occurred within the window AND items
        # purchased within the window to keep the calculation bounded.
        start_dt = datetime.combine(start, datetime.min.time())
        end_dt = datetime.combine(end, datetime.max.time())

        by_cat_rows = db.execute(
            select(
                Category.name,
                func.coalesce(
                    func.sum(FoodItem.initial_quantity), 0
                ).label("purchased"),
                func.coalesce(
                    func.sum(
                        case(
                            (InventoryEvent.event_type == "DISPOSED", InventoryEvent.quantity_affected),
                            else_=0,
                        )
                    ),
                    0,
                ).label("disposed"),
            )
            .select_from(FoodItem)
            .join(InventoryEvent, InventoryEvent.food_item_id == FoodItem.id, isouter=True)
            .join(
                FoodCategoryAssignment,
                (FoodCategoryAssignment.food_type_id == FoodItem.food_type_id)
                & (FoodCategoryAssignment.family_id == FoodItem.family_id),
            )
            .join(Category, Category.id == FoodCategoryAssignment.category_id)
            .where(
                FoodItem.family_id == actor.family_id,
                FoodItem.acquired_date >= start,
                FoodItem.acquired_date <= end,
            )
            .group_by(Category.name)
        ).all()

        total_purchased = 0.0
        total_disposed = 0.0
        by_category = []
        for r in by_cat_rows:
            purchased = float(r.purchased) or 0.0
            disposed = float(r.disposed) or 0.0
            total_purchased += purchased
            total_disposed += disposed
            if purchased > 0:
                by_category.append(
                    {"category": r.name, "waste_rate": disposed / purchased}
                )

        _ = start_dt, end_dt  # currently unused; reserved for future windowing
        overall = total_disposed / total_purchased if total_purchased > 0 else 0.0
        return {"overall_waste_rate": overall, "by_category": by_category}

    # ----- cost efficiency -----

    def cost_efficiency(
        self, db: Session, actor: AuthContext, start: date, end: date
    ) -> dict:
        self._validate_range(start, end)
        rows = db.execute(
            select(
                FoodType.name,
                func.coalesce(func.sum(FoodItem.cost), 0).label("total_cost"),
                func.coalesce(
                    func.sum(FoodItem.initial_quantity * FoodType.protein_per_100g / 100.0), 0
                ).label("total_protein"),
                func.coalesce(
                    func.sum(FoodItem.initial_quantity * FoodType.calories_per_100g / 100.0), 0
                ).label("total_calories"),
            )
            .select_from(FoodItem)
            .join(FoodType, FoodType.id == FoodItem.food_type_id)
            .where(
                FoodItem.family_id == actor.family_id,
                FoodItem.acquired_date >= start,
                FoodItem.acquired_date <= end,
            )
            .group_by(FoodType.id, FoodType.name)
            .order_by(FoodType.name)
        ).all()

        total_cost = sum(float(r.total_cost) for r in rows)
        total_protein = sum(float(r.total_protein) for r in rows)
        total_calories = sum(float(r.total_calories) for r in rows)

        by_food = []
        for r in rows:
            if float(r.total_protein) > 0:
                by_food.append(
                    {
                        "food": r.name,
                        "cost_per_gram_protein": float(r.total_cost) / float(r.total_protein),
                    }
                )

        return {
            "cost_per_calorie": total_cost / total_calories if total_calories > 0 else 0.0,
            "cost_per_gram_protein": total_cost / total_protein if total_protein > 0 else 0.0,
            "by_food": by_food,
        }

    # ----- trends -----

    def weekly_trend(
        self,
        db: Session,
        actor: AuthContext,
        metric: str,
        weeks: int,
    ) -> dict:
        if metric == "total_cost":
            return self._weekly_cost(db, actor, weeks)
        if metric in {"total_calories", "meal_count"}:
            return self._weekly_nutrition(db, actor, metric, weeks)
        raise ValidationFailedError(f"Unsupported metric '{metric}'")

    def _weekly_cost(self, db: Session, actor: AuthContext, weeks: int) -> dict:
        today = date.today()
        start = today - timedelta(weeks=weeks)
        rows = db.execute(
            select(
                func.date_trunc("week", FoodItem.acquired_date).label("week_start"),
                func.coalesce(func.sum(FoodItem.cost), 0).label("value"),
            )
            .where(
                FoodItem.family_id == actor.family_id,
                FoodItem.acquired_date >= start,
            )
            .group_by("week_start")
            .order_by("week_start")
        ).all()
        return {
            "metric": "total_cost",
            "weeks": [
                {"week_start": r.week_start.date() if hasattr(r.week_start, "date") else r.week_start, "value": float(r.value)}
                for r in rows
            ],
        }

    def _weekly_nutrition(
        self, db: Session, actor: AuthContext, metric: str, weeks: int
    ) -> dict:
        today = date.today()
        start = today - timedelta(weeks=weeks)
        start_dt = datetime.combine(start, datetime.min.time())

        if metric == "total_calories":
            value_expr = func.coalesce(
                func.sum(MealItem.quantity_grams * FoodType.calories_per_100g / 100.0), 0
            )
        else:  # meal_count
            value_expr = func.count(func.distinct(Meal.id))

        rows = db.execute(
            select(
                func.date_trunc("week", Meal.occurred_at).label("week_start"),
                value_expr.label("value"),
            )
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .join(FoodItem, FoodItem.id == MealItem.food_item_id)
            .join(FoodType, FoodType.id == FoodItem.food_type_id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start_dt,
            )
            .group_by("week_start")
            .order_by("week_start")
        ).all()
        return {
            "metric": metric,
            "weeks": [
                {"week_start": r.week_start.date() if hasattr(r.week_start, "date") else r.week_start, "value": float(r.value)}
                for r in rows
            ],
        }

    # ----- internal -----

    def _validate_range(self, start: date, end: date) -> None:
        if end < start:
            raise ValidationFailedError("end_date must be on or after start_date")
