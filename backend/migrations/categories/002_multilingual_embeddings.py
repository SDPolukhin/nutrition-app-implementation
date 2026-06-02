"""categories: switch default embedding model to multilingual

Revision ID: categories_0002
Revises: categories_0001
Create Date: 2026-05-16

Drops embeddings produced by the old English-only ``all-MiniLM-L6-v2``
encoder and points the column default at ``paraphrase-multilingual-
MiniLM-L12-v2``. Both models output 384-dim vectors, so the pgvector
column type and any indexes carry over unchanged.

The runtime service path (``CategorizationService._backfill_missing_
embeddings``) repopulates each family's category vectors lazily on the
next ``/categories/suggest`` call, so no explicit recompute is needed
here. Categories whose vectors were already on the new model (because
they were created after the swap) are left alone.
"""
from __future__ import annotations

from alembic import op

revision = "categories_0002"
down_revision = "categories_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DELETE FROM categories.category_embeddings
            WHERE model_name = 'all-MiniLM-L6-v2';
        ALTER TABLE categories.category_embeddings
            ALTER COLUMN model_name
            SET DEFAULT 'paraphrase-multilingual-MiniLM-L12-v2';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM categories.category_embeddings
            WHERE model_name = 'paraphrase-multilingual-MiniLM-L12-v2';
        ALTER TABLE categories.category_embeddings
            ALTER COLUMN model_name SET DEFAULT 'all-MiniLM-L6-v2';
        """
    )
