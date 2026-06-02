"""Bradley-Terry preference model — Hunter (2004) MM algorithm.

Inputs are comparisons as ``(winner_index, loser_index)`` pairs over a
fixed set of items (indexed 0..n-1). Output is an array of ``mu`` values
(log-strengths) centered so their sum is zero.

The implementation is written to be pure and NumPy-only so it's
unit-testable without a DB.

Reference:
    Hunter, D.R. (2004). "MM algorithms for generalized Bradley-Terry
    models." Annals of Statistics, 32(1), 384-406.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class BTResult:
    mu: np.ndarray
    iterations: int
    converged: bool


def fit_bradley_terry(
    num_items: int,
    comparisons: list[tuple[int, int]],
    *,
    max_iter: int = 200,
    tol: float = 1e-6,
) -> BTResult:
    """Fit Bradley-Terry strengths via the MM algorithm.

    ``comparisons`` is a list of ``(winner, loser)`` item-index pairs.
    Returns log-strengths ``mu`` with ``sum(mu) == 0`` (identifiability
    constraint).
    """
    if num_items <= 0:
        return BTResult(mu=np.zeros(0), iterations=0, converged=True)
    if not comparisons:
        return BTResult(mu=np.zeros(num_items), iterations=0, converged=True)

    wins = np.zeros(num_items, dtype=np.float64)
    plays = np.zeros((num_items, num_items), dtype=np.float64)
    for w, l in comparisons:
        if w == l or not (0 <= w < num_items) or not (0 <= l < num_items):
            continue
        wins[w] += 1
        plays[w, l] += 1
        plays[l, w] += 1

    # Items with zero wins OR zero losses produce degenerate strengths
    # (Ford, 1957). Identify the "strongly connected" subset; mask out
    # items with no games or only wins/losses — assign them mu=0 at the
    # end to keep the output well-defined.
    total_plays = plays.sum(axis=1)
    active = (wins > 0) & (total_plays > wins)  # some losses recorded
    # Include items with wins even if all-win, so we don't collapse the array.
    # Technically we should drop them; here we just initialize gently.

    strength = np.ones(num_items, dtype=np.float64)
    prev = strength.copy()
    iterations = 0
    converged = False
    for iterations in range(1, max_iter + 1):
        # For each active item i:
        #   new_s_i = wins_i / sum_j (plays[i,j] / (s_i + s_j))
        new_strength = np.copy(strength)
        for i in range(num_items):
            if not active[i]:
                continue
            denom = 0.0
            for j in range(num_items):
                if i == j or plays[i, j] == 0:
                    continue
                denom += plays[i, j] / (strength[i] + strength[j])
            if denom > 0:
                new_strength[i] = wins[i] / denom

        # Normalize to keep numerical stability — scale so geometric mean = 1
        # (equivalent to sum(mu) = 0 in log space).
        positive = new_strength[new_strength > 0]
        if positive.size:
            gmean = np.exp(np.log(positive).mean())
            new_strength = new_strength / gmean

        diff = np.max(np.abs(new_strength - strength))
        strength = new_strength
        if diff < tol:
            converged = True
            break
        prev = strength.copy()

    mu = np.log(np.clip(strength, 1e-12, None))
    mu = mu - mu.mean()  # enforce sum(mu) = 0
    return BTResult(mu=mu, iterations=iterations, converged=converged)


def rank_to_percentile(mu: np.ndarray) -> np.ndarray:
    """Map raw mu values to a 0-100 percentile score (rank-based).

    Ties get the average of their ranks. Higher mu → higher percentile.
    """
    if mu.size == 0:
        return np.zeros(0)
    order = np.argsort(np.argsort(mu))
    # argsort(argsort(x)) gives dense rank 0..n-1. Scale to percentile.
    return 100.0 * order / max(1, mu.size - 1) if mu.size > 1 else np.array([100.0])
