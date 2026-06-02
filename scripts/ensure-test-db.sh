#!/bin/bash
# Idempotently provision the integration-test database inside the running
# dev postgres container. Roles (`app_user`, `nutrition_admin`) are
# cluster-scoped — created by scripts/init-db.sh on the dev DB's first
# start — so they apply here too. We only need the database itself plus
# the extensions Alembic migrations expect.
set -euo pipefail

readonly COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
readonly DB_NAME="nutrition_test_db"

run_psql_super() {
    docker compose -f "$COMPOSE_FILE" exec -T postgres \
        psql -v ON_ERROR_STOP=1 -U app -d postgres "$@"
}

run_psql_target() {
    docker compose -f "$COMPOSE_FILE" exec -T postgres \
        psql -v ON_ERROR_STOP=1 -U app -d "$DB_NAME" "$@"
}

# CREATE DATABASE is not transactional, so the idempotent guard is
# "skip if it exists" — not "CREATE IF NOT EXISTS".
exists=$(run_psql_super -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'")
if [[ "$exists" != "1" ]]; then
    run_psql_super -c "CREATE DATABASE $DB_NAME OWNER nutrition_admin"
fi

# Grant CONNECT for the RLS-scoped role. Re-granting is a no-op.
run_psql_super -c "GRANT CONNECT ON DATABASE $DB_NAME TO app_user"
run_psql_super -c "GRANT CONNECT ON DATABASE $DB_NAME TO nutrition_admin"

# Extensions used across schemas; same set init-db.sh installs on the
# dev DB. `IF NOT EXISTS` makes this safe to re-run.
run_psql_target <<-'SQL'
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    CREATE EXTENSION IF NOT EXISTS btree_gin;
    CREATE EXTENSION IF NOT EXISTS vector;
SQL
