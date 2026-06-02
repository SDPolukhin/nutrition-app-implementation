"""Per-user ridge regression that maps food-name embeddings → mu.

The Bradley-Terry MM fit ``bradley_terry.py`` produces ``mu`` values
only for items the user has been pairwise-compared on. This module
generalises those mu values onto the food catalog via a closed-form
ridge regression over the cached MiniLM name embeddings:

    w = (XᵀX + λI)⁻¹ Xᵀ y

At inference, ``mu_hat(food) = w · embedding(food)``.

Pure NumPy; no DB. The service layer is responsible for assembling
``X`` and ``y`` from ``bradley_terry_parameters`` + ``food_type_embeddings``
and for persisting ``weights`` into the ``preference_regression`` table.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class RidgeFit:
    weights: np.ndarray
    r2_in_sample: float
    n_items: int
    ridge_lambda: float


def fit_ridge(
    X: np.ndarray,
    y: np.ndarray,
    *,
    ridge_lambda: float = 1.0,
) -> RidgeFit:
    """Closed-form ridge regression ``w = (XᵀX + λI)⁻¹ Xᵀ y``.

    ``X`` is expected to be ``(n_items, feature_dim)`` with row-wise
    L2-normalised features (the MiniLM encoder already does this when
    ``normalize_embeddings=True`` is set, which ``EmbeddingService``
    enforces). ``y`` is the corresponding mu vector. No intercept is
    fitted — BT mu is identifiability-centered around zero, so the
    feature space is the only signal.
    """
    if X.ndim != 2:
        raise ValueError("X must be 2-D")
    n, d = X.shape
    if y.shape != (n,):
        raise ValueError("y must have shape (n_items,)")
    if n == 0:
        return RidgeFit(
            weights=np.zeros(d),
            r2_in_sample=0.0,
            n_items=0,
            ridge_lambda=ridge_lambda,
        )

    gram = X.T @ X
    gram[np.diag_indices_from(gram)] += ridge_lambda
    weights = np.linalg.solve(gram, X.T @ y)

    y_hat = X @ weights
    ss_res = float(((y - y_hat) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0

    return RidgeFit(
        weights=weights,
        r2_in_sample=r2,
        n_items=n,
        ridge_lambda=ridge_lambda,
    )


def predict(weights: np.ndarray, X: np.ndarray) -> np.ndarray:
    """Vectorised ``mu_hat = X · w`` for a feature matrix ``X``."""
    if X.ndim != 2:
        raise ValueError("X must be 2-D")
    if weights.shape[0] != X.shape[1]:
        raise ValueError("weights/feature dimension mismatch")
    return X @ weights
