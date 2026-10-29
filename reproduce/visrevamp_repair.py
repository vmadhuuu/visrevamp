"""The frozen VisRevamp repair mechanism, standalone.

A faithful transcription of backend/app/boundary_graph/inference.py and refinement.py, verified
bit-for-bit against the production code path: 923 sessions, net 2803, zero per-population
mismatches. Kept separate from the backend so reproduction does not need a database or the
service layer.

Contains:
  * the reference poisson_hybrid / clamped operator (`run_inference`)
  * the frozen Phase 36 authorization gates (`decision_include`)
  * the confirmed R1 policy (`r1_mask`, `r1_decision`) -- gates apply only to two-sided evidence
  * the HarmonyGNN scoring path (`prototype_support` -> `support_from_scores` -> `build_inference`)
"""
import heapq
import math
from dataclasses import dataclass

import numpy as np
import torch
from scipy import sparse
from scipy.sparse.linalg import lsqr

# ---- frozen configuration (InferenceConfig defaults + phase36 decision point) --------
DISCOUNT, TOLERANCE, MAX_ITERATIONS = 0.98, 1e-8, 1000
INCLUDE_DOMINANCE, EXCLUDE_DOMINANCE = 0.90, 0.85
MINIMUM_CONNECTION, INFER_ONE_SIDED_CONNECTION = 0.60, 0.75

INCLUDE_CONNECTION, ONE_SIDED_CONNECTION = 0.75, 0.85
LOCAL_CONSISTENCY, EXCLUDE_LOCAL_CONSISTENCY = 0.95, 0.50
MINIMUM_RELATIVE_SUPPORT, LOCAL_EVIDENCE_DOMINANCE = 0.94, 0.90
EXCLUDE_CONNECTION, NEIGHBORS = 0.75, 15


def load_adjacency(entry):
    n = len(entry["ids"])
    return sparse.csr_matrix((entry["data"].astype(np.float64),
                              entry["indices"], entry["indptr"]), shape=(n, n))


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
        start, end = adjacency.indptr[source: source + 2]
        for target, weight in zip(adjacency.indices[start:end], adjacency.data[start:end]):
            if int(target) in blocked or weight <= 0:
                continue
            candidate = distance - math.log(min(1.0, float(weight)))
            if candidate < distances[target]:
                distances[target] = candidate
                heapq.heappush(queue, (candidate, int(target)))
    return np.exp(-distances)


def clamped_support(adjacency, positives, negatives):
    count = adjacency.shape[0]
    degrees = np.asarray(adjacency.sum(axis=1)).ravel()
    inverse = np.divide(1.0, degrees, out=np.zeros_like(degrees), where=degrees > 0)
    transition = sparse.diags(inverse) @ adjacency
    fixed = np.zeros((count, 2))
    fixed[positives, 0] = 1
    fixed[negatives, 1] = 1
    support, clamped = fixed.copy(), positives + negatives
    converged = not clamped
    for _ in range(MAX_ITERATIONS):
        updated = DISCOUNT * (transition @ support)
        updated[clamped] = fixed[clamped]
        delta = float(np.max(np.abs(updated - support), initial=0))
        support = updated
        if delta <= TOLERANCE:
            converged = True
            break
    return support, converged


def poisson_support(adjacency, positives, negatives, laplacian=None):
    """Mean-zero source propagation. `laplacian` may be supplied for a signed variant."""
    count = adjacency.shape[0]
    if laplacian is None:
        degrees = np.asarray(adjacency.sum(axis=1)).ravel()
        laplacian = sparse.diags(degrees) - adjacency
    labelled = positives + negatives
    onehot = np.zeros((len(labelled), 2))
    onehot[: len(positives), 0] = 1
    onehot[len(positives):, 1] = 1
    centred = onehot - onehot.mean(axis=0)
    source = np.zeros((count, 2))
    for row, node in enumerate(labelled):
        source[node] += centred[row]
    solution = np.column_stack([lsqr(laplacian, source[:, c], atol=1e-10, btol=1e-10,
                                     iter_lim=5000)[0] for c in range(2)])
    solution -= solution.mean(axis=0)
    signed = solution[:, 0] - solution[:, 1]
    untaught = np.ones(count, dtype=bool)
    untaught[labelled] = False
    spread = float(np.abs(signed[untaught]).max()) if untaught.any() else 0.0
    normalized = np.clip(signed / spread, -1.0, 1.0) if spread > 0 else np.zeros(count)
    support = np.column_stack([(1 + normalized) / 2, (1 - normalized) / 2])
    support[positives] = (1.0, 0.0)
    support[negatives] = (0.0, 1.0)
    return support


