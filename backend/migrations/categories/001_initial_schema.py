"""categories schema initial

Revision ID: categories_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op

from app.config import get_settings

revision = "categories_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    dim = get_settings().embedding_dimension
    op.execute(
        f"""
        CREATE TABLE categories.categories (
            id                 UUID PRIMARY KEY,
            family_id          UUID NOT NULL REFERENCES users.families(id),
            name               TEXT NOT NULL,
            parent_category_id UUID REFERENCES categories.categories(id) ON DELETE CASCADE,
            created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (family_id, parent_category_id, name)
        );

        CREATE TABLE categories.food_category_assignments (
            food_type_id UUID NOT NULL REFERENCES food_db.food_types(id),
            family_id    UUID NOT NULL REFERENCES users.families(id),
            category_id  UUID NOT NULL REFERENCES categories.categories(id) ON DELETE CASCADE,
            assigned_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (food_type_id, family_id)
        );

        CREATE TABLE categories.category_embeddings (
            category_id UUID NOT NULL REFERENCES categories.categories(id) ON DELETE CASCADE PRIMARY KEY,
            embedding   VECTOR({dim}) NOT NULL,
            model_name  TEXT NOT NULL DEFAULT 'all-MiniLM-L6-v2',
            updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE INDEX idx_categories_family_id ON categories.categories(family_id);
        CREATE INDEX idx_categories_parent ON categories.categories(parent_category_id);
        CREATE INDEX idx_food_category_assignments_category
            ON categories.food_category_assignments(category_id);
        CREATE INDEX idx_category_embeddings_vector
            ON categories.category_embeddings USING ivfflat (embedding vector_cosine_ops);

        ALTER TABLE categories.categories ENABLE ROW LEVEL SECURITY;
        ALTER TABLE categories.food_category_assignments ENABLE ROW LEVEL SECURITY;

        CREATE POLICY categories_access ON categories.categories
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        CREATE POLICY food_category_assignments_access ON categories.food_category_assignments
            FOR ALL TO app_user
            USING (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]))
            WITH CHECK (family_id = ANY (current_setting('app.user_family_ids', true)::UUID[]));

        GRANT USAGE ON SCHEMA categories TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA categories TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA categories
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS categories.category_embeddings CASCADE;
        DROP TABLE IF EXISTS categories.food_category_assignments CASCADE;
        DROP TABLE IF EXISTS categories.categories CASCADE;
        """
    )
