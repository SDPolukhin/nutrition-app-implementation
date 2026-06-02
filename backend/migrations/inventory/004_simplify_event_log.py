"""inventory: denormalize remaining_quantity, drop PURCHASED, add origin

Revision ID: inventory_0004
Revises: inventory_0003
Create Date: 2026-04-28

Spec change: the inventory component is no longer event-sourced. The current
state lives on ``food_items.remaining_quantity`` (denormalized) and is mutated
in the same transaction as each appended event. ``inventory_events`` is now an
audit log only — not authoritative for state. As a consequence:

  * Add ``origin`` column to ``food_items`` (PURCHASED / PREPARED / MANUAL).
  * Add ``remaining_quantity`` column with CHECK 0 ≤ remaining ≤ initial.
  * Remove ``PURCHASED`` event_type — the row insert IS the creation record.
  * Make ``currency_code`` nullable; drop its hardcoded ``DEFAULT 'USD'`` so
    families with non-USD defaults are not silently misclassified.
  * Add CHECK that ``currency_code`` is required iff ``purchase_price`` is set.
  * Replace ``current_inventory`` view with a trivial filter on remaining > 0.
  * Add partial index supporting that hot path.
  * Introduce ``inventory_events_archive`` table for long-tail history.
"""
from __future__ import annotations

from alembic import op

