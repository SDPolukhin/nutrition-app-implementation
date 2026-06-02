from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class NutritionGoal(Base):
    __tablename__ = "nutrition_goals"
    __table_args__ = (
        CheckConstraint("protein_target > 0", name="nutrition_goals_protein_positive"),
        CheckConstraint("carbs_target > 0", name="nutrition_goals_carbs_positive"),
        CheckConstraint("fat_target > 0", name="nutrition_goals_fat_positive"),
        CheckConstraint("calories_target > 0", name="nutrition_goals_calories_positive"),
        {"schema": "nutrition"},
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), primary_key=True
    )
    protein_target: Mapped[int] = mapped_column(Integer, nullable=False)
    carbs_target: Mapped[int] = mapped_column(Integer, nullable=False)
    fat_target: Mapped[int] = mapped_column(Integer, nullable=False)
    calories_target: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Meal(Base):
    __tablename__ = "meals"
    __table_args__ = (
        CheckConstraint(
            "meal_type IN ('breakfast', 'lunch', 'dinner', 'snack')",
            name="meals_type_check",
        ),
        {"schema": "nutrition"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), nullable=False
    )
    meal_type: Mapped[str] = mapped_column(String, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MealItem(Base):
    """Snapshotted record of one food consumed at a meal.

    Per-100g nutrition values are copied onto the row at insert time so that
    historical aggregates (daily_intake) are independent of upstream changes
    to inventory.food_items / food_db.food_types — see schema spec for
    rationale.
    """

    __tablename__ = "meal_items"
    __table_args__ = (
        CheckConstraint("quantity_consumed > 0", name="meal_items_consumed_positive"),
        CheckConstraint("quantity_grams > 0", name="meal_items_grams_positive"),
        CheckConstraint("protein_per_100g >= 0", name="meal_items_protein_nonneg"),
        CheckConstraint("carbs_per_100g >= 0", name="meal_items_carbs_nonneg"),
        CheckConstraint("fat_per_100g >= 0", name="meal_items_fat_nonneg"),
        CheckConstraint("calories_per_100g >= 0", name="meal_items_calories_nonneg"),
        CheckConstraint(
            "unit IN ('grams', 'cup', 'tablespoon', 'teaspoon', 'serving')",
            name="meal_items_unit_check",
        ),
        {"schema": "nutrition"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    meal_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("nutrition.meals.id", ondelete="CASCADE"),
        nullable=False,
    )
    food_item_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("inventory.food_items.id"),
        nullable=False,
    )
    quantity_consumed: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String, nullable=False)
    quantity_grams: Mapped[float] = mapped_column(Float, nullable=False)
    protein_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    carbs_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    fat_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    calories_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
