from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.components.categorization.models import FoodCategoryAssignment
from app.components.categorization.service import CategorizationService
from app.components.food_database.models import FoodType
from app.components.food_database.price_service import PriceService
from app.components.food_database.service import FoodDatabaseService
from app.components.inventory.service import InventoryService
from app.components.recipe_management.envelope import (
    CategoryStats,
    FoodMacros,
    Vertex,
    compute_envelope,
)
from app.components.recipe_management.models import (
    RecipeTemplate,
    TemplateIngredientConstraint,
    TemplateMacroEnvelope,
)
from app.components.recipe_management.schemas import ConstraintIn, IngredientIn
from app.components.recipe_management.validator import (
    Constraint,
    Ingredient,
    Violation,
    compute_nutrition_per_100g,
    validate_composition,
)
from app.config import get_settings
from app.shared.auth import AuthContext
from app.shared.exceptions import (
    ResourceNotFoundError,
)
from app.shared.uuid7 import uuid7

logger = logging.getLogger(__name__)


def _hash_constraints(
    constraints: list[TemplateIngredientConstraint],
) -> str:
    payload = sorted(
        (
            str(c.category_id),
            round(float(c.min_fraction), 9),
            round(float(c.max_fraction), 9),
            bool(c.is_required),
        )
        for c in constraints
    )
    blob = json.dumps(payload, separators=(",", ":"), sort_keys=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _is_fresh(computed_at: datetime, ttl: timedelta) -> bool:
    if computed_at.tzinfo is None:
        computed_at = computed_at.replace(tzinfo=UTC)
    return datetime.now(UTC) - computed_at < ttl


def _serialize_instantiation(vertex: Vertex) -> dict:
    return {
        "assignments": [
            {
                "category_id": str(a.category_id),
                "fraction": a.fraction,
                "suggested_food_type_id": str(a.suggested_food_type_id),
                "suggested_food_name": a.suggested_food_name,
            }
            for a in vertex.assignments
        ]
    }


def _vertex_from_row(row: TemplateMacroEnvelope) -> Vertex:
    from app.components.recipe_management.envelope import CategoryAssignment

    assignments = [
        CategoryAssignment(
            category_id=UUID(a["category_id"]),
            fraction=float(a["fraction"]),
            suggested_food_type_id=UUID(a["suggested_food_type_id"]),
            suggested_food_name=a["suggested_food_name"],
        )
        for a in row.instantiation.get("assignments", [])
    ]
    return Vertex(
        label=row.vertex_label,  # type: ignore[arg-type]
        protein_per_100g=float(row.protein_per_100g),
        carbs_per_100g=float(row.carbs_per_100g),
        fat_per_100g=float(row.fat_per_100g),
        calories_per_100g=float(row.calories_per_100g),
        cost_per_100g=float(row.cost_per_100g) if row.cost_per_100g is not None else None,
        assignments=assignments,
    )


@dataclass
class PreparationResult:
    food_type_id: UUID
    food_item_id: UUID
    name: str
    total_weight_grams: float
    nutrition_per_100g: dict


class RecipeManagementService:
    def __init__(
        self,
        categorization: CategorizationService | None = None,
        food_db: FoodDatabaseService | None = None,
        inventory: InventoryService | None = None,
        price_service: PriceService | None = None,
    ) -> None:
        self._categorization = categorization or CategorizationService()
        self._food_db = food_db or FoodDatabaseService()
        self._inventory = inventory or InventoryService()
        self._price_service = price_service or PriceService()

    # ----- templates CRUD -----

    def create_template(
        self,
        db: Session,
        actor: AuthContext,
        *,
        name: str,
        instructions: str | None,
        constraints: list[ConstraintIn],
        category_id: UUID | None = None,
    ) -> RecipeTemplate:
        if category_id is not None:
            self._validate_category_in_family(db, actor, category_id)
        template = RecipeTemplate(
            id=uuid7(),
            created_by_user_id=actor.user_id,
            family_id=actor.family_id,
            name=name,
            instructions=instructions,
            category_id=category_id,
        )
        db.add(template)
        db.flush()
        for c in constraints:
            db.add(
                TemplateIngredientConstraint(
                    id=uuid7(),
                    template_id=template.id,
                    category_id=c.category_id,
                    min_fraction=c.min_fraction,
                    max_fraction=c.max_fraction,
                    is_required=c.is_required,
                )
            )
        db.flush()
        return template

    def _validate_category_in_family(
        self, db: Session, actor: AuthContext, category_id: UUID
    ) -> None:
        """Confirm the category belongs to the actor's family. The
        category-assignment write itself is family-scoped via RLS, but
        validating up-front gives the user a 404 instead of a downstream
        RLS violation.
        """
        from app.components.categorization.models import Category

        row = db.scalar(
            select(Category.id).where(
                Category.id == category_id,
                Category.family_id == actor.family_id,
            )
        )
        if row is None:
            raise ResourceNotFoundError("Category not found in this family")

    def get_template(
        self, db: Session, actor: AuthContext, template_id: UUID
    ) -> RecipeTemplate:
        template = db.scalar(
            select(RecipeTemplate)
            .where(RecipeTemplate.id == template_id)
            .options(selectinload(RecipeTemplate.constraints))
        )
        if template is None or template.family_id != actor.family_id:
            raise ResourceNotFoundError("Template not found")
        return template

    def list_templates(self, db: Session, actor: AuthContext) -> list[RecipeTemplate]:
        return list(
            db.scalars(
                select(RecipeTemplate)
                .where(RecipeTemplate.family_id == actor.family_id)
                .options(selectinload(RecipeTemplate.constraints))
                .order_by(RecipeTemplate.name)
            ).all()
        )

    def update_template(
        self,
        db: Session,
        actor: AuthContext,
        template_id: UUID,
        *,
        name: str | None,
        instructions: str | None,
        constraints: list[ConstraintIn] | None,
        category_id: UUID | None = None,
        category_id_set: bool = False,
    ) -> RecipeTemplate:
        """Update mutable template fields.

        ``category_id_set`` distinguishes "the caller did not include
        category_id in the patch" (default) from "the caller explicitly
        set it to None to clear the category" — the bare value cannot
        carry that distinction. When the category changes, every
        existing prepared-dish food_type for this template gets its
        FoodCategoryAssignment back-filled (or cleared) so the user
        doesn't have to re-categorize each instance by hand.
        """
        template = self.get_template(db, actor, template_id)
        if name is not None:
            template.name = name
        if instructions is not None:
            template.instructions = instructions
        if category_id_set:
            if category_id is not None:
                self._validate_category_in_family(db, actor, category_id)
            prev_category_id = template.category_id
            template.category_id = category_id
            if category_id != prev_category_id:
                self._backfill_dish_category_assignments(db, actor, template.id, category_id)
        if constraints is not None:
            # Replace the full set in place.
            for c in list(template.constraints):
                db.delete(c)
            db.flush()
            for c in constraints:
                db.add(
                    TemplateIngredientConstraint(
                        id=uuid7(),
                        template_id=template.id,
                        category_id=c.category_id,
                        min_fraction=c.min_fraction,
                        max_fraction=c.max_fraction,
                        is_required=c.is_required,
                    )
                )
        db.flush()
        return template

    def _backfill_dish_category_assignments(
        self,
        db: Session,
        actor: AuthContext,
        template_id: UUID,
        category_id: UUID | None,
    ) -> None:
        """Propagate a template's category change to every food_type that
        was cooked from it. Insert or update the family-scoped
        FoodCategoryAssignment; if the new category is None, delete the
        existing assignment instead. Keeps analytics consistent without
        the user re-categorizing each cooked instance manually.
        """
        from app.components.categorization.models import FoodCategoryAssignment
        from app.components.food_database.models import FoodType

        food_type_ids = list(
            db.scalars(
                select(FoodType.id).where(FoodType.recipe_template_id == template_id)
            ).all()
        )
        if not food_type_ids:
            return

        if category_id is None:
            db.execute(
                FoodCategoryAssignment.__table__.delete().where(
                    FoodCategoryAssignment.food_type_id.in_(food_type_ids),
                    FoodCategoryAssignment.family_id == actor.family_id,
                )
            )
            db.flush()
            return

        for ftid in food_type_ids:
            existing = db.get(FoodCategoryAssignment, (ftid, actor.family_id))
            if existing is None:
                db.add(
                    FoodCategoryAssignment(
                        food_type_id=ftid,
                        family_id=actor.family_id,
                        category_id=category_id,
                    )
                )
            else:
                existing.category_id = category_id
        db.flush()

    def delete_template(
        self, db: Session, actor: AuthContext, template_id: UUID
    ) -> None:
        actor.require_management()
        template = self.get_template(db, actor, template_id)
        db.delete(template)
        db.flush()

    def share_template(
        self, db: Session, actor: AuthContext, template_id: UUID
    ) -> RecipeTemplate:
        template = self.get_template(db, actor, template_id)
        template.is_shared_with_family = True
        db.flush()
        return template

    # ----- validation -----

    def validate_ingredients(
        self,
        db: Session,
        actor: AuthContext,
        template_id: UUID,
        ingredients: list[IngredientIn],
    ) -> list[Violation]:
        template = self.get_template(db, actor, template_id)

        constraints = [
            Constraint(
                category_id=c.category_id,
                min_fraction=c.min_fraction,
                max_fraction=c.max_fraction,
                is_required=c.is_required,
            )
            for c in template.constraints
        ]

        typed_ingredients = self._resolve_ingredient_categories(db, actor, ingredients)
        return validate_composition(constraints, typed_ingredients)

    # ----- prepare -----

    def prepare_dish(
        self,
        db: Session,
        actor: AuthContext,
        template_id: UUID,
        ingredients: list[IngredientIn],
        total_weight_grams: float,
    ) -> PreparationResult:
        """Register a prepared dish across the Food Database, Inventory, and
        consume source ingredients.

        All writes are issued against the request-scoped `db` Session and stay
        uncommitted until the caller commits. If any step raises, FastAPI's
        ``get_db`` dependency rolls the whole transaction back, leaving no
        partial state. No saga, no compensation — the database does the work.
        """
        template = self.get_template(db, actor, template_id)

        # Validation is advisory — warnings are returned but do not block.
        typed_ingredients = self._resolve_ingredient_categories(db, actor, ingredients)
        constraints = [
            Constraint(
                category_id=c.category_id,
                min_fraction=c.min_fraction,
                max_fraction=c.max_fraction,
                is_required=c.is_required,
            )
            for c in template.constraints
        ]
        violations = validate_composition(constraints, typed_ingredients)
        if violations:
            logger.info(
                "Preparing dish %s with %d constraint violations (advisory)",
                template.name,
                len(violations),
            )

        per_100g_by_ingredient: list[tuple[float, dict]] = []
        # Cost is computed proportionally so eating part of a dish later
        # bills the right share of the source ingredients. Sources without
        # a cost (e.g. a manually-added inventory item with no price) are
        # skipped — the dish's cost is the partial sum, the most honest
        # answer when some inputs are priceless. Mixed currencies on the
        # ingredients also force the dish into "no cost recorded" since a
        # straight numeric sum across currencies would lie; surfacing as
        # null lets the analytics donut omit the dish rather than report
        # garbage.
        dish_cost: float | None = 0.0
        dish_currency: str | None = None
        for ing in ingredients:
            food_item = self._inventory.get_food_item(db, actor, ing.food_item_id)
            nutrition = self._food_db.nutrition_per_100g(db, food_item.food_type_id)
            per_100g_by_ingredient.append((ing.quantity_grams, nutrition))
            if dish_cost is not None:
                if food_item.cost is None or food_item.initial_quantity <= 0:
                    # One unpriced ingredient doesn't mean we abandon the
                    # whole sum — just skip it and keep accruing.
                    pass
                else:
                    if (
                        dish_currency is not None
                        and food_item.currency_code is not None
                        and food_item.currency_code != dish_currency
                    ):
                        dish_cost = None  # mixed currencies → unrecorded
                        dish_currency = None
                    else:
                        share = float(food_item.cost) * (
                            float(ing.quantity_grams) / float(food_item.initial_quantity)
                        )
                        dish_cost += share
                        if dish_currency is None and food_item.currency_code is not None:
                            dish_currency = food_item.currency_code
        if dish_cost == 0.0 and dish_currency is None:
            dish_cost = None  # no priced ingredients → unrecorded

        nutrition_per_100g = compute_nutrition_per_100g(
            per_100g_by_ingredient, total_weight_grams
        )

        dish_name = f"{template.name} — {datetime.now(UTC).strftime('%b %d, %Y')}"

        dish_food_type = self._food_db.create_prepared_dish(
            db,
            actor,
            name=dish_name,
            nutrition_per_100g=nutrition_per_100g,
            recipe_template_id=template.id,
        )

        # Inherit the template's category onto the dish food_type so the
        # analytics donuts stop dumping cooked instances into
        # Uncategorized. The Categorization service handles RLS +
        # uniqueness; we just hand it the ids.
        if template.category_id is not None:
            self._categorization.assign_food_to_category(
                db,
                actor,
                food_type_id=dish_food_type.id,
                category_id=template.category_id,
            )

        dish_food_item = self._inventory.create_prepared_dish_item(
            db,
            actor,
            food_type_id=dish_food_type.id,
            total_weight_grams=total_weight_grams,
            cost=dish_cost,
            currency_code=dish_currency,
        )

        for ing in ingredients:
            self._inventory.record_event(
                db,
                actor,
                food_item_id=ing.food_item_id,
                event_type="COOKED_INTO",
                quantity_affected=ing.quantity_grams,
                related_entity_type="food_item",
                related_entity_id=dish_food_item.id,
            )

        return PreparationResult(
            food_type_id=dish_food_type.id,
            food_item_id=dish_food_item.id,
            name=dish_name,
            total_weight_grams=total_weight_grams,
            nutrition_per_100g=nutrition_per_100g,
        )

    # ----- macro envelope -----

    def get_or_refresh_envelope(
        self,
        db: Session,
        actor: AuthContext,
        template_id: UUID,
        *,
        currency: str,
        region: str | None = None,
    ) -> list[Vertex]:
        """Return the macro-feasibility vertices for ``template_id``.

        Read-through cache. Recomputes when (a) the cached row's
        ``constraints_hash`` does not match the template's current
        constraints (catches edits) or (b) the cached row is older than
        ``recipe_envelope_ttl_minutes`` (catches drift in category
        assignments and prices).

        Returns an empty list when the template's constraints are
        empty or jointly infeasible — the recommender silently drops
        such recipes from the candidate pool rather than failing.
        """
        template = self.get_template(db, actor, template_id)
        constraints_hash = _hash_constraints(template.constraints)
        ttl = timedelta(minutes=get_settings().recipe_envelope_ttl_minutes)

        cached_rows = list(
            db.scalars(
                select(TemplateMacroEnvelope).where(
                    TemplateMacroEnvelope.template_id == template_id,
                    TemplateMacroEnvelope.currency_code == currency,
                )
            ).all()
        )
        if cached_rows:
            fresh = all(
                row.constraints_hash == constraints_hash
                and _is_fresh(row.computed_at, ttl)
                for row in cached_rows
            )
            if fresh:
                return [_vertex_from_row(row) for row in cached_rows]

        vertices = self._compute_envelope(
            db, actor, template, currency=currency, region=region
        )
        self._persist_envelope(
            db, template_id, currency, vertices, constraints_hash
        )
        return vertices

    def _compute_envelope(
        self,
        db: Session,
        actor: AuthContext,
        template: RecipeTemplate,
        *,
        currency: str,
        region: str | None,
    ) -> list[Vertex]:
        constraints = [
            Constraint(
                category_id=c.category_id,
                min_fraction=c.min_fraction,
                max_fraction=c.max_fraction,
                is_required=c.is_required,
            )
            for c in template.constraints
        ]
        category_ids = [c.category_id for c in constraints]
        if not category_ids:
            return []

        # All food_types in any of the involved categories. Use the
        # active family's assignments — recipe templates depend on the
        # user's free-form taxonomy to find ingredient candidates per
        # constraint, regardless of how the recommender uses (or no
        # longer uses) those assignments.
        assignment_rows = db.execute(
            select(
                FoodCategoryAssignment.category_id,
                FoodCategoryAssignment.food_type_id,
            ).where(
                FoodCategoryAssignment.family_id == actor.family_id,
                FoodCategoryAssignment.category_id.in_(category_ids),
            )
        ).all()
        if not assignment_rows:
            return []

        food_ids = sorted({row.food_type_id for row in assignment_rows})
        food_rows = db.execute(
            select(
                FoodType.id,
                FoodType.name,
                FoodType.protein_per_100g,
                FoodType.carbs_per_100g,
                FoodType.fat_per_100g,
                FoodType.calories_per_100g,
            ).where(FoodType.id.in_(food_ids))
        ).all()
        food_by_id = {row.id: row for row in food_rows}

        prices = self._price_service.get_prices_bulk(
            db, food_ids, currency=currency, region=region, actor=actor
        )

        by_category: dict[UUID, list[FoodMacros]] = {cid: [] for cid in category_ids}
        for row in assignment_rows:
            food = food_by_id.get(row.food_type_id)
            if food is None:
                continue
            price = prices.get(food.id)
            by_category[row.category_id].append(
                FoodMacros(
                    food_type_id=food.id,
                    name=food.name,
                    protein=float(food.protein_per_100g),
                    carbs=float(food.carbs_per_100g),
                    fat=float(food.fat_per_100g),
                    calories=float(food.calories_per_100g),
                    cost=price.price_per_100g if price is not None else None,
                )
            )

        category_stats = [
            CategoryStats(category_id=cid, foods=by_category[cid])
            for cid in category_ids
        ]
        return compute_envelope(constraints, category_stats)

    def _persist_envelope(
        self,
        db: Session,
        template_id: UUID,
        currency: str,
        vertices: list[Vertex],
        constraints_hash: str,
    ) -> None:
        # Wipe any stale rows for this (template, currency) first; the
        # new vertex set is authoritative. We do this even when the new
        # list is empty so a template that became infeasible after an
        # edit doesn't keep serving stale vertices.
        existing = db.scalars(
            select(TemplateMacroEnvelope).where(
                TemplateMacroEnvelope.template_id == template_id,
                TemplateMacroEnvelope.currency_code == currency,
            )
        ).all()
        for row in existing:
            db.delete(row)
        db.flush()

        now = datetime.now(UTC)
        for v in vertices:
            db.add(
                TemplateMacroEnvelope(
                    template_id=template_id,
                    vertex_label=v.label,
                    currency_code=currency,
                    protein_per_100g=v.protein_per_100g,
                    carbs_per_100g=v.carbs_per_100g,
                    fat_per_100g=v.fat_per_100g,
                    calories_per_100g=v.calories_per_100g,
                    cost_per_100g=v.cost_per_100g,
                    instantiation=_serialize_instantiation(v),
                    constraints_hash=constraints_hash,
                    computed_at=now,
                )
            )
        db.flush()

    # ----- internal -----

    def _resolve_ingredient_categories(
        self,
        db: Session,
        actor: AuthContext,
        ingredients: list[IngredientIn],
    ) -> list[Ingredient]:
        """Expand each ingredient to its full ancestry chain so the
        validator can credit a "Meat" constraint against a steak
        assigned to "Beef".

        A missing assignment is no longer a hard error: validation is
        only advisory and the user shouldn't be blocked from cooking
        because they haven't categorized every food yet. The ingredient
        still contributes to the dish's total weight (denominator), but
        carries no category ids — so it satisfies no constraint, which
        is exactly the feedback the validator should produce: "your
        required Meat constraint isn't met because this ingredient
        isn't categorized to meet it."
        """
        resolved: list[Ingredient] = []
        for ing in ingredients:
            food_item = self._inventory.get_food_item(db, actor, ing.food_item_id)
            category = self._categorization.get_category_for_food(
                db, actor, food_item.food_type_id
            )
            if category is None:
                resolved.append(
                    Ingredient(category_ids=(), quantity_grams=ing.quantity_grams)
                )
                continue
            ancestry = self._categorization.ancestor_category_ids(
                db, actor, category.id
            )
            # ancestor_category_ids is leaf-to-root and always begins
            # with the leaf; fall back to just the leaf if the helper
            # somehow returns an empty tuple (defensive).
            if not ancestry:
                ancestry = (category.id,)
            resolved.append(
                Ingredient(category_ids=ancestry, quantity_grams=ing.quantity_grams)
            )
        return resolved
