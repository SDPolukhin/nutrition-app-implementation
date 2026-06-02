from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.middleware.error_handler import register_error_handlers


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Re-run the bundled seed catalog on every boot. The Alembic migration
    # `food_db_0004_seed_catalog` does the initial load; this idempotent
    # re-run picks up changes to `global_foods.json` between releases
    # without requiring a new per-release migration. See
    # `components/food-database/component.md` (Global Seed Catalog).
    from app.components.food_database.seed import reseed_at_startup

    reseed_at_startup()
    _warm_encoders()
    yield


def _warm_encoders() -> None:
    """Eagerly load the sentence-transformers models on boot.

    Both the bi-encoder (used by `/categories/suggest` and the
    prototype-enrichment background tasks) and the cross-encoder
    reranker take 2–4 s to load on first use. Pre-loading them here
    means the first user-facing request after a restart pays the
    in-memory latency only (10–200 ms) rather than several seconds of
    cold-load. Failures are swallowed — the services degrade
    gracefully when the heavy deps aren't available (e.g. minimal
    deployments without torch).
    """
    import logging

    from app.components.categorization.embedding import (
        get_cross_encoder_service,
        get_embedding_service,
    )

    log = logging.getLogger(__name__)
    try:
        get_embedding_service().warm()
        log.info("Bi-encoder warmed")
    except Exception:  # pragma: no cover - heavy dep not available
        log.warning("Bi-encoder warmup failed; will lazy-load on first use", exc_info=True)
    try:
        get_cross_encoder_service().warm()
        log.info("Cross-encoder reranker warmed")
    except Exception:  # pragma: no cover - heavy dep not available
        log.warning(
            "Cross-encoder warmup failed; category suggestions will fall back to bi-encoder",
            exc_info=True,
        )


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Nutrition Tracker",
        version="0.1.0",
        description="Self-hosted nutrition and cost tracking service",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=_lifespan,
    )

    register_error_handlers(app)

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok", "environment": settings.environment}

    # Component routers — imported lazily so that failures in a single
    # component don't prevent the app from booting.
    from app.components.user.router import router as user_router
    from app.components.food_database.router import router as food_db_router
    from app.components.inventory.router import router as inventory_router
    from app.components.categorization.router import router as categorization_router
    from app.components.nutrition.router import router as nutrition_router
    from app.components.recipe_management.router import router as recipes_router
    from app.components.receipt_parsing.router import router as receipt_router
    from app.components.recommendation.router import router as recommendation_router
    from app.components.analytics.router import router as analytics_router

    app.include_router(user_router)
    app.include_router(food_db_router)
    app.include_router(inventory_router)
    app.include_router(categorization_router)
    app.include_router(nutrition_router)
    app.include_router(recipes_router)
    app.include_router(receipt_router)
    app.include_router(recommendation_router)
    app.include_router(analytics_router)

    return app


app = create_app()
