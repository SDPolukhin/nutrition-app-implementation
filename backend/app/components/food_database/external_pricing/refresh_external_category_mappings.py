"""Re-resolve cached food_type → external taxonomy mappings whose
``resolution_model`` differs from the configured embedding model.

Run on demand after swapping the embedding model (or LLM). The resolver
caches mappings with a ``resolution_model`` field; rows whose value
doesn't match the current setting are treated as stale and re-resolved
here. The Categorization component uses the same staleness pattern for
``category_embeddings`` (see components/categorization/component.md).
"""
from __future__ import annotations

import argparse
import logging
import sys

from sqlalchemy import delete, select

from app.components.food_database.category_resolver import ExternalCategoryResolver
from app.components.food_database.models import (
    FoodType,
    FoodTypeExternalCategory,
)
from app.config import get_settings
from app.database import _session_factory

logger = logging.getLogger(__name__)

GOVERNMENT_SOURCES = ("usda_fmap", "eurostat_hicp", "rosstat")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        choices=GOVERNMENT_SOURCES,
        help="Limit re-resolution to a single source (default: all)",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    current_model = f"embedding:{settings.embedding_model_name}"
    sources = (args.source,) if args.source else GOVERNMENT_SOURCES

    with _session_factory()() as session:
        stale_rows = session.execute(
            select(FoodTypeExternalCategory.food_type_id, FoodTypeExternalCategory.source)
            .where(
                FoodTypeExternalCategory.source.in_(sources),
                FoodTypeExternalCategory.resolution_model != current_model,
            )
        ).all()
        logger.info(
            "Found %d stale mappings (resolution_model != %s)",
            len(stale_rows),
            current_model,
        )
        if args.dry_run or not stale_rows:
            return 0

        # Drop stale rows; ExternalCategoryResolver.resolve() will re-create
        # them on first lookup, or we can warm them now to amortise cost.
        session.execute(
            delete(FoodTypeExternalCategory).where(
                FoodTypeExternalCategory.resolution_model != current_model,
                FoodTypeExternalCategory.source.in_(sources),
            )
        )

        resolver = ExternalCategoryResolver()
        food_type_ids = {ft_id for ft_id, _ in stale_rows}
        food_types = session.execute(
            select(FoodType).where(FoodType.id.in_(food_type_ids))
        ).scalars().all()
        for ft in food_types:
            for source in sources:
                resolver.resolve(session, ft, source)
        session.commit()
        logger.info("Re-resolved %d (food_type, source) pairs", len(stale_rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