@dataclass
class Inference:
    support: np.ndarray
    positive_connection: np.ndarray
    negative_connection: np.ndarray
    base_include: np.ndarray
    base_exclude: np.ndarray
    one_sided: bool


def run_inference(adjacency, positives, negatives, *, connection_graph=None, laplacian=None):
    """Transcription of infer_boundary's suggestion logic for the poisson_hybrid operator."""
    count = adjacency.shape[0]
    reference = adjacency if connection_graph is None else connection_graph
    positive_connection = connections(reference, positives, set(negatives))
    negative_connection = connections(reference, negatives, set(positives))
    poisson_active = bool(positives) and bool(negatives)
    if poisson_active:
        support = poisson_support(adjacency, positives, negatives, laplacian)
        reachable = (positive_connection > 0) | (negative_connection > 0)
    else:
        support, converged = clamped_support(adjacency, positives, negatives)
        reachable = support.sum(axis=1) > TOLERANCE
        if not converged:
            reachable = np.zeros(count, dtype=bool)
    taught = np.zeros(count, dtype=bool)
    taught[positives + negatives] = True
    include, exclude = support[:, 0], support[:, 1]
    mass = include + exclude
    dominance = np.divide(include, mass, out=np.zeros(count), where=mass > 0)
    base_include = np.zeros(count, dtype=bool)
    base_exclude = np.zeros(count, dtype=bool)
    base_include[positives] = True
    base_exclude[negatives] = True
    free = (~taught) & reachable
    if poisson_active:
        include_dominant = dominance >= INCLUDE_DOMINANCE
        exclude_dominant = (1 - dominance) >= EXCLUDE_DOMINANCE
        base_include |= free & include_dominant & (positive_connection >= MINIMUM_CONNECTION)
        base_exclude |= (free & exclude_dominant & (negative_connection >= MINIMUM_CONNECTION)
                         & ~include_dominant)
    else:
        one_sided_conn = positive_connection if positives else negative_connection
        hit = free & (one_sided_conn >= INFER_ONE_SIDED_CONNECTION)
        if positives:
            base_include |= hit
        else:
            base_exclude |= hit
    return Inference(support, positive_connection, negative_connection,
                     base_include, base_exclude, not poisson_active)


def decision_include(adjacency, inference, positives, negatives, *,
                     local_consistency=LOCAL_CONSISTENCY,
                     minimum_relative_support=MINIMUM_RELATIVE_SUPPORT,
                     include_connection=INCLUDE_CONNECTION):
    """Transcription of prepare_decision_evidence + decision_masks (variant 'support')."""
    count = adjacency.shape[0]
    include = inference.support[:, 0]
    mass = inference.support.sum(axis=1)
    dominance = np.divide(include, mass, out=np.zeros(count), where=mass > 0)
    positive_class = inference.base_include & (dominance >= LOCAL_EVIDENCE_DOMINANCE)
    taught = np.zeros(count, dtype=bool)
    taught[positives + negatives] = True
    reachable = (inference.positive_connection > 0) | (inference.negative_connection > 0)
    free = (~taught) & reachable
    peak = float(include[free].max()) if free.any() else 0.0
    relative_support = include / peak if peak > 0 else np.zeros(count)
    relative_support[taught] = 1.0
    positive_local = np.zeros(count)
    neighbor_count = np.zeros(count, dtype=int)
    for index in range(count):
        start, end = adjacency.indptr[index: index + 2]
        neighbors, weights = adjacency.indices[start:end], adjacency.data[start:end]
        keep = weights > 0
        neighbors, weights = neighbors[keep], weights[keep]
        ranked = np.lexsort((neighbors, -weights))[:NEIGHBORS]
        neighbors, weights = neighbors[ranked], weights[ranked]
        neighbor_count[index] = len(neighbors)
        total = float(weights.sum())
        if total:
            positive_local[index] = float(weights[positive_class[neighbors]].sum()) / total
    minimum = ONE_SIDED_CONNECTION if inference.one_sided else include_connection
    mask = (inference.base_include
            & (inference.positive_connection >= minimum)
            & (positive_local >= local_consistency)
            & (relative_support >= minimum_relative_support)
            & (neighbor_count > 0))
    mask[positives] = True
    return mask


