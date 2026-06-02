"""users: allow self-row reads on family_members for auth bootstrap

Revision ID: users_0005
Revises: users_0004
Create Date: 2026-05-01

The original ``family_members_access`` policy gated all access on
``family_id = ANY(app.user_family_ids)``. That is correct steady-state,
but creates a chicken-and-egg at login and inside the auth middleware:
both need to read the caller's own membership rows in order to discover
which families they belong to and only then populate ``user_family_ids``.

Adding a ``user_id = app.current_user_id`` branch lets a caller see
their own membership rows once ``current_user_id`` has been seeded from
the User row (login) or the JWT (middleware), without exposing other
families' rosters.
"""
from __future__ import annotations

from alembic import op

revision = "users_0005"
down_revision = "users_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DROP POLICY family_members_access ON users.family_members;
        CREATE POLICY family_members_access ON users.family_members
            FOR ALL TO app_user
            USING (
                user_id = current_setting('app.current_user_id', true)::UUID
                OR family_id = ANY (current_setting('app.user_family_ids', true)::UUID[])
            )
            WITH CHECK (
                user_id = current_setting('app.current_user_id', true)::UUID
                OR family_id = ANY (current_setting('app.user_family_ids', true)::UUID[])
            );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP POLICY family_members_access ON users.family_members;
        CREATE POLICY family_members_access ON users.family_members
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));
        """
    )
