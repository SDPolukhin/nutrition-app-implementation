from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import get_settings
from app.database import Base


_EMBEDDING_DIM = get_settings().embedding_dimension


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("family_id", "parent_category_id", "name", name="uq_categories_sibling"),
        {"schema": "categories"},
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    family_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.families.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    parent_category_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.categories.id", ondelete="CASCADE"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    embeddings: Mapped[list[CategoryEmbedding]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )


class FoodCategoryAssignment(Base):
    __tablename__ = "food_category_assignments"
    __table_args__ = {"schema": "categories"}

    food_type_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("food_db.food_types.id"),
        primary_key=True,
    )
    family_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.families.id"),
        primary_key=True,
    )
    category_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.categories.id", ondelete="CASCADE"),
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class CategoryEmbedding(Base):
    """One vector per prototype that represents a category.

    Index 0 is reserved for the bare category name, so every category
    has at least one row from the moment it's created — the rest are
    LLM-generated example foods that act as additional "facets" of the
    category. Suggest scoring runs ``MIN(cosine_distance)`` grouped by
    ``category_id`` so the best-matching prototype carries the
    category, with no centroid averaging.
    """

    __tablename__ = "category_embeddings"
    __table_args__ = {"schema": "categories"}

    category_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("categories.categories.id", ondelete="CASCADE"),
        primary_key=True,
    )
    prototype_index: Mapped[int] = mapped_column(
        Integer, primary_key=True
    )
    source_text: Mapped[str] = mapped_column(String, nullable=False)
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

    category: Mapped[Category] = relationship(back_populates="embeddings")
