"""recipes schema initial

Revision ID: recipes_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op

revision = "recipes_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE recipes.recipe_templates (
            id                          UUID PRIMARY KEY,
            created_by_user_id          UUID NOT NULL REFERENCES users.users(id),
            family_id                   UUID NOT NULL REFERENCES users.families(id),
            name                        TEXT NOT NULL,
            instructions                TEXT,
            estimated_prep_time_minutes INT,
            is_shared_with_family       BOOLEAN NOT NULL DEFAULT false,
            created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (family_id, name)
        );

        CREATE TABLE recipes.template_ingredient_constraints (
            id           UUID PRIMARY KEY,
            template_id  UUID NOT NULL REFERENCES recipes.recipe_templates(id) ON DELETE CASCADE,
            category_id  UUID NOT NULL REFERENCES categories.categories(id),
            min_fraction FLOAT NOT NULL,
            max_fraction FLOAT NOT NULL,
            is_required  BOOLEAN NOT NULL DEFAULT false,
            CHECK (min_fraction >= 0 AND min_fraction <= 1),
            CHECK (max_fraction >= min_fraction AND max_fraction <= 1)
        );

        CREATE INDEX idx_recipe_templates_family ON recipes.recipe_templates(family_id);
        CREATE INDEX idx_recipe_templates_user ON recipes.recipe_templates(created_by_user_id);
        CREATE INDEX idx_template_constraints_template
            ON recipes.template_ingredient_constraints(template_id);
        CREATE INDEX idx_template_constraints_category
            ON recipes.template_ingredient_constraints(category_id);

        ALTER TABLE recipes.recipe_templates ENABLE ROW LEVEL SECURITY;

        CREATE POLICY recipe_templates_access ON recipes.recipe_templates
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        GRANT USAGE ON SCHEMA recipes TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA recipes TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA recipes
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS recipes.template_ingredient_constraints CASCADE;
        DROP TABLE IF EXISTS recipes.recipe_templates CASCADE;
        """
    )
