from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.database import Base


_EMBEDDING_DIM = get_settings().embedding_dimension


class FoodType(Base):
    __tablename__ = "food_types"
    __table_args__ = (
        CheckConstraint("protein_per_100g >= 0", name="food_types_protein_nonneg"),
        CheckConstraint("carbs_per_100g >= 0", name="food_types_carbs_nonneg"),
        CheckConstraint("fat_per_100g >= 0", name="food_types_fat_nonneg"),
        CheckConstraint("calories_per_100g >= 0", name="food_types_calories_nonneg"),
        CheckConstraint(
            "source IN ('openfoodfacts', 'user_created', 'prepared_dish', 'seed')",
            name="food_types_source_check",
        ),
        UniqueConstraint("barcode", "created_by_family_id", name="uq_food_types_barcode_family"),
        {"schema": "food_db"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    # {"en": "...", "ru": "..."}. Populated for seed-catalog rows and any
    # future bulk-imported global food. NULL on user_created /
    # openfoodfacts rows — service falls back to `name`.
    name_translations: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    protein_per_100g: Mapped[int] = mapped_column(Integer, nullable=False)
    carbs_per_100g: Mapped[int] = mapped_column(Integer, nullable=False)
    fat_per_100g: Mapped[int] = mapped_column(Integer, nullable=False)
    calories_per_100g: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True)
    barcode: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by_family_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), nullable=True
    )
    recipe_template_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("recipes.recipe_templates.id"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    servings: Mapped[list[StandardServing]] = relationship(
        back_populates="food_type", cascade="all, delete-orphan"
    )


class StandardServing(Base):
    __tablename__ = "standard_servings"
    __table_args__ = (
        CheckConstraint(
            "label IN ('cup', 'tablespoon', 'teaspoon', 'serving')",
            name="standard_servings_label_check",
        ),
        CheckConstraint("grams > 0", name="standard_servings_grams_positive"),
        CheckConstraint(
            "source IN ('openfoodfacts', 'user_created', 'seed')",
            name="standard_servings_source_check",
        ),
        UniqueConstraint("food_type_id", "label", name="uq_standard_servings_food_label"),
        {"schema": "food_db"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    food_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("food_db.food_types.id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String, nullable=False)
    grams: Mapped[float] = mapped_column(Float, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    source: Mapped[str] = mapped_column(String, nullable=False)

    food_type: Mapped[FoodType] = relationship(back_populates="servings")


class FoodPrice(Base):
    __tablename__ = "food_prices"
    __table_args__ = (
        CheckConstraint(
            "source IN ('receipt', 'open_prices', 'usda_fmap', 'eurostat_hicp', 'rosstat')",
            name="food_prices_source_check",
        ),
        CheckConstraint("price_per_100g >= 0", name="food_prices_price_nonneg"),
        CheckConstraint(
            "(source = 'receipt' AND family_id IS NOT NULL) OR "
            "(source <> 'receipt' AND family_id IS NULL)",
            name="food_prices_family_source_consistency",
        ),
        UniqueConstraint(
            "food_type_id", "source", "family_id", "currency_code", "region_code", "observed_at",
            name="uq_food_prices_observation",
        ),
        {"schema": "food_db"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    food_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("food_db.food_types.id", ondelete="CASCADE"),
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String, nullable=False)
    family_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.families.id", ondelete="CASCADE"),
        nullable=True,
    )
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String, nullable=True)
    price_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    external_ref: Mapped[str | None] = mapped_column(String, nullable=True)


class ExternalCategoryPrice(Base):
    __tablename__ = "external_category_prices"
    __table_args__ = (
        CheckConstraint(
            "source IN ('usda_fmap', 'eurostat_hicp', 'rosstat')",
            name="external_category_prices_source_check",
        ),
        CheckConstraint(
            "price_per_100g >= 0", name="external_category_prices_price_nonneg"
        ),
        UniqueConstraint(
            "source", "external_code", "currency_code", "region_code", "observed_at",
            name="uq_external_category_prices_observation",
        ),
        {"schema": "food_db"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    source: Mapped[str] = mapped_column(String, nullable=False)
    external_code: Mapped[str] = mapped_column(String, nullable=False)
    external_label: Mapped[str] = mapped_column(String, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String, nullable=True)
    price_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FoodTypeEmbedding(Base):
    __tablename__ = "food_type_embeddings"
    __table_args__ = {"schema": "food_db"}

    food_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("food_db.food_types.id", ondelete="CASCADE"),
        primary_key=True,
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(_EMBEDDING_DIM), nullable=False)
    model_name: Mapped[str] = mapped_column(
        String,
        nullable=False,
        default="paraphrase-multilingual-MiniLM-L12-v2",
        server_default="paraphrase-multilingual-MiniLM-L12-v2",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FoodTypeExternalCategory(Base):
    __tablename__ = "food_type_external_category"
    __table_args__ = (
        CheckConstraint(
            "source IN ('usda_fmap', 'eurostat_hicp', 'rosstat')",
            name="food_type_external_category_source_check",
        ),
        CheckConstraint(
            "match_score >= 0 AND match_score <= 1",
            name="food_type_external_category_score_range",
        ),
        {"schema": "food_db"},
    )

    food_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("food_db.food_types.id", ondelete="CASCADE"),
        primary_key=True,
    )
    source: Mapped[str] = mapped_column(String, primary_key=True)
    external_code: Mapped[str | None] = mapped_column(String, nullable=True)
    match_score: Mapped[float] = mapped_column(Float, nullable=False)
    resolution_model: Mapped[str] = mapped_column(String, nullable=False)
    resolved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
