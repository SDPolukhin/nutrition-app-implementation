from __future__ import annotations

import numpy as np
import pytest

from app.components.recommendation.preference_regression import fit_ridge, predict


def test_empty_input_yields_zero_weights() -> None:
    fit = fit_ridge(np.zeros((0, 5)), np.zeros((0,)))
    assert fit.n_items == 0
    assert fit.weights.shape == (5,)
    assert np.allclose(fit.weights, 0.0)


def test_identity_features_shrink_by_one_plus_lambda() -> None:
    # X = I implies (XᵀX + λI)⁻¹ Xᵀy = y / (1 + λ).
    n = 5
    X = np.eye(n, n)
    y = np.array([1.0, 2.0, -1.0, 0.5, -0.5])
    fit = fit_ridge(X, y, ridge_lambda=1.0)
    np.testing.assert_allclose(fit.weights, y / 2.0, atol=1e-10)


def test_noiseless_synthetic_recovers_signal() -> None:
    rng = np.random.default_rng(42)
    X = rng.normal(size=(50, 10))
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    w_true = rng.normal(size=10)
    y = X @ w_true
    fit = fit_ridge(X, y, ridge_lambda=0.01)
    assert fit.r2_in_sample > 0.95


def test_predict_matches_matmul() -> None:
    rng = np.random.default_rng(0)
    X = rng.normal(size=(7, 4))
    w = rng.normal(size=4)
    np.testing.assert_allclose(predict(w, X), X @ w)


def test_predict_rejects_dimension_mismatch() -> None:
    with pytest.raises(ValueError):
        predict(np.zeros(3), np.zeros((2, 4)))


def test_fit_ridge_rejects_shape_mismatch() -> None:
    with pytest.raises(ValueError):
        fit_ridge(np.zeros((5, 3)), np.zeros(4))


def test_r2_zero_when_y_constant() -> None:
    # Constant y has zero variance — r2 is defined as 0 in that case.
    X = np.eye(3)
    y = np.array([1.0, 1.0, 1.0])
    fit = fit_ridge(X, y, ridge_lambda=1.0)
    assert fit.r2_in_sample == 0.0
