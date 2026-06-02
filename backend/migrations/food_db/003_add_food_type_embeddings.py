"""food_db: food_type_embeddings

Revision ID: food_db_0003
Revises: food_db_0002
Create Date: 2026-05-19

Caches a MiniLM embedding of the FoodType's display name. Mirrors the
shape of categories.category_embeddings — same model, same dimension —
so the same EmbeddingService can populate it. Used by the Recommendation
component as the feature space for the per-user ridge preference
predictor and the diverse/uncertain probe selector; the table itself
makes no commitment to either use.

No RLS — food types are globally readable already (food_db.food_types
admits global rows via its own policy), so embeddings of their names
are too.
"""
from __future__ import annotations

from alembic import op

from app.config import get_settings

revision = "food_db_0003"
down_revision = "food_db_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    dim = get_settings().embedding_dimension
    model_default = get_settings().embedding_model_name
    op.execute(
        f"""
        CREATE TABLE food_db.food_type_embeddings (
            food_type_id UUID PRIMARY KEY
                           REFERENCES food_db.food_types(id) ON DELETE CASCADE,
            embedding    VECTOR({dim}) NOT NULL,
            model_name   TEXT NOT NULL DEFAULT '{model_default}',
            updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_food_type_embeddings_vector
            ON food_db.food_type_embeddings USING ivfflat (embedding vector_cosine_ops);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS food_db.food_type_embeddings CASCADE;")
