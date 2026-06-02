"""recommendations: per-user ridge preference regression

Revision ID: recommendations_0002
Revises: recommendations_0001
Create Date: 2026-05-19

Adds a per-user table that stores the weights of a closed-form ridge
regression mapping food-name embeddings → Bradley-Terry mu. Fitted
immediately after the BT MM stage in ``RecommendationService._fit_model``
once the user has at least ``ridge_min_training_items`` distinct food
types in their comparison history. Used to score novel foods that the
user has never been pairwise-compared on. See
components/recommendation/component.md (Novelty Generalisation).

Also extends ``model_metadata`` with the regression-fit bookkeeping
columns so the schedule of BT vs ridge fits is observable per user.
"""
from __future__ import annotations

from alembic import op

revision = "recommendations_0002"
down_revision = "recommendations_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE recommendations.preference_regression (
            user_id            UUID PRIMARY KEY REFERENCES users.users(id),
            weights            DOUBLE PRECISION[] NOT NULL,
            feature_dim        INT NOT NULL CHECK (feature_dim > 0),
            ridge_lambda       DOUBLE PRECISION NOT NULL CHECK (ridge_lambda >= 0),
            n_training_items   INT NOT NULL CHECK (n_training_items >= 0),
            r2_in_sample       DOUBLE PRECISION,
            model_name         TEXT NOT NULL,
            last_fit_timestamp TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        ALTER TABLE recommendations.model_metadata
            ADD COLUMN regression_last_fit_timestamp TIMESTAMPTZ,
            ADD COLUMN regression_n_items INT;

        ALTER TABLE recommendations.preference_regression ENABLE ROW LEVEL SECURITY;
        CREATE POLICY preference_regression_access ON recommendations.preference_regression
            FOR ALL TO app_user
            USING (user_id = current_setting('app.current_user_id', true)::UUID)
            WITH CHECK (user_id = current_setting('app.current_user_id', true)::UUID);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS recommendations.preference_regression CASCADE;
        ALTER TABLE recommendations.model_metadata
            DROP COLUMN IF EXISTS regression_last_fit_timestamp,
            DROP COLUMN IF EXISTS regression_n_items;
        """
    )