revision = "inventory_0004"
down_revision = "inventory_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ----------------------------------------------------------------
        -- 1. food_items.origin (NOT NULL after backfill)
        ----------------------------------------------------------------
        ALTER TABLE inventory.food_items
            ADD COLUMN origin TEXT;

        -- Existing rows were created via the old add_items path, which only
        -- emitted PURCHASED. There is no historical PREPARED data because the
        -- recipe-management saga was never implemented end-to-end yet.
        -- Backfill every existing row as PURCHASED.
        UPDATE inventory.food_items SET origin = 'PURCHASED' WHERE origin IS NULL;

        ALTER TABLE inventory.food_items
            ALTER COLUMN origin SET NOT NULL,
            ADD CONSTRAINT food_items_origin_check
                CHECK (origin IN ('PURCHASED', 'PREPARED', 'MANUAL'));

        ----------------------------------------------------------------
        -- 2. food_items.remaining_quantity (NOT NULL after backfill)
        ----------------------------------------------------------------
        ALTER TABLE inventory.food_items
            ADD COLUMN remaining_quantity FLOAT;

        UPDATE inventory.food_items fi
        SET remaining_quantity = GREATEST(
            fi.initial_quantity - COALESCE((
                SELECT SUM(ie.quantity_affected)
                FROM inventory.inventory_events ie
                WHERE ie.food_item_id = fi.id
                  AND ie.event_type IN ('CONSUMED', 'COOKED_INTO', 'DISPOSED')
            ), 0),
            0
        );

        ALTER TABLE inventory.food_items
            ALTER COLUMN remaining_quantity SET NOT NULL,
            ADD CONSTRAINT food_items_remaining_nonneg
                CHECK (remaining_quantity >= 0),
            ADD CONSTRAINT food_items_remaining_le_initial
                CHECK (remaining_quantity <= initial_quantity);

        ----------------------------------------------------------------
        -- 3. Drop PURCHASED rows from event log + tighten CHECK
        ----------------------------------------------------------------
        DELETE FROM inventory.inventory_events WHERE event_type = 'PURCHASED';

        ALTER TABLE inventory.inventory_events
            DROP CONSTRAINT inventory_events_event_type_check;
        ALTER TABLE inventory.inventory_events
            ADD CONSTRAINT inventory_events_event_type_check
                CHECK (event_type IN ('CONSUMED', 'COOKED_INTO', 'DISPOSED', 'OTHER'));

        ----------------------------------------------------------------
        -- 4. currency_code: nullable + drop hardcoded default
        ----------------------------------------------------------------
        ALTER TABLE inventory.food_items
            ALTER COLUMN currency_code DROP NOT NULL,
            ALTER COLUMN currency_code DROP DEFAULT,
            ADD CONSTRAINT food_items_currency_required_with_price
                CHECK (purchase_price IS NULL OR currency_code IS NOT NULL);

        ----------------------------------------------------------------
        -- 5. Replace current_inventory view (trivial filter, no JOIN)
        ----------------------------------------------------------------
        DROP VIEW IF EXISTS inventory.current_inventory;
        CREATE VIEW inventory.current_inventory AS
        SELECT
            id AS food_item_id,
            family_id,
            food_type_id,
            remaining_quantity,
            unit,
            acquired_date,
            origin
        FROM inventory.food_items
        WHERE remaining_quantity > 0;
        GRANT SELECT ON inventory.current_inventory TO app_user;

        ----------------------------------------------------------------
        -- 6. Hot-path partial index for active items
        ----------------------------------------------------------------
        CREATE INDEX idx_food_items_active
            ON inventory.food_items (family_id, food_type_id)
            WHERE remaining_quantity > 0;

        ----------------------------------------------------------------
        -- 7. Archive table for events whose food_item is fully depleted
        ----------------------------------------------------------------
        CREATE TABLE inventory.inventory_events_archive
            (LIKE inventory.inventory_events INCLUDING ALL);

        ALTER TABLE inventory.inventory_events_archive ENABLE ROW LEVEL SECURITY;
        CREATE POLICY inventory_events_archive_access
            ON inventory.inventory_events_archive
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        GRANT SELECT, INSERT, UPDATE, DELETE
            ON inventory.inventory_events_archive TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS inventory.inventory_events_archive CASCADE;

        DROP INDEX IF EXISTS inventory.idx_food_items_active;

        DROP VIEW IF EXISTS inventory.current_inventory;
        CREATE VIEW inventory.current_inventory AS
        SELECT
            fi.id AS food_item_id,
            fi.family_id,
            fi.food_type_id,
            fi.initial_quantity - COALESCE(SUM(ie.quantity_affected), 0) AS remaining_quantity,
            fi.unit,
            COALESCE(MAX(ie.occurred_at), fi.created_at) AS last_updated
        FROM inventory.food_items fi
        LEFT JOIN inventory.inventory_events ie
          ON fi.id = ie.food_item_id
         AND ie.event_type IN ('CONSUMED', 'COOKED_INTO', 'DISPOSED')
        GROUP BY fi.id, fi.family_id, fi.food_type_id, fi.initial_quantity, fi.unit, fi.created_at;
        GRANT SELECT ON inventory.current_inventory TO app_user;

        -- Restore currency_code as NOT NULL DEFAULT 'USD'
        UPDATE inventory.food_items SET currency_code = 'USD' WHERE currency_code IS NULL;
        ALTER TABLE inventory.food_items
            DROP CONSTRAINT IF EXISTS food_items_currency_required_with_price,
            ALTER COLUMN currency_code SET DEFAULT 'USD',
            ALTER COLUMN currency_code SET NOT NULL;

        -- Restore PURCHASED in event_type CHECK
        ALTER TABLE inventory.inventory_events
            DROP CONSTRAINT inventory_events_event_type_check;
        ALTER TABLE inventory.inventory_events
            ADD CONSTRAINT inventory_events_event_type_check
                CHECK (event_type IN ('PURCHASED', 'CONSUMED', 'COOKED_INTO', 'DISPOSED', 'OTHER'));

        -- Drop denormalized columns. (We do NOT recreate the PURCHASED rows
        -- in inventory_events on downgrade — they were dropped as redundant.)
        ALTER TABLE inventory.food_items
            DROP CONSTRAINT IF EXISTS food_items_remaining_le_initial,
            DROP CONSTRAINT IF EXISTS food_items_remaining_nonneg,
            DROP COLUMN IF EXISTS remaining_quantity;

        ALTER TABLE inventory.food_items
            DROP CONSTRAINT IF EXISTS food_items_origin_check,
            DROP COLUMN IF EXISTS origin;
        """
    )
