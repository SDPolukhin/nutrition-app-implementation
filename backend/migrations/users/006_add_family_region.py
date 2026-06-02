"""users: add families.region_code

Revision ID: users_0006
Revises: users_0005
Create Date: 2026-05-18

Adds an optional ISO 3166-2 subdivision code per family. Used by the
Food Database PriceService to select sub-national government price
series; NULL falls back to the country-wide series for the family's
currency. See components/user/schema.md.
"""
from __future__ import annotations

from alembic import op

revision = "users_0006"
down_revision = "users_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.families
            ADD COLUMN region_code TEXT;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.families DROP COLUMN IF EXISTS region_code;
        """
    )
