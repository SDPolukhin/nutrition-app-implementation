"""recommendations schema initial

Revision ID: recommendations_0001
Revises:
Create Date: 2026-04-24

"""
from __future__ import annotations

from alembic import op

revision = "recommendations_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE recommendations.preference_comparisons (
            id              UUID PRIMARY KEY,
            user_id         UUID NOT NULL REFERENCES users.users(id),
            food_a_id       UUID NOT NULL,
            food_a_type     TEXT NOT NULL CHECK (food_a_type IN ('food_type', 'recipe')),
            food_b_id       UUID NOT NULL,
            food_b_type     TEXT NOT NULL CHECK (food_b_type IN ('food_type', 'recipe')),
            chosen_food_id  UUID NOT NULL,
            occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (chosen_food_id IN (food_a_id, food_b_id))
        );

        CREATE TABLE recommendations.bradley_terry_parameters (
            user_id      UUID NOT NULL REFERENCES users.users(id),
            item_id      UUID NOT NULL,
            item_type    TEXT NOT NULL CHECK (item_type IN ('food_type', 'recipe')),
            mu           FLOAT NOT NULL,
            last_updated TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, item_id, item_type)
        );

        CREATE TABLE recommendations.model_metadata (
            user_id                   UUID PRIMARY KEY REFERENCES users.users(id),
            total_comparisons         INT NOT NULL DEFAULT 0 CHECK (total_comparisons >= 0),
            last_fit_timestamp        TIMESTAMPTZ,
            last_fit_comparison_count INT NOT NULL DEFAULT 0 CHECK (last_fit_comparison_count >= 0),
            convergence_iterations    INT
        );

        CREATE TABLE recommendations.recommendation_history (
            id               UUID PRIMARY KEY,
            user_id          UUID NOT NULL REFERENCES users.users(id),
            meal_type        TEXT NOT NULL CHECK (meal_type IN (
                'breakfast', 'lunch', 'dinner', 'snack'
            )),
            recommended_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
            recommended_meal JSONB NOT NULL,
            was_accepted     BOOLEAN
        );

        CREATE INDEX idx_preference_comparisons_user
            ON recommendations.preference_comparisons(user_id);
        CREATE INDEX idx_preference_comparisons_food_a
            ON recommendations.preference_comparisons(food_a_id, food_a_type);
        CREATE INDEX idx_preference_comparisons_food_b
            ON recommendations.preference_comparisons(food_b_id, food_b_type);
        CREATE INDEX idx_bradley_terry_user
            ON recommendations.bradley_terry_parameters(user_id);
        CREATE INDEX idx_bradley_terry_item
            ON recommendations.bradley_terry_parameters(item_id, item_type);
        CREATE INDEX idx_recommendation_history_user
            ON recommendations.recommendation_history(user_id);
        CREATE INDEX idx_recommendation_history_recommended_at
            ON recommendations.recommendation_history(recommended_at);

        ALTER TABLE recommendations.preference_comparisons ENABLE ROW LEVEL SECURITY;
        ALTER TABLE recommendations.bradley_terry_parameters ENABLE ROW LEVEL SECURITY;
        ALTER TABLE recommendations.model_metadata ENABLE ROW LEVEL SECURITY;
        ALTER TABLE recommendations.recommendation_history ENABLE ROW LEVEL SECURITY;

        CREATE POLICY preference_comparisons_access ON recommendations.preference_comparisons
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);

        CREATE POLICY bradley_terry_parameters_access ON recommendations.bradley_terry_parameters
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);

        CREATE POLICY model_metadata_access ON recommendations.model_metadata
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);

        CREATE POLICY recommendation_history_access ON recommendations.recommendation_history
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);

        GRANT USAGE ON SCHEMA recommendations TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA recommendations TO app_user;
        ALTER DEFAULT PRIVILEGES IN SCHEMA recommendations
            GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS recommendations.recommendation_history CASCADE;
        DROP TABLE IF EXISTS recommendations.model_metadata CASCADE;
        DROP TABLE IF EXISTS recommendations.bradley_terry_parameters CASCADE;
        DROP TABLE IF EXISTS recommendations.preference_comparisons CASCADE;
        """
    )