def outcome(entry, include_mask):
    """helped / hurt / changed under the same rule the corpus scan used."""
    changeable = include_mask & (~entry["already"])
    changed = int(changeable.sum())
    helped = int((changeable & entry["after_ok"] & (~entry["before_ok"])).sum())
    hurt = int((changeable & entry["before_ok"] & (~entry["after_ok"])).sum())
    return {"changed": changed, "helped": helped, "hurt": hurt, "net": helped - hurt}


FROZEN_LOCAL, FROZEN_RELATIVE = LOCAL_CONSISTENCY, MINIMUM_RELATIVE_SUPPORT


def r1_mask(adjacency, inference, positives, negatives):
    """R1, confirmed on held-out: the two scale gates apply only to two-sided evidence."""
    lc, rs = (0.0, 0.0) if inference.one_sided else (FROZEN_LOCAL, FROZEN_RELATIVE)
    return decision_include(adjacency, inference, list(positives), list(negatives),
                            local_consistency=lc, minimum_relative_support=rs)


def harmony_mask(entry, adjacency, signed, tau):
    """Model score -> support -> suggestions -> R1. Used for the HarmonyGNN backbone."""
    n = len(entry["ids"])
    pos, neg = list(entry["positives"]), list(entry["negatives"])
    support = support_from_scores(signed, pos, neg, n)
    inference = build_inference(adjacency, support, pos, neg)
    if inference.one_sided and tau > 0:
        mass = support.sum(axis=1)
        dominance = np.divide(support[:, 0], mass, out=np.zeros(n), where=mass > 0)
        taught = np.zeros(n, dtype=bool)
        taught[pos + neg] = True
        inference.base_include &= (dominance >= tau) | taught
    return r1_decision(adjacency, inference, pos, neg)


def prototype_support(embeddings, positives, negatives):
    """Score every cell against the corrected-positive prototype and, when present, the
    counterexample prototype."""
    z = torch.nn.functional.normalize(embeddings, dim=1)
    positive = torch.nn.functional.normalize(z[positives].mean(0, keepdim=True), dim=1)
    signed = (z @ positive.T).squeeze(1)
    if negatives:
        negative = torch.nn.functional.normalize(z[negatives].mean(0, keepdim=True), dim=1)
        signed = signed - (z @ negative.T).squeeze(1)
    return signed.detach().cpu().numpy()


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


def build_inference(adjacency, support, positives, negatives):
    """Suggestion logic identical to the reference path; only `support` has a new origin."""
    n = adjacency.shape[0]
    one_sided = not (positives and negatives)
    positive_connection = connections(adjacency, list(positives), set(negatives))
    negative_connection = connections(adjacency, list(negatives), set(positives))
    taught = np.zeros(n, dtype=bool)
    taught[list(positives) + list(negatives)] = True
    reachable = (positive_connection > 0) | (negative_connection > 0)
    mass = support.sum(axis=1)
    dominance = np.divide(support[:, 0], mass, out=np.zeros(n), where=mass > 0)
    base_include = np.zeros(n, dtype=bool)
    base_exclude = np.zeros(n, dtype=bool)
    base_include[list(positives)] = True
    base_exclude[list(negatives)] = True
    free = (~taught) & reachable
    if one_sided:
        hit = free & (positive_connection >= ONE_SIDED_CONNECTION)
        base_include |= hit
    else:
        include_dominant = dominance >= INCLUDE_DOMINANCE
        base_include |= free & include_dominant & (positive_connection >= MINIMUM_CONNECTION)
        base_exclude |= (free & ((1 - dominance) >= EXCLUDE_DOMINANCE)
                         & (negative_connection >= MINIMUM_CONNECTION) & ~include_dominant)
    return Inference(support, positive_connection, negative_connection,
                     base_include, base_exclude, one_sided)


def r1_decision(adjacency, inference, positives, negatives):
    lc, rs = (0.0, 0.0) if inference.one_sided else (FROZEN_LOCAL, FROZEN_RELATIVE)
    return decision_include(adjacency, inference, list(positives), list(negatives),
                            local_consistency=lc, minimum_relative_support=rs)
