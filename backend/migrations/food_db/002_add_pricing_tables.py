"""food_db: pricing tables

Revision ID: food_db_0002
Revises: food_db_0001
Create Date: 2026-05-18

Adds three tables that back the PriceService:

- food_prices: per-food_type observations (receipts denormalised from
  inventory PURCHASED events; Open Prices fetched lazily on barcode
  lookup). Government sources may be materialised here later; the
  source CHECK already lists them.
- external_category_prices: raw government observations keyed to the
  source's native taxonomy. Populated by scheduled refresh scripts.
- food_type_external_category: cached resolution from a food_type to
  the closest external taxonomy code per source. NULL external_code
  records a negative match (similarity below threshold), preventing
  the resolver from re-running on every request.

See components/food-database/schema.md and component.md for the full
selection rules and resolution flow.
"""
from __future__ import annotations

from alembic import op

revision = "food_db_0002"
down_revision = "food_db_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE food_db.food_prices (
            id              UUID PRIMARY KEY,
            food_type_id    UUID NOT NULL
                              REFERENCES food_db.food_types(id) ON DELETE CASCADE,
            source          TEXT NOT NULL CHECK (source IN (
                              'receipt', 'open_prices',
                              'usda_fmap', 'eurostat_hicp', 'rosstat'
                            )),
            family_id       UUID REFERENCES users.families(id) ON DELETE CASCADE,
            currency_code   CHAR(3) NOT NULL,
            region_code     TEXT,
            price_per_100g  FLOAT NOT NULL CHECK (price_per_100g >= 0),
            observed_at     TIMESTAMPTZ NOT NULL,
            fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            external_ref    TEXT,
            CHECK (
                (source = 'receipt' AND family_id IS NOT NULL) OR
                (source <> 'receipt' AND family_id IS NULL)
            ),
            UNIQUE (food_type_id, source, family_id, currency_code, region_code, observed_at)
        );

        CREATE INDEX idx_food_prices_lookup
            ON food_db.food_prices (food_type_id, currency_code, observed_at DESC);
        CREATE INDEX idx_food_prices_family
            ON food_db.food_prices (family_id) WHERE family_id IS NOT NULL;

        CREATE TABLE food_db.external_category_prices (
            id              UUID PRIMARY KEY,
            source          TEXT NOT NULL
                              CHECK (source IN ('usda_fmap', 'eurostat_hicp', 'rosstat')),
            external_code   TEXT NOT NULL,
            external_label  TEXT NOT NULL,
            currency_code   CHAR(3) NOT NULL,
            region_code     TEXT,
            price_per_100g  FLOAT NOT NULL CHECK (price_per_100g >= 0),
            observed_at     TIMESTAMPTZ NOT NULL,
            fetched_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (source, external_code, currency_code, region_code, observed_at)
        );

        CREATE INDEX idx_external_category_prices_lookup
            ON food_db.external_category_prices (
                source, external_code, currency_code, region_code, observed_at DESC
            );

        CREATE TABLE food_db.food_type_external_category (
            food_type_id     UUID NOT NULL
                               REFERENCES food_db.food_types(id) ON DELETE CASCADE,
            source           TEXT NOT NULL
                               CHECK (source IN ('usda_fmap', 'eurostat_hicp', 'rosstat')),
            external_code    TEXT,
            match_score      FLOAT NOT NULL
                               CHECK (match_score >= 0 AND match_score <= 1),
            resolution_model TEXT NOT NULL,
            resolved_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (food_type_id, source)
        );

        CREATE INDEX idx_food_type_external_category_source
            ON food_db.food_type_external_category (source, external_code);

        -- RLS: food_prices admits global rows plus rows scoped to the user's families.
        ALTER TABLE food_db.food_prices ENABLE ROW LEVEL SECURITY;
        CREATE POLICY price_access ON food_db.food_prices
            FOR ALL TO app_user
            USING (
                family_id IS NULL
                OR family_id = ANY (current_setting('app.user_family_ids', true)::UUID[])
            )
            WITH CHECK (
                family_id IS NULL
                OR family_id = ANY (current_setting('app.user_family_ids', true)::UUID[])
            );

        -- external_category_prices and food_type_external_category are globally readable.
        -- No RLS policy is required (canonical data). Mutations run under nutrition_admin
        -- via the scheduled fetchers; app_user has SELECT only on these two tables.
        REVOKE INSERT, UPDATE, DELETE ON food_db.external_category_prices FROM app_user;
        REVOKE INSERT, UPDATE, DELETE ON food_db.food_type_external_category FROM app_user;
        GRANT SELECT ON food_db.external_category_prices TO app_user;
        GRANT SELECT, INSERT, UPDATE, DELETE ON food_db.food_type_external_category TO app_user;
        -- food_type_external_category receives writes from the request path
        -- (negative-cache rows on first lookup), so app_user retains write access.
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS food_db.food_type_external_category CASCADE;
        DROP TABLE IF EXISTS food_db.external_category_prices CASCADE;
        DROP TABLE IF EXISTS food_db.food_prices CASCADE;
        """
    )
