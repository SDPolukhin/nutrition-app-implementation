"""inventory schema initial

Revision ID: inventory_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op

revision = "inventory_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE inventory.food_items (
            id                UUID PRIMARY KEY,
            family_id         UUID NOT NULL REFERENCES users.families(id),
            food_type_id      UUID NOT NULL REFERENCES food_db.food_types(id),
            acquired_date     DATE NOT NULL,
            initial_quantity  FLOAT NOT NULL CHECK (initial_quantity > 0),
            unit              TEXT NOT NULL CHECK (unit IN (
                'grams', 'cup', 'tablespoon', 'teaspoon', 'serving'
            )),
            purchase_price    FLOAT,
            receipt_line_item TEXT,
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE inventory.inventory_events (
            id                  UUID PRIMARY KEY,
            food_item_id        UUID NOT NULL REFERENCES inventory.food_items(id),
            family_id           UUID NOT NULL REFERENCES users.families(id),
            event_type          TEXT NOT NULL CHECK (event_type IN (
                'PURCHASED', 'CONSUMED', 'COOKED_INTO', 'DISPOSED', 'OTHER'
            )),
            quantity_affected   FLOAT NOT NULL CHECK (quantity_affected > 0),
            occurred_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            related_entity_id   UUID,
            related_entity_type TEXT CHECK (
                related_entity_type IN ('meal', 'food_item') OR related_entity_type IS NULL
            )
        );

        CREATE VIEW inventory.current_inventory AS
        SELECT
            fi.id AS food_item_id,
            fi.family_id,
            fi.food_type_id,
            fi.initial_quantity - COALESCE(SUM(ie.quantity_affected), 0) AS remaining_quantity,
            COALESCE(MAX(ie.occurred_at), fi.created_at) AS last_updated
        FROM inventory.food_items fi
        LEFT JOIN inventory.inventory_events ie
          ON fi.id = ie.food_item_id
         AND ie.event_type IN ('CONSUMED', 'COOKED_INTO', 'DISPOSED')
        GROUP BY fi.id, fi.family_id, fi.food_type_id, fi.initial_quantity, fi.created_at;

        CREATE INDEX idx_food_items_family ON inventory.food_items(family_id);
        CREATE INDEX idx_food_items_food_type ON inventory.food_items(food_type_id);
        CREATE INDEX idx_inventory_events_food_item ON inventory.inventory_events(food_item_id);
        CREATE INDEX idx_inventory_events_family ON inventory.inventory_events(family_id);
        CREATE INDEX idx_inventory_events_type ON inventory.inventory_events(event_type);
        CREATE INDEX idx_inventory_events_occurred_at ON inventory.inventory_events(occurred_at);

        ALTER TABLE inventory.food_items ENABLE ROW LEVEL SECURITY;
        ALTER TABLE inventory.inventory_events ENABLE ROW LEVEL SECURITY;

        CREATE POLICY food_items_access ON inventory.food_items
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        CREATE POLICY inventory_events_access ON inventory.inventory_events
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        GRANT USAGE ON SCHEMA inventory TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA inventory TO app_user;
        GRANT SELECT ON ALL SEQUENCES IN SCHEMA inventory TO app_user;
        GRANT SELECT ON inventory.current_inventory TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA inventory
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP VIEW IF EXISTS inventory.current_inventory;
        DROP TABLE IF EXISTS inventory.inventory_events CASCADE;
        DROP TABLE IF EXISTS inventory.food_items CASCADE;
        """
    )
