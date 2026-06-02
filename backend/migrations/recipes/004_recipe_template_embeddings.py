"""recipes: add recipe_template_embeddings

Revision ID: recipes_0004
Revises: recipes_0003
Create Date: 2026-05-20

Caches name embeddings for recipe templates so the per-user ridge
regression (preference_regression) can score templates the user has
never been compared on, mirroring the food-name embedding path. The
table lives alongside the templates in the `recipes` schema and
inherits the templates' family-owned RLS by JOIN.
"""
from __future__ import annotations

from alembic import op

revision = "recipes_0004"
down_revision = "recipes_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE recipes.recipe_template_embeddings (
            template_id UUID PRIMARY KEY
                REFERENCES recipes.recipe_templates(id) ON DELETE CASCADE,
            embedding   VECTOR(384) NOT NULL,
            model_name  TEXT NOT NULL
                DEFAULT 'paraphrase-multilingual-MiniLM-L12-v2',
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        ALTER TABLE recipes.recipe_template_embeddings ENABLE ROW LEVEL SECURITY;

        CREATE POLICY recipe_template_embeddings_access
            ON recipes.recipe_template_embeddings
            FOR ALL TO app_user
            USING (
                EXISTS (
                    SELECT 1 FROM recipes.recipe_templates t
                    WHERE t.id = template_id
                      AND t.family_id = ANY (
                          current_setting('app.user_family_ids', true)::UUID[]
                      )
                )
            )
            WITH CHECK (
                EXISTS (
                    SELECT 1 FROM recipes.recipe_templates t
                    WHERE t.id = template_id
                      AND t.family_id = ANY (
                          current_setting('app.user_family_ids', true)::UUID[]
                      )
                )
            );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS recipes.recipe_template_embeddings CASCADE;
        """
    )
