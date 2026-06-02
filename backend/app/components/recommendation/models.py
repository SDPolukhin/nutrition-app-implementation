from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import ARRAY, DOUBLE_PRECISION, JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PreferenceComparison(Base):
    __tablename__ = "preference_comparisons"
    __table_args__ = (
        CheckConstraint(
            "food_a_type IN ('food_type', 'recipe')",
            name="preference_comparisons_food_a_type_check",
        ),
        CheckConstraint(
            "food_b_type IN ('food_type', 'recipe')",
            name="preference_comparisons_food_b_type_check",
        ),
        CheckConstraint(
            "chosen_food_id IN (food_a_id, food_b_id)",
            name="preference_comparisons_chosen_check",
        ),
        {"schema": "recommendations"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), nullable=False
    )
    food_a_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    food_a_type: Mapped[str] = mapped_column(String, nullable=False)
    food_b_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    food_b_type: Mapped[str] = mapped_column(String, nullable=False)
    chosen_food_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BradleyTerryParameter(Base):
    __tablename__ = "bradley_terry_parameters"
    __table_args__ = (
        CheckConstraint(
            "item_type IN ('food_type', 'recipe')",
            name="bradley_terry_item_type_check",
        ),
        {"schema": "recommendations"},
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), primary_key=True
    )
    item_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    item_type: Mapped[str] = mapped_column(String, primary_key=True)
    mu: Mapped[float] = mapped_column(Float, nullable=False)
    last_updated: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ModelMetadata(Base):
    __tablename__ = "model_metadata"
    __table_args__ = (
        CheckConstraint("total_comparisons >= 0", name="model_metadata_total_nonneg"),
        CheckConstraint(
            "last_fit_comparison_count >= 0",
            name="model_metadata_last_fit_nonneg",
        ),
        {"schema": "recommendations"},
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), primary_key=True
    )
    total_comparisons: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_fit_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_fit_comparison_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    convergence_iterations: Mapped[int | None] = mapped_column(Integer, nullable=True)
    regression_last_fit_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    regression_n_items: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PreferenceRegression(Base):
    __tablename__ = "preference_regression"
    __table_args__ = (
        CheckConstraint("feature_dim > 0", name="preference_regression_dim_positive"),
        CheckConstraint("ridge_lambda >= 0", name="preference_regression_lambda_nonneg"),
        CheckConstraint(
            "n_training_items >= 0", name="preference_regression_n_nonneg"
        ),
        {"schema": "recommendations"},
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), primary_key=True
    )
    weights: Mapped[list[float]] = mapped_column(ARRAY(DOUBLE_PRECISION), nullable=False)
    feature_dim: Mapped[int] = mapped_column(Integer, nullable=False)
    ridge_lambda: Mapped[float] = mapped_column(DOUBLE_PRECISION, nullable=False)
    n_training_items: Mapped[int] = mapped_column(Integer, nullable=False)
    r2_in_sample: Mapped[float | None] = mapped_column(DOUBLE_PRECISION, nullable=True)
    model_name: Mapped[str] = mapped_column(String, nullable=False)
    last_fit_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RecommendationHistory(Base):
    __tablename__ = "recommendation_history"
    __table_args__ = (
        CheckConstraint(
            "meal_type IN ('breakfast', 'lunch', 'dinner', 'snack')",
            name="recommendation_history_meal_type_check",
        ),
        {"schema": "recommendations"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), nullable=False
    )
    meal_type: Mapped[str] = mapped_column(String, nullable=False)
    recommended_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    recommended_meal: Mapped[dict] = mapped_column(JSONB, nullable=False)
    was_accepted: Mapped[bool | None] = mapped_column(nullable=True)
