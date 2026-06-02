"""Unit tests for the cross-encoder reranker integration.

The heavy ``CrossEncoderService.score`` call is mocked at the service
level so these tests don't pull a real transformer model. Coverage
focuses on the deterministic glue: the document-builder, the ordering
swap, the threshold filter, and the graceful-degradation path.
"""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from app.components.categorization.service import _build_rerank_document


def test_build_rerank_document_returns_bare_name() -> None:
    # bge-reranker-base scores improved when given the bare category
    # noun rather than a prototype list; the prototypes still feed the
    # bi-encoder shortlist but the cross-encoder reasons better
    # without them.
    assert _build_rerank_document("meat", []) == "meat"
    assert (
        _build_rerank_document("meat", ["chicken breast", "beef steak"])
        == "meat"
    )
