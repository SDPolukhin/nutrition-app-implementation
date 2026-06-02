"""Pytest fixtures for the integration suite.

The suite assumes the dev compose's postgres + redis are running on
their default ports (set up by ``make dev``). It connects to a separate
database (``nutrition_test_db``) provisioned by
``scripts/ensure-test-db.sh``, applies Alembic migrations once at
session start, and truncates user-owned data between tests.

External services (OpenFoodFacts, Open Prices, Tesseract OCR, Ollama,
sentence-transformers) are faked. The receipt-parsing service is rewired
via FastAPI's ``app.dependency_overrides`` to consume the fakes.

Every test in this directory is tagged ``@pytest.mark.integration`` via
``pytestmark`` below — the unit suite stays unaffected.
"""
from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

# Point Settings + the engine + Alembic at the test DB BEFORE importing
# any app modules. The lru_caches in app.config + app.database snapshot
# these values on first read; if we change them later we'd need to
# clear those caches anyway, so doing it here keeps the wiring simple.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://app_user:password@localhost:5432/nutrition_test_db",
)
os.environ["DATABASE_ADMIN_URL"] = os.environ.get(
    "TEST_DATABASE_ADMIN_URL",
    "postgresql+psycopg://nutrition_admin:password@localhost:5432/nutrition_test_db",
)
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
# Lower the warm-path thresholds so /preferences/fit and the recommender
# regression are exercised with a handful of fixtures rather than 50+.
os.environ.setdefault("BRADLEY_TERRY_REFIT_THRESHOLD", "5")
os.environ.setdefault("RIDGE_MIN_TRAINING_ITEMS", "3")
# Recompute Settings now that the env is set.
from app.config import get_settings  # noqa: E402
get_settings.cache_clear()

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402

from app.components.receipt_parsing.dependencies import get_receipt_parsing_service  # noqa: E402
from app.components.receipt_parsing.mapping_cache import ReceiptMappingCache  # noqa: E402
from app.components.receipt_parsing.parser import ReceiptParser  # noqa: E402
from app.components.receipt_parsing.service import ReceiptParsingService  # noqa: E402
from app.main import create_app  # noqa: E402
from app.components.food_database.seed import reseed_at_startup  # noqa: E402
from tests.integration.fakes import (  # noqa: E402
    FakeOCR,
    FakeOllama,
    FakeRedis,
    install_cross_encoder_fake,
    install_embedding_fake,
    install_external_client_fakes,
    reset_external_clients,
)

def pytest_collection_modifyitems(config, items):
    """Tag every test in this subtree as ``integration`` so ``-m integration``
    selects them and ``-m "not integration"`` excludes them — without
    each test file having to declare the marker individually.
    """
    here = str(Path(__file__).parent)
    for item in items:
        if str(item.fspath).startswith(here):
            item.add_marker(pytest.mark.integration)


# Tables to wipe between tests, in reverse dependency order so foreign
# keys release cleanly. ``alembic_version`` per schema stays — migrations
# are session-scoped, not per-test.
_TABLES_BY_SCHEMA: list[tuple[str, list[str]]] = [
    ("recommendations", [
        "bradley_terry_parameters",
        "preference_comparisons",
        "preference_regression",
        "recommendation_history",
        "model_metadata",
    ]),
    ("recipes", [
        "template_ingredient_constraints",
        "template_macro_envelope",
        "recipe_template_embeddings",
        "recipe_templates",
    ]),
    ("nutrition", [
        "meal_items",
        "meals",
        "nutrition_goals",
    ]),
    ("inventory", [
        "inventory_events_archive",
        "inventory_events",
        "food_items",
    ]),
    ("categories", [
        "food_category_assignments",
        "category_embeddings",
        "categories",
    ]),
    ("food_db", [
        "external_category_prices",
        "food_prices",
        "food_type_embeddings",
        "food_type_external_category",
        "standard_servings",
        "food_types",
    ]),
    ("users", [
        "refresh_tokens",
        "invites",
        "family_members",
        "families",
        "users",
    ]),
]


