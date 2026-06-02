"""inventory: add food_items.currency_code

Revision ID: inventory_0002
Revises: inventory_0001
Create Date: 2026-04-26

Adds a per-item currency snapshot to inventory.food_items so that
historical purchases retain the currency they were recorded in even if
the family default changes later. Defaults to 'USD' so existing rows are
backfilled. See components/inventory/component.md (Currency Handling).
"""
from __future__ import annotations

from alembic import op

revision = "inventory_0002"
down_revision = "inventory_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE inventory.food_items
            ADD COLUMN currency_code CHAR(3) NOT NULL DEFAULT 'USD';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE inventory.food_items DROP COLUMN IF EXISTS currency_code;
        """
    )
