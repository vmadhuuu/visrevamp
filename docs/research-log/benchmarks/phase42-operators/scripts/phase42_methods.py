"""Phase 42: propagation operators, reimplemented over the cached graphs.

The baseline path is a faithful transcription of app/boundary_graph/inference.py and
refinement.py at the Phase 36 frozen operating point. It is validated against the known
full-corpus result (923 sessions, net 2803) before any alternative is trusted.
"""
import heapq
import math
from dataclasses import dataclass

import numpy as np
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
