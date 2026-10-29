"""HarmonyGNN + R1's decision rule -- how the offline final evaluation turns scores into Changes.

The network itself (checkpoint, forward pass, prototype scoring) runs in PyTorch in
harmony_model.py. What remains here is the non-neural rule the reference also runs in
NumPy/SciPy, transcribed without re-tuning, and free of app imports so
reproduce/check_backend_parity.py can load it on its own:

  * support from scores               <- visrevamp_repair.support_from_scores
  * suggestions, tau gate and R1      <- visrevamp_repair.build_inference / harmony_mask /
                                         r1_decision / decision_include

The Change (include) decision is the evaluated one. The Keep (exclude) side was never evaluated
-- the corpus run only applies repairs -- so it mirrors the live backend's exclude gates on the
same support, and callers must report it as a live-only extension.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

import numpy as np

# Frozen evaluation configuration (reproduce/visrevamp_repair.py, Phase 36 point + R1, tau).
TAU = 0.9
INCLUDE_DOMINANCE, EXCLUDE_DOMINANCE = 0.90, 0.85
MINIMUM_CONNECTION = 0.60
INCLUDE_CONNECTION, ONE_SIDED_CONNECTION = 0.75, 0.85
TWO_SIDED_LOCAL_CONSISTENCY, TWO_SIDED_MINIMUM_RELATIVE_SUPPORT = 0.95, 0.94
LOCAL_EVIDENCE_DOMINANCE = 0.90
NEIGHBORS = 15
# Live-only Keep extension: the live backend's exclude gates (decision_config.yaml).
EXCLUDE_CONNECTION, EXCLUDE_LOCAL_CONSISTENCY = 0.75, 0.50


def support_from_scores(signed, positives, negatives, n):
    taught = np.zeros(n, dtype=bool)
    taught[list(positives) + list(negatives)] = True
    untaught = ~taught
    spread = float(np.abs(signed[untaught]).max()) if untaught.any() else 0.0
    scaled = np.clip(signed / spread, -1.0, 1.0) if spread > 0 else np.zeros(n)
    support = np.column_stack([(1 + scaled) / 2, (1 - scaled) / 2])
    support[list(positives)] = (1.0, 0.0)
    if negatives:
        support[list(negatives)] = (0.0, 1.0)
    return support


def connections(adjacency, roots, blocked):
    """Strongest product-weight path to a teaching class; cannot cross the opposite clamp."""
    distances = np.full(adjacency.shape[0], np.inf)
    queue = []
    for root in roots:
        distances[root] = 0.0
        heapq.heappush(queue, (0.0, root))
    while queue:
        distance, source = heapq.heappop(queue)
        if distance > distances[source]:
            continue
        start, end = adjacency.indptr[source : source + 2]
        for target, weight in zip(
            adjacency.indices[start:end], adjacency.data[start:end], strict=True
        ):
            if int(target) in blocked or weight <= 0:
                continue
            candidate = distance - math.log(min(1.0, float(weight)))
            if candidate < distances[target]:
                distances[target] = candidate
                heapq.heappush(queue, (candidate, int(target)))
    return np.exp(-distances)


def _local_share(adjacency, members):
    """Weighted share of each node's top-15 neighbours that belong to `members`."""
    count = adjacency.shape[0]
    share, neighbour_count = np.zeros(count), np.zeros(count, dtype=int)
    for index in range(count):
        start, end = adjacency.indptr[index : index + 2]
        neighbours, weights = adjacency.indices[start:end], adjacency.data[start:end]
        keep = weights > 0
        neighbours, weights = neighbours[keep], weights[keep]
        ranked = np.lexsort((neighbours, -weights))[:NEIGHBORS]
        neighbours, weights = neighbours[ranked], weights[ranked]
        neighbour_count[index] = len(neighbours)
        total = float(weights.sum())
        if total:
            share[index] = float(weights[members[neighbours]].sum()) / total
    return share, neighbour_count


