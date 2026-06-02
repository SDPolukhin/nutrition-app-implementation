"""food_db: seed catalog support + initial seed load

Revision ID: food_db_0004
Revises: food_db_0003
Create Date: 2026-05-20

Two changes:

1. Widen `food_types.source` CHECK to admit the new `'seed'` value, add a
   nullable `name_translations` JSONB column for per-locale display names,
   and create a partial unique index on `(external_id) WHERE source =
   'seed'` so the seed loader can upsert idempotently keyed by USDA FDC id.

2. Load the bundled global catalog from
   `app/components/food_database/seed_data/global_foods.json` via the
   `load_global_foods` helper, so every fresh deployment ships with the
   default set of generic foods (rice, chicken, apples, …). The loader is
   idempotent: re-running `alembic upgrade head` either no-ops or updates
   macros in place when the bundled JSON has been bumped between releases.

See `components/food-database/component.md` (Global Seed Catalog) for the
rationale and the curation policy of `global_foods.json`.
"""
from __future__ import annotations

from alembic import op

from app.components.food_database.seed import load_global_foods

revision = "food_db_0004"
down_revision = "food_db_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE food_db.food_types
            DROP CONSTRAINT IF EXISTS food_types_source_check;
        ALTER TABLE food_db.food_types
            ADD CONSTRAINT food_types_source_check
            CHECK (source IN ('openfoodfacts', 'user_created', 'prepared_dish', 'seed'));

        ALTER TABLE food_db.food_types
            ADD COLUMN IF NOT EXISTS name_translations JSONB;

        CREATE UNIQUE INDEX IF NOT EXISTS idx_food_types_seed_external_id
            ON food_db.food_types (external_id)
            WHERE source = 'seed';

        ALTER TABLE food_db.standard_servings
            DROP CONSTRAINT IF EXISTS standard_servings_source_check;
        ALTER TABLE food_db.standard_servings
            ADD CONSTRAINT standard_servings_source_check
            CHECK (source IN ('openfoodfacts', 'user_created', 'seed'));
        """
    )

    # Load the bundled catalog under the same connection/transaction. The
    # loader uses INSERT ... ON CONFLICT (external_id) WHERE source='seed'
    # DO UPDATE so it is safe to re-run on every upgrade.
    load_global_foods(op.get_bind())


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM food_db.food_types WHERE source = 'seed';

        DROP INDEX IF EXISTS food_db.idx_food_types_seed_external_id;

        ALTER TABLE food_db.food_types
            DROP COLUMN IF EXISTS name_translations;

        ALTER TABLE food_db.food_types
            DROP CONSTRAINT IF EXISTS food_types_source_check;
        ALTER TABLE food_db.food_types
            ADD CONSTRAINT food_types_source_check
            CHECK (source IN ('openfoodfacts', 'user_created', 'prepared_dish'));

        ALTER TABLE food_db.standard_servings
            DROP CONSTRAINT IF EXISTS standard_servings_source_check;
        ALTER TABLE food_db.standard_servings
            ADD CONSTRAINT standard_servings_source_check
            CHECK (source IN ('openfoodfacts', 'user_created'));
        """
    )
