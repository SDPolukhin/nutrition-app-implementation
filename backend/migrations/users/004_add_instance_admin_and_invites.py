"""users: add is_instance_admin and invites table

Revision ID: users_0004
Revises: users_0003
Create Date: 2026-04-27

Adds the instance-administrator flag and the registration-invite table
described in components/user/component.md (Instance Administration).
The `is_instance_admin` column is orthogonal to per-family roles and
gates operator-only HTTP endpoints; the `invites` table backs the
`REGISTRATION_MODE=invite` flow.
"""
from __future__ import annotations

from alembic import op

revision = "users_0004"
down_revision = "users_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE users.users
            ADD COLUMN is_instance_admin BOOLEAN NOT NULL DEFAULT false;

        -- Registration invitations issued by instance admins when
        -- REGISTRATION_MODE=invite. Only the SHA-256 hash of the cleartext
        -- token is stored; the cleartext is shown to the issuer exactly once.
        -- Consumed rows are retained as audit records.
        CREATE TABLE users.invites (
            id          UUID PRIMARY KEY,
            token_hash  VARCHAR(64) NOT NULL UNIQUE,
            created_by  UUID NOT NULL REFERENCES users.users(id),
            bound_email VARCHAR(255),
            expires_at  TIMESTAMPTZ,
            consumed_at TIMESTAMPTZ,
            consumed_by UUID REFERENCES users.users(id),
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_invites_created_by ON users.invites(created_by);
        CREATE INDEX idx_invites_unconsumed ON users.invites(consumed_at)
            WHERE consumed_at IS NULL;

        -- No RLS on invites: this is an instance-wide resource. Read/write
        -- access is gated at the application layer by is_instance_admin;
        -- the registration flow looks up rows by token_hash and does not
        -- carry a user-scoped policy. See components/user/schema.md.
        GRANT SELECT, INSERT, UPDATE, DELETE ON users.invites TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS users.invites CASCADE;
        ALTER TABLE users.users DROP COLUMN IF EXISTS is_instance_admin;
        """
    )
