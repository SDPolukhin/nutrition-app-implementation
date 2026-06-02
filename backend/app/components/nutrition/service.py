from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.components.food_database.service import FoodDatabaseService
from app.components.inventory.service import InventoryService
from app.components.nutrition.models import Meal, MealItem, NutritionGoal
from app.components.nutrition.schemas import MealItemIn
from app.shared.auth import AuthContext
from app.shared.exceptions import ResourceNotFoundError, ValidationFailedError
from app.shared.uuid7 import uuid7


class NutritionService:
    def __init__(
        self,
        inventory: InventoryService | None = None,
        food_db: FoodDatabaseService | None = None,
    ) -> None:
        self._inventory = inventory or InventoryService()
        self._food_db = food_db or FoodDatabaseService()

    # ----- goals -----

    def set_goal(
        self,
        db: Session,
        actor: AuthContext,
        *,
        protein_target: int,
        carbs_target: int,
        fat_target: int,
        calories_target: int,
    ) -> NutritionGoal:
        goal = db.get(NutritionGoal, actor.user_id)
        if goal is None:
            goal = NutritionGoal(user_id=actor.user_id)
            db.add(goal)
        goal.protein_target = protein_target
        goal.carbs_target = carbs_target
        goal.fat_target = fat_target
        goal.calories_target = calories_target
        db.flush()
        return goal

    def get_goal(self, db: Session, actor: AuthContext) -> NutritionGoal | None:
        return db.get(NutritionGoal, actor.user_id)

    # ----- meal logging -----

    def log_meal(
        self,
        db: Session,
        actor: AuthContext,
        *,
        meal_type: str,
        occurred_at: datetime,
        notes: str | None,
        items: list[MealItemIn],
    ) -> Meal:
        meal = Meal(
            id=uuid7(),
            user_id=actor.user_id,
            meal_type=meal_type,
            occurred_at=occurred_at,
            notes=notes,
        )
        db.add(meal)
        db.flush()

        created_meal_items: list[MealItem] = []
        for entry in items:
            food_item = self._inventory.get_food_item(db, actor, entry.food_item_id)
            if entry.unit == "grams":
                quantity_grams = entry.quantity_consumed
            else:
                grams_per_unit = self._food_db.resolve_serving_grams(
                    db, food_item.food_type_id, entry.unit
                )
                quantity_grams = entry.quantity_consumed * grams_per_unit

            # Snapshot per-100g nutrition at meal-creation time. The row is
            # then self-contained: daily_intake aggregates do not JOIN back
            # through inventory or food_db, so they survive family-membership
            # changes and corrections to upstream nutritional data.
            nutrition = self._food_db.nutrition_per_100g(db, food_item.food_type_id)

            meal_item = MealItem(
                id=uuid7(),
                meal_id=meal.id,
                food_item_id=food_item.id,
                quantity_consumed=entry.quantity_consumed,
                unit=entry.unit,
                quantity_grams=quantity_grams,
                protein_per_100g=float(nutrition["protein"]),
                carbs_per_100g=float(nutrition["carbs"]),
                fat_per_100g=float(nutrition["fat"]),
                calories_per_100g=float(nutrition["calories"]),
            )
            db.add(meal_item)
            created_meal_items.append(meal_item)

        db.flush()

        # Record CONSUMED events against inventory. The inventory row's
        # remaining_quantity is denominated in food_items.unit (which may
        # be grams, but may also be a non-gram label like "serving"), so
        # we convert grams back to that unit before decrementing — passing
        # raw grams against a serving-denominated row would spuriously
        # exceed the remaining balance.
        for mi, entry in zip(created_meal_items, items, strict=True):
            food_item = self._inventory.get_food_item(db, actor, entry.food_item_id)
            if food_item.unit == "grams":
                quantity_in_item_unit = mi.quantity_grams
            else:
                grams_per_unit = self._food_db.resolve_serving_grams(
                    db, food_item.food_type_id, food_item.unit
                )
                quantity_in_item_unit = mi.quantity_grams / grams_per_unit
            self._inventory.record_event(
                db,
                actor,
                food_item_id=mi.food_item_id,
                event_type="CONSUMED",
                quantity_affected=quantity_in_item_unit,
                related_entity_type="meal",
                related_entity_id=meal.id,
            )

        return meal

    def get_meal(self, db: Session, actor: AuthContext, meal_id: UUID) -> Meal:
        meal = db.get(Meal, meal_id)
        if meal is None or meal.user_id != actor.user_id:
            raise ResourceNotFoundError("Meal not found")
        return meal

    def list_meals_on_date(
        self, db: Session, actor: AuthContext, target_date: date
    ) -> list[Meal]:
        start = datetime.combine(target_date, datetime.min.time())
        end = datetime.combine(target_date, datetime.max.time())
        return list(
            db.scalars(
                select(Meal)
                .where(
                    Meal.user_id == actor.user_id,
                    Meal.occurred_at >= start,
                    Meal.occurred_at <= end,
                )
                .order_by(Meal.occurred_at)
            ).all()
        )

    def list_meal_items(
        self, db: Session, meal_id: UUID
    ) -> list[MealItem]:
        return list(
            db.scalars(
                select(MealItem)
                .where(MealItem.meal_id == meal_id)
                .order_by(MealItem.created_at)
            ).all()
        )

    def delete_meal(self, db: Session, actor: AuthContext, meal_id: UUID) -> None:
        meal = self.get_meal(db, actor, meal_id)
        db.delete(meal)
        db.flush()

    # ----- intake aggregates -----

    def daily_intake(
        self, db: Session, actor: AuthContext, target_date: date
    ) -> dict:
        # Aggregates from snapshotted columns on meal_items only. No JOIN
        # to inventory.food_items or food_db.food_types: meal history is
        # self-contained and immune to upstream changes.
        start = datetime.combine(target_date, datetime.min.time())
        end = datetime.combine(target_date, datetime.max.time())
        row = db.execute(
            select(
                func.coalesce(
                    func.sum(MealItem.quantity_grams * MealItem.protein_per_100g / 100.0), 0
                ).label("protein"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * MealItem.carbs_per_100g / 100.0), 0
                ).label("carbs"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * MealItem.fat_per_100g / 100.0), 0
                ).label("fat"),
                func.coalesce(
                    func.sum(MealItem.quantity_grams * MealItem.calories_per_100g / 100.0), 0
                ).label("calories"),
                func.count(func.distinct(Meal.id)).label("meal_count"),
            )
            .select_from(Meal)
            .join(MealItem, MealItem.meal_id == Meal.id)
            .where(
                Meal.user_id == actor.user_id,
                Meal.occurred_at >= start,
                Meal.occurred_at <= end,
            )
        ).one()
        return {
            "date": target_date,
            "total_protein": float(row.protein),
            "total_carbs": float(row.carbs),
            "total_fat": float(row.fat),
            "total_calories": float(row.calories),
            "meal_count": int(row.meal_count),
        }

    def intake_summary(
        self, db: Session, actor: AuthContext, start_date: date, end_date: date
    ) -> dict:
        if end_date < start_date:
            raise ValidationFailedError("end_date must be on or after start_date")
        days: list[dict] = []
        total_p = total_c = total_f = total_cal = 0.0
        cur = start_date
        from datetime import timedelta

        while cur <= end_date:
            d = self.daily_intake(db, actor, cur)
            days.append(d)
            total_p += d["total_protein"]
            total_c += d["total_carbs"]
            total_f += d["total_fat"]
            total_cal += d["total_calories"]
            cur += timedelta(days=1)
        n = max(len(days), 1)
        return {
            "start_date": start_date,
            "end_date": end_date,
            "days": days,
            "avg_protein": total_p / n,
            "avg_carbs": total_c / n,
            "avg_fat": total_f / n,
            "avg_calories": total_cal / n,
        }
