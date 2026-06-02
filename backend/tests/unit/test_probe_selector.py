from __future__ import annotations

from uuid import uuid4

import numpy as np

from app.components.recommendation.probe_selector import (
    ProbeCandidate,
    select_probe_pair,
)


def _unit(vec: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(vec)
    return vec / n if n > 0 else vec


def _probe(*, observed: bool, feature: np.ndarray, mu: float = 0.0) -> ProbeCandidate:
    return ProbeCandidate(
        food_type_id=uuid4(),
        name="x",
        feature=_unit(feature),
        has_observed_mu=observed,
        predicted_mu=mu,
    )


def test_returns_none_when_under_two_unobserved() -> None:
    rng = np.random.default_rng(0)
    cs = [
        _probe(observed=True, feature=np.array([1.0, 0.0])),
        _probe(observed=False, feature=np.array([0.0, 1.0])),
    ]
    assert select_probe_pair(cs, rng=rng) is None


def test_exploit_drawn_from_top_k() -> None:
    rng = np.random.default_rng(0)
    cs = [
        _probe(observed=False, feature=np.array([1.0, 0.0]), mu=10.0),
        _probe(observed=False, feature=np.array([0.0, 1.0]), mu=5.0),
        _probe(observed=False, feature=np.array([-1.0, 0.0]), mu=-5.0),
        _probe(observed=False, feature=np.array([0.0, -1.0]), mu=-10.0),
    ]
    pair = select_probe_pair(cs, rng=rng, exploit_top_k=2)
    assert pair is not None
    exploit, _ = pair
    assert exploit.predicted_mu >= 5.0


def test_explore_maximises_distance_from_centroid() -> None:
    rng = np.random.default_rng(0)
    # Two observed items clustered around the +x axis. The far-from-
    # centroid direction is -x; the explore probe should pick the
    # candidate aligned that way over one aligned with +y.
    cs = [
        _probe(observed=True, feature=np.array([1.0, 0.0])),
        _probe(observed=True, feature=np.array([1.0, 0.1])),
        _probe(observed=False, feature=np.array([1.0, 0.0]), mu=0.0),  # exploit (deterministic top)
        _probe(observed=False, feature=np.array([0.0, 1.0]), mu=-1.0),
        _probe(observed=False, feature=np.array([-1.0, 0.0]), mu=-2.0),
    ]
    pair = select_probe_pair(cs, rng=rng, exploit_top_k=1)
    assert pair is not None
    exploit, explore = pair
    # Explore must be different from exploit and point away from +x.
    assert explore.food_type_id != exploit.food_type_id
    assert float(np.dot(explore.feature, np.array([1.0, 0.0]))) < 0.5


def test_empty_observed_falls_back_to_uniform_random() -> None:
    rng = np.random.default_rng(0)
    cs = [
        _probe(observed=False, feature=np.array([1.0, 0.0]), mu=1.0),
        _probe(observed=False, feature=np.array([0.0, 1.0]), mu=0.5),
        _probe(observed=False, feature=np.array([-1.0, 0.0]), mu=0.0),
    ]
    pair = select_probe_pair(cs, rng=rng, exploit_top_k=1)
    assert pair is not None
    exploit, explore = pair
    assert exploit.food_type_id != explore.food_type_id


def test_exploit_and_explore_are_distinct_items() -> None:
    rng = np.random.default_rng(0)
    cs = [
        _probe(observed=True, feature=np.array([1.0, 0.0])),
        _probe(observed=False, feature=np.array([1.0, 0.0]), mu=10.0),
        _probe(observed=False, feature=np.array([-1.0, 0.0]), mu=-10.0),
    ]
    for _ in range(20):
        pair = select_probe_pair(cs, rng=rng, exploit_top_k=1)
        assert pair is not None
        exploit, explore = pair
        assert exploit.food_type_id != explore.food_type_id


def test_skips_pair_in_recent_pair_keys() -> None:
    rng = np.random.default_rng(0)
    # 1 observed (anchors centroid at +x), 3 unobserved candidates.
    # With exploit_top_k=1 the exploit is deterministic (the mu=10 one),
    # and explore would normally be the most-distant candidate (-x).
    # When that pair is forbidden, the selector must fall back to the
    # next-best explore pick (+y).
    cs = [
        _probe(observed=True, feature=np.array([1.0, 0.0])),
        _probe(observed=False, feature=np.array([1.0, 0.0]), mu=10.0),
        _probe(observed=False, feature=np.array([-1.0, 0.0]), mu=-5.0),
        _probe(observed=False, feature=np.array([0.0, 1.0]), mu=0.0),
    ]
    exploit_id = cs[1].food_type_id
    minus_x_id = cs[2].food_type_id
    plus_y_id = cs[3].food_type_id

    pair = select_probe_pair(
        cs,
        rng=rng,
        exploit_top_k=1,
        recent_pair_keys={frozenset({exploit_id, minus_x_id})},
    )
    assert pair is not None
    exploit, explore = pair
    assert exploit.food_type_id == exploit_id
    assert explore.food_type_id == plus_y_id


def test_returns_none_when_only_pair_is_recent() -> None:
    rng = np.random.default_rng(0)
    cs = [
        _probe(observed=False, feature=np.array([1.0, 0.0]), mu=1.0),
        _probe(observed=False, feature=np.array([0.0, 1.0]), mu=0.5),
    ]
    forbidden = frozenset({cs[0].food_type_id, cs[1].food_type_id})
    assert (
        select_probe_pair(cs, rng=rng, recent_pair_keys={forbidden}) is None
    )
