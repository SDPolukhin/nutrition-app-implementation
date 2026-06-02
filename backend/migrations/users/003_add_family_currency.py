"""users: add families.currency_code

Revision ID: users_0003
Revises: users_0002
Create Date: 2026-04-26

Adds a per-family preferred currency. Defaults to 'USD' so existing
families are unaffected. See components/user/component.md
(Family Currency Preference).
"""
from __future__ import annotations

from alembic import op

revision = "users_0003"
down_revision = "users_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.families
            ADD COLUMN currency_code CHAR(3) NOT NULL DEFAULT 'USD';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.families DROP COLUMN IF EXISTS currency_code;
        """
    )
