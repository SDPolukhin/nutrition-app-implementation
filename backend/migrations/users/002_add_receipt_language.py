"""users: add receipt_language

Revision ID: users_0002
Revises: users_0001
Create Date: 2026-04-26

Adds a per-user OCR language preference used by the Receipt Parsing
component. Defaults to 'eng'; existing rows are filled in via the column
default. See components/user/component.md (Receipt OCR Language Preference).
"""
from __future__ import annotations

from alembic import op

revision = "users_0002"
down_revision = "users_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.users
            ADD COLUMN receipt_language VARCHAR(16) NOT NULL DEFAULT 'eng';
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.users DROP COLUMN IF EXISTS receipt_language;
        """
    )
