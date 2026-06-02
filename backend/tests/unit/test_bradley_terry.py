from __future__ import annotations

import numpy as np
import pytest

from app.components.recommendation.bradley_terry import (
    fit_bradley_terry,
    rank_to_percentile,
)


def test_no_items_returns_empty() -> None:
    result = fit_bradley_terry(0, [])
    assert result.mu.size == 0
    assert result.iterations == 0


def test_no_comparisons_returns_zeros() -> None:
    result = fit_bradley_terry(3, [])
    np.testing.assert_array_equal(result.mu, [0, 0, 0])


def test_sum_of_mu_is_zero() -> None:
    # 3 items, 4 comparisons.
    comparisons = [(0, 1), (0, 2), (1, 2), (0, 1)]
    result = fit_bradley_terry(3, comparisons)
    assert abs(result.mu.sum()) < 1e-9


def test_dominant_item_has_highest_mu() -> None:
    # Item 0 beats everyone; item 1 beats item 2 sometimes.
    comparisons = []
    for _ in range(10):
        comparisons.append((0, 1))
        comparisons.append((0, 2))
    for _ in range(3):
        comparisons.append((1, 2))
    for _ in range(1):
        comparisons.append((2, 1))
    result = fit_bradley_terry(3, comparisons)
    assert result.mu[0] > result.mu[1] > result.mu[2]


def test_symmetric_comparisons_yield_equal_strengths() -> None:
    comparisons = []
    for _ in range(5):
        comparisons.append((0, 1))
        comparisons.append((1, 0))
    result = fit_bradley_terry(2, comparisons)
    # With perfect ties the MM iterate should keep them equal.
    assert abs(result.mu[0] - result.mu[1]) < 1e-3


def test_rank_to_percentile_single_item() -> None:
    out = rank_to_percentile(np.array([0.5]))
    assert out.tolist() == [100.0]


def test_rank_to_percentile_monotonic() -> None:
    out = rank_to_percentile(np.array([-1.0, 0.0, 1.0]))
    assert out[0] < out[1] < out[2]
    assert out[0] == 0.0
    assert out[-1] == 100.0


def test_rank_to_percentile_empty() -> None:
    assert rank_to_percentile(np.zeros(0)).size == 0


def test_convergence_flag_set() -> None:
    # Every item wins at least once and loses at least once, so the MLE
    # is bounded and the MM iteration converges quickly.
    comparisons = [(0, 1), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1)] * 5
    result = fit_bradley_terry(3, comparisons, max_iter=500, tol=1e-6)
    assert result.iterations > 0
    assert result.iterations < 500
    assert result.converged is True


def test_mu_probabilities_approx_match_observed_frequencies() -> None:
    # If item 0 wins 80% of head-to-heads against item 1, sigmoid(mu0 - mu1)
    # should land in the same neighborhood.
    import math

    comparisons = []
    for _ in range(80):
        comparisons.append((0, 1))
    for _ in range(20):
        comparisons.append((1, 0))
    result = fit_bradley_terry(2, comparisons)
    prob_0_beats_1 = 1.0 / (1.0 + math.exp(-(result.mu[0] - result.mu[1])))
    assert abs(prob_0_beats_1 - 0.8) < 0.05
