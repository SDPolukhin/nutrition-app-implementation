"""users schema initial

Revision ID: users_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "users_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE users.families (
            id          UUID PRIMARY KEY,
            name        VARCHAR(100) NOT NULL,
            is_personal BOOLEAN NOT NULL DEFAULT false,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE users.users (
            id                UUID PRIMARY KEY,
            email             VARCHAR(255) NOT NULL UNIQUE,
            password_hash     VARCHAR(72) NOT NULL,
            name              VARCHAR(100) NOT NULL,
            default_family_id UUID REFERENCES users.families(id),
            created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE users.family_members (
            family_id  UUID NOT NULL REFERENCES users.families(id) ON DELETE CASCADE,
            user_id    UUID NOT NULL REFERENCES users.users(id) ON DELETE CASCADE,
            role       TEXT NOT NULL CHECK (role IN ('admin', 'member')),
            joined_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (family_id, user_id)
        );

        CREATE TABLE users.refresh_tokens (
            id         UUID PRIMARY KEY,
            user_id    UUID NOT NULL REFERENCES users.users(id) ON DELETE CASCADE,
            token_hash VARCHAR(64) NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_family_members_user ON users.family_members(user_id);
        CREATE INDEX idx_refresh_tokens_user ON users.refresh_tokens(user_id);
        CREATE INDEX idx_refresh_tokens_expires ON users.refresh_tokens(expires_at);

        -- Row-Level Security: family-owned pattern on families and family_members.
        -- users and refresh_tokens rely on application-layer checks.
        ALTER TABLE users.families ENABLE ROW LEVEL SECURITY;
        ALTER TABLE users.family_members ENABLE ROW LEVEL SECURITY;

        CREATE POLICY families_access ON users.families
            FOR ALL TO app_user
            USING (id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        CREATE POLICY family_members_access ON users.family_members
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        GRANT USAGE ON SCHEMA users TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA users TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA users
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS users.refresh_tokens CASCADE;
        DROP TABLE IF EXISTS users.family_members CASCADE;
        DROP TABLE IF EXISTS users.users CASCADE;
        DROP TABLE IF EXISTS users.families CASCADE;
        """
    )
