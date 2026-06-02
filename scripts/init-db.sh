#!/bin/bash
# Bootstrap script executed by the postgres image on first start.
# Creates the admin and app roles, the extensions needed by RLS-enabled
# migrations, and the grants Alembic relies on. Schemas themselves are
# created by Alembic.
#
# Role passwords are intentionally hard-coded to the dev default —
# this stack is a development prototype, not a production deployment.
set -euo pipefail

readonly DEV_PASSWORD="password"

psql -v ON_ERROR_STOP=1 \
     --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v role_password="$DEV_PASSWORD" <<-'EOSQL'
    CREATE ROLE nutrition_admin WITH LOGIN PASSWORD :'role_password' SUPERUSER;
    CREATE ROLE app_user        WITH LOGIN PASSWORD :'role_password';

    GRANT CONNECT ON DATABASE nutrition_db TO app_user;
    GRANT CONNECT ON DATABASE nutrition_db TO nutrition_admin;

    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    CREATE EXTENSION IF NOT EXISTS btree_gin;
    CREATE EXTENSION IF NOT EXISTS vector;  -- pgvector ships its extension as `vector`
EOSQL
