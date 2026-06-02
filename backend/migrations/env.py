"""Multi-schema Alembic environment.

Each domain component owns a schema and keeps its migrations under
``migrations/<schema>/``. All migrations share a single Alembic version
table per schema (``alembic_version`` in each schema), so one component's
migrations do not block or conflict with another's.

Run migrations via::

    alembic -n <schema> upgrade head

where ``<schema>`` matches the section headers in ``alembic.ini`` (extended
below by this env for each schema). The default invocation (``alembic
upgrade head`` with no ``-n``) runs all schemas in dependency order.
"""

from __future__ import annotations

import logging
import os
from logging.config import fileConfig

from alembic import context
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import engine_from_config, pool, text

from app.config import get_settings
from app.database import Base

# Import all component models so Base.metadata is populated for autogenerate.
# Keep this import list in sync with new components as they are added.
from app.components.user import models as _user_models  # noqa: F401
from app.components.food_database import models as _food_db_models  # noqa: F401
from app.components.inventory import models as _inventory_models  # noqa: F401
from app.components.categorization import models as _categorization_models  # noqa: F401
from app.components.nutrition import models as _nutrition_models  # noqa: F401
from app.components.recipe_management import models as _recipes_models  # noqa: F401
from app.components.recommendation import models as _recommendations_models  # noqa: F401

logger = logging.getLogger("alembic.env")

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


SCHEMAS_IN_ORDER = [
    "users",
    "food_db",
    "categories",
    "inventory",
    "nutrition",
    "recipes",
    "recommendations",
]


def _resolve_url() -> str:
    settings = get_settings()
    admin_url = settings.database_admin_url or os.environ.get("DATABASE_ADMIN_URL")
    return admin_url or settings.database_url


def _schema_for_name(name: str) -> str:
    # The -n option on the CLI selects a schema; default to running all in order.
    return name


def _include_name_factory(schema: str):
    def include_name(name: str | None, type_: str, parent_names: dict) -> bool:
        if type_ == "schema":
            return name == schema
        if type_ == "table":
            return parent_names.get("schema_name") == schema
        return True

    return include_name


def _schema_script_directory(schema: str) -> ScriptDirectory:
    """Build a ScriptDirectory scoped to a single schema's migrations dir.

    The global alembic.ini deliberately does NOT set version_locations —
    pointing it at all seven schema dirs would surface seven independent
    heads as a single multi-head conflict. Instead each schema gets its
    own ScriptDirectory, and we wire it into the migration run via the
    ``fn=`` override on ``context.configure`` below.
    """
    version_location = os.path.join(os.path.dirname(__file__), schema)
    schema_config = Config()
    schema_config.set_main_option("script_location", os.path.dirname(__file__))
    schema_config.set_main_option("version_locations", version_location)
    return ScriptDirectory.from_config(schema_config)


def _run_schema(schema: str, url: str) -> None:
    schema_script = _schema_script_directory(schema)
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = url
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
        # Keep "public" on the search path so extension objects installed
        # there (pg_trgm's gin_trgm_ops, btree_gin, etc.) resolve from
        # within per-schema migrations.
        connection.execute(text(f'SET search_path TO "{schema}", public'))
        connection.commit()

        def _do_upgrade(rev, _ctx):
            return schema_script._upgrade_revs("head", rev)

        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_schemas=True,
            include_name=_include_name_factory(schema),
            version_table="alembic_version",
            version_table_schema=schema,
            fn=_do_upgrade,
        )
        with context.begin_transaction():
            context.run_migrations()


def run_migrations_offline() -> None:
    url = _resolve_url()
    selected = context.get_x_argument(as_dictionary=True).get("schema")
    schemas = [selected] if selected else SCHEMAS_IN_ORDER
    for schema in schemas:
        logger.info("Running offline migrations for schema %s", schema)
        _run_schema(schema, url)


def run_migrations_online() -> None:
    url = _resolve_url()
    selected = context.get_x_argument(as_dictionary=True).get("schema")
    schemas = [selected] if selected else SCHEMAS_IN_ORDER
    for schema in schemas:
        logger.info("Running migrations for schema %s", schema)
        _run_schema(schema, url)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
