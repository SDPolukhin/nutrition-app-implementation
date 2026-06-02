"""food_db schema initial

Revision ID: food_db_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op

revision = "food_db_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE food_db.food_types (
            id                   UUID PRIMARY KEY,
            name                 TEXT NOT NULL,
            protein_per_100g     INT NOT NULL,
            carbs_per_100g       INT NOT NULL,
            fat_per_100g         INT NOT NULL,
            calories_per_100g    INT NOT NULL,
            CHECK (protein_per_100g >= 0),
            CHECK (carbs_per_100g >= 0),
            CHECK (fat_per_100g >= 0),
            CHECK (calories_per_100g >= 0),
            source               TEXT NOT NULL
                CHECK (source IN ('openfoodfacts', 'user_created', 'prepared_dish')),
            external_id          TEXT,
            barcode              TEXT,
            created_by_family_id UUID,
            recipe_template_id   UUID,
            created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (barcode, created_by_family_id)
        );

        CREATE TABLE food_db.standard_servings (
            id           UUID PRIMARY KEY,
            food_type_id UUID NOT NULL REFERENCES food_db.food_types(id) ON DELETE CASCADE,
            label        TEXT NOT NULL CHECK (label IN (
                'cup', 'tablespoon', 'teaspoon', 'serving'
            )),
            grams        FLOAT NOT NULL CHECK (grams > 0),
            is_default   BOOLEAN NOT NULL DEFAULT false,
            source       TEXT NOT NULL CHECK (source IN ('openfoodfacts', 'user_created')),
            UNIQUE (food_type_id, label)
        );

        CREATE INDEX idx_food_types_family ON food_db.food_types(created_by_family_id)
            WHERE created_by_family_id IS NOT NULL;
        CREATE INDEX idx_food_types_source ON food_db.food_types(source);
        CREATE INDEX idx_food_types_name ON food_db.food_types USING gin(name gin_trgm_ops);
        CREATE INDEX idx_food_types_barcode ON food_db.food_types(barcode)
            WHERE barcode IS NOT NULL;
        CREATE UNIQUE INDEX idx_food_types_barcode_global
            ON food_db.food_types(barcode)
            WHERE barcode IS NOT NULL AND created_by_family_id IS NULL;
        CREATE INDEX idx_food_types_recipe_template ON food_db.food_types(recipe_template_id)
            WHERE recipe_template_id IS NOT NULL;
        CREATE INDEX idx_standard_servings_food_type ON food_db.standard_servings(food_type_id);
        CREATE UNIQUE INDEX idx_standard_servings_default ON food_db.standard_servings(food_type_id)
            WHERE is_default = true;

        ALTER TABLE food_db.food_types ENABLE ROW LEVEL SECURITY;
        CREATE POLICY food_types_access ON food_db.food_types
            FOR ALL TO app_user
            USING (
                created_by_family_id IS NULL
                OR created_by_family_id = ANY (current_setting('app.user_family_ids', true)::UUID[])
            )
            WITH CHECK (
                created_by_family_id IS NULL
                OR created_by_family_id = ANY (current_setting('app.user_family_ids', true)::UUID[])
            );

        GRANT USAGE ON SCHEMA food_db TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA food_db TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA food_db
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS food_db.standard_servings CASCADE;
        DROP TABLE IF EXISTS food_db.food_types CASCADE;
        """
    )
