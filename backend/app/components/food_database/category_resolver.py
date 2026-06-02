"""Resolve a food_type to the closest external taxonomy code per government source.

Uses the same `EmbeddingService` that powers Categorization's category
suggestions (see components/categorization/component.md). The food_type's
name is embedded and compared by cosine similarity against the distinct
external labels in `external_category_prices` for the given source.

Negative results (similarity below `pricing_match_threshold`) are cached
with `external_code = NULL` to prevent re-running the embedding pipeline
on every request — better blank than misleading.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.components.categorization.embedding import (
    EmbeddingService,
    get_embedding_service,
)
from app.components.food_database.models import (
    ExternalCategoryPrice,
    FoodType,
    FoodTypeExternalCategory,
)
from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ExternalCategoryMapping:
    food_type_id: object  # UUID
    source: str
    external_code: str | None
    match_score: float


def pick_best_match(
    query_vec: list[float],
    candidates: list[tuple[str, list[float]]],
) -> tuple[str | None, float]:
    """Pure dot-product matcher used by `ExternalCategoryResolver`.

    Both `query_vec` and each candidate vector must be L2-normalised — then
    the dot product equals cosine similarity in [-1, 1]. Negative
    similarities are clamped to 0 (treated as "no match"). Returns
    ``(None, 0.0)`` when `candidates` is empty.
    """
    if not candidates:
        return None, 0.0
    best_code = candidates[0][0]
    best_score = -1.0
    for code, vec in candidates:
        sim = sum(a * b for a, b in zip(query_vec, vec, strict=True))
        if sim > best_score:
            best_score = sim
            best_code = code
    return best_code, max(0.0, best_score)


class ExternalCategoryResolver:
    """Caches resolution from a food_type to a government source's category."""

    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        threshold: float | None = None,
    ) -> None:
        self._embedding = embedding_service or get_embedding_service()
        settings = get_settings()
        self._threshold = (
            threshold if threshold is not None else settings.pricing_match_threshold
        )
        self._resolution_model = f"embedding:{settings.embedding_model_name}"

    def resolve(
        self, db: Session, food_type: FoodType, source: str
    ) -> ExternalCategoryMapping:
        cached = db.get(FoodTypeExternalCategory, (food_type.id, source))
        if cached is not None and cached.resolution_model == self._resolution_model:
            return ExternalCategoryMapping(
                food_type_id=food_type.id,
                source=source,
                external_code=cached.external_code,
                match_score=cached.match_score,
            )

        # (Re-)resolve. Pull distinct labels for the source from the raw
        # observation table; if there are no observations, persist a
        # zero-score negative cache row.
        labels = db.execute(
            select(ExternalCategoryPrice.external_code, ExternalCategoryPrice.external_label)
            .where(ExternalCategoryPrice.source == source)
            .distinct()
        ).all()

        external_code: str | None
        score: float
        if not labels:
            external_code = None
            score = 0.0
        else:
            external_code, score = self._best_match(food_type.name, labels)
            if score < self._threshold:
                external_code = None

        self._upsert(db, food_type_id=food_type.id, source=source,
                     external_code=external_code, score=score)
        return ExternalCategoryMapping(
            food_type_id=food_type.id,
            source=source,
            external_code=external_code,
            match_score=score,
        )

    def _best_match(
        self, food_name: str, labels: list
    ) -> tuple[str | None, float]:
        try:
            query_vec = self._embedding.embed(food_name)
            label_vecs = self._embedding.embed_many([row.external_label for row in labels])
        except Exception as exc:  # pragma: no cover - heavy dep absent in tests
            logger.warning("Embedding failed during resolution: %s", exc)
            return labels[0].external_code, 0.0

        candidates = list(zip(
            [row.external_code for row in labels], label_vecs, strict=True
        ))
        return pick_best_match(query_vec, candidates)

    def _upsert(
        self,
        db: Session,
        *,
        food_type_id,
        source: str,
        external_code: str | None,
        score: float,
    ) -> None:
        existing = db.get(FoodTypeExternalCategory, (food_type_id, source))
        if existing is None:
            db.add(
                FoodTypeExternalCategory(
                    food_type_id=food_type_id,
                    source=source,
                    external_code=external_code,
                    match_score=score,
                    resolution_model=self._resolution_model,
                    resolved_at=datetime.now(timezone.utc),
                )
            )
        else:
            existing.external_code = external_code
            existing.match_score = score
            existing.resolution_model = self._resolution_model
            existing.resolved_at = datetime.now(timezone.utc)
        db.flush()
