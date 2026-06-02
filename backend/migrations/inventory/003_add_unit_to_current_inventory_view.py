"""inventory: include unit in current_inventory view

Revision ID: inventory_0003
Revises: inventory_0002
Create Date: 2026-04-27

The original view dropped FoodItem.unit, leaving downstream consumers
(e.g. the frontend inventory list) unable to render quantities with their
units. Recreate the view with `fi.unit` projected through; the service
layer now also returns this field on its ad-hoc queries.
"""
from __future__ import annotations

from alembic import op

revision = "inventory_0003"
down_revision = "inventory_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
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
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP VIEW IF EXISTS inventory.current_inventory;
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
        GRANT SELECT ON inventory.current_inventory TO app_user;
        """
    )
