from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.database import Base

_EMBEDDING_DIM = get_settings().embedding_dimension


class RecipeTemplate(Base):
    __tablename__ = "recipe_templates"
    __table_args__ = (
        UniqueConstraint("family_id", "name", name="uq_recipe_templates_family_name"),
        {"schema": "recipes"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    created_by_user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.users.id"), nullable=False
    )
    family_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.families.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    instructions: Mapped[str | None] = mapped_column(String, nullable=True)
    is_shared_with_family: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    # The category every dish cooked from this template inherits. Null
    # means the template (and any future cooked instances) stay
    # uncategorized — useful while the user is still building their
    # taxonomy. ON DELETE SET NULL on the FK keeps the template alive
    # if its category is later removed.
    category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    constraints: Mapped[list[TemplateIngredientConstraint]] = relationship(
        back_populates="template", cascade="all, delete-orphan"
    )


class TemplateIngredientConstraint(Base):
    __tablename__ = "template_ingredient_constraints"
    __table_args__ = (
        CheckConstraint(
            "min_fraction >= 0 AND min_fraction <= 1", name="constraint_min_fraction_range"
        ),
        CheckConstraint(
            "max_fraction >= min_fraction AND max_fraction <= 1",
            name="constraint_max_fraction_range",
        ),
        {"schema": "recipes"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    template_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("recipes.recipe_templates.id", ondelete="CASCADE"),
        nullable=False,
    )
    category_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.categories.id"),
        nullable=False,
    )
    min_fraction: Mapped[float] = mapped_column(Float, nullable=False)
    max_fraction: Mapped[float] = mapped_column(Float, nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    template: Mapped[RecipeTemplate] = relationship(back_populates="constraints")


class TemplateMacroEnvelope(Base):
    """Precomputed vertices of a template's macro-feasibility polytope.

    Each row is one extremal instantiation (max-protein, max-carbs,
    max-fat, min-calories, min-cost, balanced) of the recipe's per-100 g
    macro vector, scoped to a single currency so the cost column is
    comparable. See ``recipe_management.envelope`` for the LP that
    produces them and the Recommendation component for how they are
    consumed.

    ``constraints_hash`` lets the cache notice template edits without
    needing an ``updated_at`` on ``recipe_templates``; ``computed_at``
    drives a coarse TTL that catches drift in upstream prices and
    category assignments.
    """

    __tablename__ = "template_macro_envelope"
    __table_args__ = (
        CheckConstraint(
            "vertex_label IN ('max_protein','max_carbs','max_fat',"
            "'min_calories','min_cost','balanced')",
            name="envelope_vertex_label_check",
        ),
        {"schema": "recipes"},
    )

    template_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("recipes.recipe_templates.id", ondelete="CASCADE"),
        primary_key=True,
    )
    vertex_label: Mapped[str] = mapped_column(String, primary_key=True)
    currency_code: Mapped[str] = mapped_column(String(3), primary_key=True)
    protein_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    carbs_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    fat_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    calories_per_100g: Mapped[float] = mapped_column(Float, nullable=False)
    cost_per_100g: Mapped[float | None] = mapped_column(Float, nullable=True)
    instantiation: Mapped[dict] = mapped_column(JSONB, nullable=False)
    constraints_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RecipeTemplateEmbedding(Base):
    """Name embedding for a recipe template.

    Used by the recommender's per-user ridge regression to predict mu
    for templates the user has not been compared on, mirroring the
    food-name embedding path in ``food_db.food_type_embeddings``.
    Lives in the ``recipes`` schema next to the template itself so
    deletions cascade naturally and the family-owned RLS policy can
    JOIN through ``recipe_templates``.
    """

    __tablename__ = "recipe_template_embeddings"
    __table_args__ = {"schema": "recipes"}

    template_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("recipes.recipe_templates.id", ondelete="CASCADE"),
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