# ---------------------------------------------------------------------------
# Session-scoped: build engine, migrate, build TestClient with lifespan
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def test_engine() -> Iterator[Engine]:
    """Apply Alembic migrations once per test session.

    The fixture connects as ``nutrition_admin`` to run DDL (bypasses
    RLS), then yields an engine bound to ``app_user`` for the rest of
    the suite (so the app under test exercises the real RLS policies).
    """
    settings = get_settings()
    admin_url = settings.database_admin_url
    assert admin_url, "DATABASE_ADMIN_URL must be set for the integration suite"

    project_root = Path(__file__).resolve().parents[2]
    alembic_cfg = Config(str(project_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(project_root / "migrations"))
    # env.py reads DATABASE_ADMIN_URL from env — already set at module top.
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(settings.database_url, future=True, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def fake_ocr() -> FakeOCR:
    return FakeOCR()


@pytest.fixture(scope="session")
def fake_ollama() -> FakeOllama:
    return FakeOllama()


@pytest.fixture(scope="session")
def fake_redis() -> FakeRedis:
    return FakeRedis()


@pytest.fixture(scope="session")
def app(test_engine: Engine, fake_ocr: FakeOCR, fake_ollama: FakeOllama, fake_redis: FakeRedis):
    """Build the FastAPI app once per session, wired to the test
    receipt-parsing fakes. The DB engine is already bound to the test
    URL via env vars set at module top, so ``get_db`` and the lifespan
    seed loader hit the test database without any further override.
    """
    instance = create_app()

    def _override_receipt_parsing() -> ReceiptParsingService:
        parser = ReceiptParser(ocr=fake_ocr, http_client=fake_ollama)
        cache = ReceiptMappingCache(fake_redis)
        return ReceiptParsingService(parser=parser, cache=cache)

    instance.dependency_overrides[get_receipt_parsing_service] = _override_receipt_parsing
    return instance


@pytest.fixture(scope="session")
def client(app) -> Iterator[TestClient]:
    """Enter the FastAPI lifespan once; ``reseed_at_startup`` populates
    the seed catalog into the test DB. Sub-tests truncate user data
    around it but never touch ``food_db.food_types`` directly — the
    catalog stays warm.
    """
    with TestClient(app) as c:
        yield c


# ---------------------------------------------------------------------------
# Class-level monkeypatches — per-test scope so the patch is undone before
# the unit suite (or any other consumer outside this directory) runs in the
# same pytest session. A previous session-scope manual ``MonkeyPatch()``
# left the fakes installed on the class until session teardown, which
# leaked into ``tests/unit/test_food_database.py`` and
# ``tests/unit/test_open_prices_client.py`` whenever both suites ran in a
# single pytest invocation. The patches are cheap (a few setattrs); the
# re-install per test is negligible next to the integration suite's HTTP
# round-trips.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _patch_external_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    install_external_client_fakes(monkeypatch)
    install_embedding_fake(monkeypatch)
    install_cross_encoder_fake(monkeypatch)


# ---------------------------------------------------------------------------
# Function-scoped: wipe state between tests.
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_state(test_engine: Engine, fake_redis: FakeRedis, fake_ollama: FakeOllama, fake_ocr: FakeOCR) -> Iterator[None]:
    """Reset everything that might carry state from a previous test.

    Connect as ``nutrition_admin`` for the truncate (RLS bypass needed
    so we can wipe ``users.families`` etc.) and re-seed the food catalog
    so each test starts with the bundled global foods loaded.
    """
    settings = get_settings()
    admin_engine = create_engine(settings.database_admin_url, future=True)
    table_idents = []
    for schema, tables in _TABLES_BY_SCHEMA:
        for t in tables:
            table_idents.append(f'"{schema}"."{t}"')
    with admin_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(table_idents)} RESTART IDENTITY CASCADE"))
    admin_engine.dispose()

    # Re-seed the catalog (the lifespan ran reseed_at_startup once, but
    # we just truncated food_types — restore it).
    reseed_at_startup()

    # Reset in-memory fakes too so tests are order-independent.
    fake_redis.reset()
    fake_ollama.next_response = None
    fake_ollama.last_request = None
    fake_ocr.next_text = ""
    fake_ocr.last_language = None
    reset_external_clients()
    yield


# ---------------------------------------------------------------------------
# Convenience: a raw admin Session for fixtures that need to bypass RLS
# (e.g. flipping ``users.is_instance_admin`` without a TTY-prompted CLI).
# ---------------------------------------------------------------------------


@pytest.fixture()
def admin_db() -> Iterator:
    """Session bound to ``nutrition_admin`` — RLS bypassed."""
    from sqlalchemy.orm import sessionmaker

    settings = get_settings()
    engine = create_engine(settings.database_admin_url, future=True)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    try:
        yield session
        session.commit()
    finally:
        session.close()
        engine.dispose()
