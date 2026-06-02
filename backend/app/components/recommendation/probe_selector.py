"""Yum-me Alg. 4 analog: pair an exploitation probe with an exploration probe.

Pure NumPy. The service layer is responsible for building the
``ProbeCandidate`` list from cached embeddings + regression predictions
+ the user's observed-mu set.

Selection rule:

- Exploit side: randomly drawn from the top-``exploit_top_k`` foods by
  predicted mu, restricted to foods the user has NOT been compared on
  (a probe over an already-observed food would carry no information).
- Explore side: among foods the user has not been compared on AND not
  selected as exploit, pick the one with maximum cosine distance from
  the centroid of the user's observed-mu items. That is the
  least-covered region of the feature space — comparing it to a known
  food yields the largest predictor update.

If fewer than two un-observed candidates exist, returns ``None`` and
the caller falls back to a heuristic pair.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import numpy as np


@dataclass(frozen=True)
class ProbeCandidate:
    food_type_id: UUID
    name: str
    feature: np.ndarray  # L2-normalised embedding
    has_observed_mu: bool
    predicted_mu: float


def select_probe_pair(
    candidates: list[ProbeCandidate],
    *,
    rng: np.random.Generator,
    exploit_top_k: int = 10,
    recent_pair_keys: set[frozenset[UUID]] | None = None,
) -> tuple[ProbeCandidate, ProbeCandidate] | None:
    """Return (exploit, explore) probe pair, or ``None`` if not feasible.

    ``rng`` is injected to keep the function pure and deterministic
    under test. ``recent_pair_keys`` (optional) lists pair keys already
    shown to the user within the active session window; matching pairs
    are skipped so the same pair isn't re-asked back-to-back.
    """
    forbidden = recent_pair_keys or set()
    unobserved = [c for c in candidates if not c.has_observed_mu]
    observed_features = [c.feature for c in candidates if c.has_observed_mu]
    if len(unobserved) < 2:
        return None

    sorted_by_score = sorted(unobserved, key=lambda c: c.predicted_mu, reverse=True)
    top = sorted_by_score[: min(exploit_top_k, len(sorted_by_score))]

    if observed_features:
        centroid = np.mean(np.stack(observed_features), axis=0)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
    else:
        centroid = None

    # Walk exploit candidates in a random order (each is an equally
    # valid top-k pick); for each exploit, walk explore candidates by
    # ranking (max cosine distance from centroid, or uniform random
    # when no observed history). Return the first pair whose key is
    # not in ``recent_pair_keys``.
    exploit_order = [int(i) for i in rng.permutation(len(top))]
    for exploit_idx in exploit_order:
        exploit = top[exploit_idx]
        explore_pool = [
            c for c in unobserved if c.food_type_id != exploit.food_type_id
        ]
        if not explore_pool:
            continue

        if centroid is not None:
            scores = np.array(
                [float(np.dot(c.feature, centroid)) for c in explore_pool]
            )
            explore_ranking = [int(i) for i in np.argsort(scores)]
        else:
            explore_ranking = [int(i) for i in rng.permutation(len(explore_pool))]

        for idx in explore_ranking:
            explore = explore_pool[idx]
            if frozenset({exploit.food_type_id, explore.food_type_id}) in forbidden:
                continue
            return exploit, explore

    return None
