"""recipes: add template_macro_envelope

Revision ID: recipes_0003
Revises: recipes_0002
Create Date: 2026-05-20

Caches the vertex set of each template's macro-feasibility polytope
(see app.components.recipe_management.envelope). Lets the recommender
treat a recipe as a small bundle of deterministic candidates sharing
the parent template's Bradley-Terry mu, without paying LP cost on the
recommendation hot path.
"""
from __future__ import annotations

from alembic import op

revision = "recipes_0003"
down_revision = "recipes_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE recipes.template_macro_envelope (
            template_id       UUID NOT NULL
                REFERENCES recipes.recipe_templates(id) ON DELETE CASCADE,
            vertex_label      TEXT NOT NULL,
            currency_code     CHAR(3) NOT NULL,
            protein_per_100g  FLOAT NOT NULL,
            carbs_per_100g    FLOAT NOT NULL,
            fat_per_100g      FLOAT NOT NULL,
            calories_per_100g FLOAT NOT NULL,
            cost_per_100g     FLOAT NULL,
            instantiation     JSONB NOT NULL,
            constraints_hash  VARCHAR(64) NOT NULL,
            computed_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (template_id, vertex_label, currency_code),
            CONSTRAINT envelope_vertex_label_check CHECK (
                vertex_label IN (
                    'max_protein','max_carbs','max_fat',
                    'min_calories','min_cost','balanced'
                )
            )
        );

        CREATE INDEX idx_template_macro_envelope_template
            ON recipes.template_macro_envelope(template_id);

        ALTER TABLE recipes.template_macro_envelope ENABLE ROW LEVEL SECURITY;

        -- Inherit visibility from the parent template's family.
        CREATE POLICY template_macro_envelope_access
            ON recipes.template_macro_envelope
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
        DROP TABLE IF EXISTS recipes.template_macro_envelope CASCADE;
        """
    )
