"""nutrition schema initial

Revision ID: nutrition_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op

revision = "nutrition_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE nutrition.nutrition_goals (
            user_id         UUID PRIMARY KEY REFERENCES users.users(id),
            protein_target  INT NOT NULL CHECK (protein_target > 0),
            carbs_target    INT NOT NULL CHECK (carbs_target > 0),
            fat_target      INT NOT NULL CHECK (fat_target > 0),
            calories_target INT NOT NULL CHECK (calories_target > 0),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE nutrition.meals (
            id          UUID PRIMARY KEY,
            user_id     UUID NOT NULL REFERENCES users.users(id),
            meal_type   TEXT NOT NULL CHECK (meal_type IN (
                'breakfast', 'lunch', 'dinner', 'snack'
            )),
            occurred_at TIMESTAMPTZ NOT NULL,
            notes       TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE nutrition.meal_items (
            id                UUID PRIMARY KEY,
            meal_id           UUID NOT NULL REFERENCES nutrition.meals(id) ON DELETE CASCADE,
            food_item_id      UUID NOT NULL REFERENCES inventory.food_items(id),
            quantity_consumed FLOAT NOT NULL CHECK (quantity_consumed > 0),
            unit              TEXT NOT NULL CHECK (unit IN (
                'grams', 'cup', 'tablespoon', 'teaspoon', 'serving'
            )),
            quantity_grams    FLOAT NOT NULL CHECK (quantity_grams > 0),
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE VIEW nutrition.daily_intake AS
        SELECT
            m.user_id,
            DATE(m.occurred_at) AS date,
            SUM(mi.quantity_grams * ft.protein_per_100g / 100)  AS total_protein,
            SUM(mi.quantity_grams * ft.carbs_per_100g / 100)    AS total_carbs,
            SUM(mi.quantity_grams * ft.fat_per_100g / 100)      AS total_fat,
            SUM(mi.quantity_grams * ft.calories_per_100g / 100) AS total_calories,
            COUNT(DISTINCT m.id) AS meal_count
        FROM nutrition.meals m
        JOIN nutrition.meal_items mi ON m.id = mi.meal_id
        JOIN inventory.food_items fi ON mi.food_item_id = fi.id
        JOIN food_db.food_types ft ON fi.food_type_id = ft.id
        GROUP BY m.user_id, DATE(m.occurred_at);

        CREATE INDEX idx_meals_user ON nutrition.meals(user_id);
        CREATE INDEX idx_meals_user_occurred_at ON nutrition.meals(user_id, occurred_at);
        CREATE INDEX idx_meal_items_meal ON nutrition.meal_items(meal_id);
        CREATE INDEX idx_meal_items_food_item ON nutrition.meal_items(food_item_id);

        ALTER TABLE nutrition.nutrition_goals ENABLE ROW LEVEL SECURITY;
        ALTER TABLE nutrition.meals ENABLE ROW LEVEL SECURITY;

        CREATE POLICY nutrition_goals_access ON nutrition.nutrition_goals
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);

        CREATE POLICY meals_access ON nutrition.meals
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);

        GRANT USAGE ON SCHEMA nutrition TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA nutrition TO app_user;
        GRANT SELECT ON nutrition.daily_intake TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA nutrition
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP VIEW IF EXISTS nutrition.daily_intake;
        DROP TABLE IF EXISTS nutrition.meal_items CASCADE;
        DROP TABLE IF EXISTS nutrition.meals CASCADE;
        DROP TABLE IF EXISTS nutrition.nutrition_goals CASCADE;
        """
    )
