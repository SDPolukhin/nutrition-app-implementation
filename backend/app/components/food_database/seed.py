"""Bundled global-catalog loader.

Reads the curated ``seed_data/global_foods.json`` file and upserts every
entry into ``food_db.food_types`` (and its standard servings into
``food_db.standard_servings``). Called from the Alembic data migration
``food_db_0004_seed_catalog`` so every fresh deployment ships with the
default set of generic, unbranded foods needed by the farmers'-market
shopping case (see ``components/food-database/component.md``).

Idempotent — the upsert is keyed by the partial unique index
``(external_id) WHERE source = 'seed'``, so re-running the migration is a
no-op when the JSON is unchanged and refreshes macros / translations in
place when it has been bumped. Family-scoped forks of seed foods are
untouched (the upsert only matches ``created_by_family_id IS NULL``).

Embeddings are *not* generated here. ``food_db.food_type_embeddings`` is
populated lazily by the Recommendation component on first use, matching
the established pattern documented in ``schema.md``. Materialising
embeddings at migration time would drag sentence-transformers (and
indirectly torch) into the Alembic runtime — unwanted for an operator
running ``alembic upgrade head``.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.database import _session_factory
from app.shared.uuid7 import uuid7

logger = logging.getLogger(__name__)

_CATALOG_PATH = Path(__file__).parent / "seed_data" / "global_foods.json"


def load_global_foods(connection: Connection, *, catalog_path: Path | None = None) -> int:
    """Upsert every entry from the bundled catalog. Returns the row count.

    ``connection`` must be a SQLAlchemy ``Connection`` bound to a
    transaction that the caller commits. In the Alembic context this is
    ``op.get_bind()`` and Alembic owns the transaction; nothing further
    is needed.
    """
    path = catalog_path or _CATALOG_PATH
    payload = _read_catalog(path)
    count = 0
    for entry in payload["entries"]:
        food_type_id = _upsert_food_type(connection, entry)
        _replace_servings(connection, food_type_id, entry.get("servings") or [])
        count += 1
    logger.info("Loaded %d seed foods from %s", count, path)
    return count


def reseed_at_startup() -> None:
    """Re-run the seed loader against the live application database.

    Invoked from the FastAPI lifespan so JSON bumps land on next app
    restart without needing a per-release migration. Idempotent — same
    upsert keyed by the partial unique index used by the migration.

    Failures are logged and swallowed: an instance booted against a
    database whose migrations haven't caught up (no ``name_translations``
    column yet) should still come up healthy so the operator can run
    ``alembic upgrade head`` to catch up.
    """
    session_factory = _session_factory()
    session = session_factory()
    try:
        load_global_foods(session.connection())
        session.commit()
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        logger.warning("Seed catalog reload skipped: %s", exc)
    finally:
        session.close()


def _read_catalog(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    if "entries" not in data or not isinstance(data["entries"], list):
        raise ValueError(f"{path}: malformed catalog — missing 'entries' list")
    return data


_UPSERT_SQL = text(
    """
    INSERT INTO food_db.food_types (
        id, name, name_translations,
        protein_per_100g, carbs_per_100g, fat_per_100g, calories_per_100g,
        source, external_id, barcode, created_by_family_id
    )
    VALUES (
        :id, :name, CAST(:name_translations AS JSONB),
        :protein, :carbs, :fat, :calories,
        'seed', :external_id, NULL, NULL
    )
    ON CONFLICT (external_id) WHERE source = 'seed' DO UPDATE SET
        name              = EXCLUDED.name,
        name_translations = EXCLUDED.name_translations,
        protein_per_100g  = EXCLUDED.protein_per_100g,
        carbs_per_100g    = EXCLUDED.carbs_per_100g,
        fat_per_100g      = EXCLUDED.fat_per_100g,
        calories_per_100g = EXCLUDED.calories_per_100g
    RETURNING id
    """
)


def _upsert_food_type(connection: Connection, entry: dict[str, Any]) -> str:
    new_id = str(uuid7())
    translations = json.dumps(
        {"en": entry["name_en"], "ru": entry["name_ru"]}, ensure_ascii=False
    )
    result = connection.execute(
        _UPSERT_SQL,
        {
            "id": new_id,
            "name": entry["name_en"],
            "name_translations": translations,
            "protein": entry["protein_per_100g"],
            "carbs": entry["carbs_per_100g"],
            "fat": entry["fat_per_100g"],
            "calories": entry["calories_per_100g"],
            "external_id": entry["external_id"],
        },
    )
    row = result.first()
    if row is None:
        raise RuntimeError(
            f"Seed upsert for external_id={entry['external_id']} returned no id"
        )
    return str(row[0])


_DELETE_SERVINGS_SQL = text(
    """
    DELETE FROM food_db.standard_servings
    WHERE food_type_id = :food_type_id AND source = 'seed'
    """
)

_INSERT_SERVING_SQL = text(
    """
    INSERT INTO food_db.standard_servings (
        id, food_type_id, label, grams, is_default, source
    )
    VALUES (:id, :food_type_id, :label, :grams, :is_default, 'seed')
    """
)


def _replace_servings(
    connection: Connection, food_type_id: str, servings: list[dict[str, Any]]
) -> None:
    """Delete-and-reinsert servings for the seed food.

    Servings are small (≤2 per food), and the JSON is authoritative on
    every load. Wiping and re-inserting keeps the table in sync with the
    bundled catalog without needing per-row reconciliation logic. Only
    seed-sourced servings are touched — if a family added their own
    serving on a forked food, that's a different food_type_id and is
    unaffected.
    """
    connection.execute(_DELETE_SERVINGS_SQL, {"food_type_id": food_type_id})
    for serving in servings:
        connection.execute(
            _INSERT_SERVING_SQL,
            {
                "id": str(uuid7()),
                "food_type_id": food_type_id,
                "label": serving["label"],
                "grams": float(serving["grams"]),
                "is_default": bool(serving.get("is_default", False)),
            },
        )