@dataclass
class HarmonyDecision:
    support: np.ndarray
    signed: np.ndarray
    dominance: np.ndarray
    positive_connection: np.ndarray
    negative_connection: np.ndarray
    positive_local: np.ndarray
    negative_local: np.ndarray
    neighbour_count: np.ndarray
    relative_support: np.ndarray
    base_include: np.ndarray
    base_exclude: np.ndarray
    include: np.ndarray
    exclude: np.ndarray
    one_sided: bool


def decide(adjacency, signed, positives, negatives, tau=TAU) -> HarmonyDecision:
    """build_inference -> tau gate (one-sided) -> R1 for Change; the live Keep extension."""
    n = adjacency.shape[0]
    pos, neg = list(positives), list(negatives)
    support = support_from_scores(signed, pos, neg, n)
    one_sided = not (pos and neg)
    positive_connection = connections(adjacency, pos, set(neg))
    negative_connection = connections(adjacency, neg, set(pos))
    taught = np.zeros(n, dtype=bool)
    taught[pos + neg] = True
    reachable = (positive_connection > 0) | (negative_connection > 0)
    mass = support.sum(axis=1)
    dominance = np.divide(support[:, 0], mass, out=np.zeros(n), where=mass > 0)
    base_include = np.zeros(n, dtype=bool)
    base_exclude = np.zeros(n, dtype=bool)
    base_include[pos] = True
    base_exclude[neg] = True
    free = (~taught) & reachable
    if one_sided:
        if pos:
            base_include |= free & (positive_connection >= ONE_SIDED_CONNECTION)
        else:  # live-only: counterexamples without a supporting example (never evaluated)
            base_exclude |= free & (negative_connection >= ONE_SIDED_CONNECTION)
    else:
        include_dominant = dominance >= INCLUDE_DOMINANCE
        base_include |= free & include_dominant & (positive_connection >= MINIMUM_CONNECTION)
        base_exclude |= (
            free
            & ((1 - dominance) >= EXCLUDE_DOMINANCE)
            & (negative_connection >= MINIMUM_CONNECTION)
            & ~include_dominant
        )
    if one_sided and tau > 0:
        base_include &= (dominance >= tau) | taught
        if not pos:
            base_exclude &= ((1 - dominance) >= tau) | taught
    # R1: the two scale gates apply only to two-sided evidence.
    local, minimum_relative = (
        (0.0, 0.0)
        if one_sided
        else (TWO_SIDED_LOCAL_CONSISTENCY, TWO_SIDED_MINIMUM_RELATIVE_SUPPORT)
    )
    include_support = support[:, 0]
    positive_class = base_include & (dominance >= LOCAL_EVIDENCE_DOMINANCE)
    peak = float(include_support[free].max()) if free.any() else 0.0
    relative_support = include_support / peak if peak > 0 else np.zeros(n)
    relative_support[taught] = 1.0
    positive_local, neighbour_count = _local_share(adjacency, positive_class)
    minimum = ONE_SIDED_CONNECTION if one_sided else INCLUDE_CONNECTION
    include = (
        base_include
        & (positive_connection >= minimum)
        & (positive_local >= local)
        & (relative_support >= minimum_relative)
        & (neighbour_count > 0)
    )
    include[pos] = True
    negative_class = base_exclude & ((1 - dominance) >= LOCAL_EVIDENCE_DOMINANCE)
    negative_local, _ = _local_share(adjacency, negative_class)
    exclude = (
        base_exclude
        & (negative_connection >= (ONE_SIDED_CONNECTION if one_sided else EXCLUDE_CONNECTION))
        & (negative_local >= EXCLUDE_LOCAL_CONSISTENCY)
        & (neighbour_count > 0)
        & ~include
    )
    exclude[neg] = True
    return HarmonyDecision(
        support,
        signed,
        dominance,
        positive_connection,
        negative_connection,
        positive_local,
        negative_local,
        neighbour_count,
        relative_support,
        base_include,
        base_exclude,
        include,
        exclude,
        one_sided,
    )
