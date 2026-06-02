"""nutrition: snapshot per-100g nutrition on meal_items + rewrite daily_intake

Revision ID: nutrition_0002
Revises: nutrition_0001
Create Date: 2026-04-28

Spec change: meal history must be self-contained against (a) family-membership
changes that alter the user's RLS view of inventory and (b) corrections to
food_db nutritional data that would otherwise rewrite past meals.

  * Add four per-100g columns to meal_items, populated from food_db at
    insert time by the service layer.
  * Backfill existing rows from food_db.food_types via the inventory.food_items
    join, then promote the columns to NOT NULL.
  * Replace daily_intake view with one that aggregates from snapshotted
    columns — no JOIN to inventory or food_db.
"""
from __future__ import annotations

from alembic import op

revision = "nutrition_0002"
down_revision = "nutrition_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ----------------------------------------------------------------
        -- 1. Add columns nullable for backfill
        ----------------------------------------------------------------
        ALTER TABLE nutrition.meal_items
            ADD COLUMN protein_per_100g  FLOAT,
            ADD COLUMN carbs_per_100g    FLOAT,
            ADD COLUMN fat_per_100g      FLOAT,
            ADD COLUMN calories_per_100g FLOAT;

        ----------------------------------------------------------------
        -- 2. Backfill from current food_db values via inventory join
        ----------------------------------------------------------------
        UPDATE nutrition.meal_items mi
        SET protein_per_100g  = ft.protein_per_100g,
            carbs_per_100g    = ft.carbs_per_100g,
            fat_per_100g      = ft.fat_per_100g,
            calories_per_100g = ft.calories_per_100g
        FROM inventory.food_items fi
        JOIN food_db.food_types ft ON ft.id = fi.food_type_id
        WHERE mi.food_item_id = fi.id;

        ----------------------------------------------------------------
        -- 3. Promote to NOT NULL with non-negative CHECKs
        ----------------------------------------------------------------
        ALTER TABLE nutrition.meal_items
            ALTER COLUMN protein_per_100g  SET NOT NULL,
            ALTER COLUMN carbs_per_100g    SET NOT NULL,
            ALTER COLUMN fat_per_100g      SET NOT NULL,
            ALTER COLUMN calories_per_100g SET NOT NULL,
            ADD CONSTRAINT meal_items_protein_nonneg  CHECK (protein_per_100g  >= 0),
            ADD CONSTRAINT meal_items_carbs_nonneg    CHECK (carbs_per_100g    >= 0),
            ADD CONSTRAINT meal_items_fat_nonneg      CHECK (fat_per_100g      >= 0),
            ADD CONSTRAINT meal_items_calories_nonneg CHECK (calories_per_100g >= 0);

        ----------------------------------------------------------------
        -- 4. Replace daily_intake view: no JOIN to inventory or food_db
        ----------------------------------------------------------------
        DROP VIEW IF EXISTS nutrition.daily_intake;
        CREATE VIEW nutrition.daily_intake AS
        SELECT
            m.user_id,
            DATE(m.occurred_at) AS date,
            SUM(mi.quantity_grams * mi.protein_per_100g  / 100) AS total_protein,
            SUM(mi.quantity_grams * mi.carbs_per_100g    / 100) AS total_carbs,
            SUM(mi.quantity_grams * mi.fat_per_100g      / 100) AS total_fat,
            SUM(mi.quantity_grams * mi.calories_per_100g / 100) AS total_calories,
            COUNT(DISTINCT m.id) AS meal_count
        FROM nutrition.meals m
        JOIN nutrition.meal_items mi ON m.id = mi.meal_id
        GROUP BY m.user_id, DATE(m.occurred_at);
        GRANT SELECT ON nutrition.daily_intake TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP VIEW IF EXISTS nutrition.daily_intake;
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
        GRANT SELECT ON nutrition.daily_intake TO app_user;

        ALTER TABLE nutrition.meal_items
            DROP CONSTRAINT IF EXISTS meal_items_calories_nonneg,
            DROP CONSTRAINT IF EXISTS meal_items_fat_nonneg,
            DROP CONSTRAINT IF EXISTS meal_items_carbs_nonneg,
            DROP CONSTRAINT IF EXISTS meal_items_protein_nonneg,
            DROP COLUMN IF EXISTS calories_per_100g,
            DROP COLUMN IF EXISTS fat_per_100g,
            DROP COLUMN IF EXISTS carbs_per_100g,
            DROP COLUMN IF EXISTS protein_per_100g;
        """
    )
