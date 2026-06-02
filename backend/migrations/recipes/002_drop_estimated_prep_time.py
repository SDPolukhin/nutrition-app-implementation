"""recipes: drop estimated_prep_time_minutes from recipe_templates

Revision ID: recipes_0002
Revises: recipes_0001
Create Date: 2026-04-28

The recommendation engine no longer accepts max_prep_time as a filter, and
no other component reads estimated_prep_time_minutes. Per the spec, the
column is removed entirely rather than left as orphan data.
"""
from __future__ import annotations

from alembic import op

revision = "recipes_0002"
down_revision = "recipes_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE recipes.recipe_templates
            DROP COLUMN IF EXISTS estimated_prep_time_minutes;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE recipes.recipe_templates
            ADD COLUMN estimated_prep_time_minutes INT;
        """
    )
