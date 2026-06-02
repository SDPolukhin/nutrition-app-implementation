"""Lightweight interfaces around the sentence-transformers models used
for category suggestions.

Two models live in this module:

- ``EmbeddingService`` (bi-encoder): produces a vector per item so we
  can pre-compute category vectors offline and query with pgvector at
  retrieval time. Used to build the shortlist.
- ``CrossEncoderService`` (cross-encoder): scores ``(query, document)``
  pairs jointly through a transformer. Used to rerank the bi-encoder
  shortlist. Much higher quality on short, asymmetric inputs like
  ``("quail", "meat: chicken, duck, lamb, ...")`` but O(N) per query
  rather than precomputable.

Heavy imports stay deferred so unit tests of pure logic don't pull in
torch on import. ``warm()`` on each service exists for the boot
lifespan to load the models eagerly — the first user-facing request
should not have to pay the multi-second model load cost.
"""
from __future__ import annotations

from functools import lru_cache

from app.config import get_settings


class EmbeddingService:
    def __init__(self) -> None:
        self._model = None

    def _load(self):  # pragma: no cover - requires heavy deps
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            settings = get_settings()
            self._model = SentenceTransformer(settings.embedding_model_name)
        return self._model

    def warm(self) -> None:  # pragma: no cover - requires heavy deps
        """Force model load + a single inference pass.

        Called from the FastAPI lifespan so the first user request
        doesn't trigger the cold-load. The throwaway encode warms
        torch's internal caches in addition to actually loading the
        weights.
        """
        self._load().encode("warmup", normalize_embeddings=True)

    def embed(self, text: str) -> list[float]:  # pragma: no cover
        return self._load().encode(text, normalize_embeddings=True).tolist()

    def embed_many(self, texts: list[str]) -> list[list[float]]:  # pragma: no cover
        return self._load().encode(texts, normalize_embeddings=True).tolist()


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()


class CrossEncoderService:
    """Cross-encoder reranker for the category suggestion shortlist.

    Wraps ``sentence_transformers.CrossEncoder``. The model defaults
    to ``BAAI/bge-reranker-base`` — a multilingual cross-encoder
    suitable for CPU inference (~280M params). Scores are sigmoided
    to land in [0, 1] for compatibility with the existing
    confidence-thresholding logic.
    """

    def __init__(self) -> None:
        self._model = None

    def _load(self):  # pragma: no cover - requires heavy deps
        if self._model is None:
            from sentence_transformers import CrossEncoder

            settings = get_settings()
            self._model = CrossEncoder(settings.category_reranker_model_name)
        return self._model

    def warm(self) -> None:  # pragma: no cover - requires heavy deps
        self._load().predict([("warmup", "warmup")])

    def score(
        self, pairs: list[tuple[str, str]]
    ) -> list[float]:  # pragma: no cover - requires heavy deps
        """Return a sigmoided score in [0, 1] for each ``(query, doc)`` pair."""
        import numpy as np

        raw = self._load().predict(pairs)
        scores = 1.0 / (1.0 + np.exp(-np.asarray(raw, dtype=np.float64)))
        return scores.tolist()


@lru_cache(maxsize=1)
def get_cross_encoder_service() -> CrossEncoderService:
    return CrossEncoderService()
