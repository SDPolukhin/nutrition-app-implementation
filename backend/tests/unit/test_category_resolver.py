"""Unit tests for the pure embedding-matcher used by `ExternalCategoryResolver`.

The resolver itself owns DB interaction (cache lookup/upsert) and is
exercised via integration tests. The pure matcher is the only piece worth
unit-testing in isolation per the project convention of not mocking
SQLAlchemy sessions.
"""
from __future__ import annotations

import math

from app.components.food_database.category_resolver import pick_best_match


def _normalize(vec: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / n for x in vec]


def test_empty_candidates_returns_none():
    assert pick_best_match([1.0, 0.0], []) == (None, 0.0)


def test_picks_highest_similarity():
    query = _normalize([1.0, 0.0, 0.0])
    candidates = [
        ("BEEF", _normalize([0.1, 0.9, 0.2])),
        ("CHIK", _normalize([0.95, 0.05, 0.0])),  # closest to query
        ("RICE", _normalize([0.0, 0.0, 1.0])),
    ]
    code, score = pick_best_match(query, candidates)
    assert code == "CHIK"
    assert score > 0.9


def test_negative_similarity_clamped_to_zero():
    query = _normalize([1.0, 0.0])
    # Single candidate pointing the opposite direction
    candidates = [("OPP", _normalize([-1.0, 0.0]))]
    code, score = pick_best_match(query, candidates)
    assert code == "OPP"
    assert score == 0.0


def test_orthogonal_candidate_scores_zero():
    query = _normalize([1.0, 0.0])
    candidates = [("ORTH", _normalize([0.0, 1.0]))]
    code, score = pick_best_match(query, candidates)
    assert code == "ORTH"
    assert score == 0.0


def test_identical_vectors_score_one():
    query = _normalize([0.3, 0.5, 0.2])
    candidates = [("SAME", _normalize([0.3, 0.5, 0.2]))]
    code, score = pick_best_match(query, candidates)
    assert code == "SAME"
    assert score == 1.0 or abs(score - 1.0) < 1e-9


def test_stable_when_first_candidate_is_best():
    # Regression guard for the initialisation pattern: if the first
    # candidate is already the best, it should still win.
    query = _normalize([1.0, 0.0])
    candidates = [
        ("FIRST", _normalize([1.0, 0.0])),
        ("SECOND", _normalize([0.5, 0.5])),
    ]
    code, _ = pick_best_match(query, candidates)
    assert code == "FIRST"
