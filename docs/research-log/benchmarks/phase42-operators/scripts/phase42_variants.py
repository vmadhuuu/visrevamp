"""Phase 42 alternatives: gated, heterophily-aware and multi-track propagation.

Every alternative reuses the frozen graph, the frozen reviewer evidence and the frozen
decision gates. Only the support computation (and, for the gated variant, the edge weights)
changes, so differences are attributable to the propagation operator.

Motivation:
  * gated   - selective message passing: estimate whether an edge should propagate at all
              (Rong et al. DropEdge ICLR 2020; Zheng et al. learned edge sparsification).
  * signed  - heterophily-aware separation of compatible and incompatible neighbours via a
              signed Laplacian (Kunegis et al. SDM 2010; Zhu et al. H2GCN NeurIPS 2020;
              Chien et al. GPR-GNN ICLR 2021 for sign-free coefficients).
  * twotrack- multi-track adaptive-order propagation: positive and negative mass are kept on
              separate tracks across hops and recombined with coefficients learned on
              development, rather than assuming every connected node shares the repair.
"""
import numpy as np
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from phase42_methods import Inference, connections, poisson_support, run_inference

CHANNELS = ("semantic", "schema", "candidate", "prediction", "lexical")
HOPS = 4


def edge_features(entry):
    """Per-edge signals available at runtime. No gold, no population identity."""
    weight = entry["data"].astype(np.float64)
    columns = [weight] + [entry["channels"][name].astype(np.float64) for name in CHANNELS]
    return np.column_stack(columns)


class EdgeCompatibility:
    """P(two endpoints share a gold entity), trained on development edges only."""

    def fit(self, entries, max_edges=400_000, seed=0):
        X = np.vstack([edge_features(e) for e in entries])
        y = np.concatenate([e["edge_compatible"] for e in entries]).astype(int)
        if len(y) > max_edges:
            pick = np.random.default_rng(seed).choice(len(y), max_edges, replace=False)
            X, y = X[pick], y[pick]
        self.scaler = StandardScaler().fit(X)
        self.model = LogisticRegression(max_iter=2000, C=1.0).fit(self.scaler.transform(X), y)
        self.base_rate = float(y.mean())
        return self

    def predict(self, entry):
        features = edge_features(entry)
        if not len(features):                      # a population with no surviving edges
            return np.zeros(0)
        return self.model.predict_proba(self.scaler.transform(features))[:, 1]


def _rebuild(entry, data):
    n = len(entry["ids"])
    return sparse.csr_matrix((data, entry["indices"], entry["indptr"]), shape=(n, n))


def gated_inference(entry, adjacency, positives, negatives, compatibility, *, tau, mode):
    """Selective message passing: block or down-weight edges unlikely to carry the repair."""
    probability = compatibility.predict(entry)
    factor = (probability >= tau).astype(np.float64) if mode == "hard" else probability
    gated = _rebuild(entry, adjacency.data * factor)
    return run_inference(gated, positives, negatives), gated


def signed_inference(entry, adjacency, positives, negatives, compatibility, *, scale):
    """Heterophily-aware: compatible neighbours attract, incompatible ones repel.

    The signed Laplacian D_bar - A_signed with D_bar = diag(sum |A_signed|) stays positive
    semi-definite, so the mean-zero Poisson solve is unchanged apart from the operator.
    Reachability still comes from the unsigned graph, so this isolates the support change.
    """
    probability = compatibility.predict(entry)
    signed_data = adjacency.data * np.clip(scale * (2.0 * probability - 1.0), -1.0, 1.0)
    signed = _rebuild(entry, signed_data)
    degrees = np.asarray(abs(signed).sum(axis=1)).ravel()
    laplacian = sparse.diags(degrees) - signed
    positive_connection = connections(adjacency, positives, set(negatives))
    negative_connection = connections(adjacency, negatives, set(positives))
    if not (positives and negatives):
        return run_inference(adjacency, positives, negatives)
    support = poisson_support(signed, positives, negatives, laplacian)
    return _suggestions(support, positive_connection, negative_connection,
                        positives, negatives, len(entry["ids"]))


def _suggestions(support, positive_connection, negative_connection, positives, negatives,
                 count, include_dominance=0.90, exclude_dominance=0.85,
                 minimum_connection=0.60):
    taught = np.zeros(count, dtype=bool)
    taught[positives + negatives] = True
    reachable = (positive_connection > 0) | (negative_connection > 0)
    mass = support.sum(axis=1)
    dominance = np.divide(support[:, 0], mass, out=np.zeros(count), where=mass > 0)
    base_include = np.zeros(count, dtype=bool)
    base_exclude = np.zeros(count, dtype=bool)
    base_include[positives] = True
    base_exclude[negatives] = True
    free = (~taught) & reachable
    include_dominant = dominance >= include_dominance
    base_include |= free & include_dominant & (positive_connection >= minimum_connection)
    base_exclude |= (free & ((1 - dominance) >= exclude_dominance)
                     & (negative_connection >= minimum_connection) & ~include_dominant)
    return Inference(support, positive_connection, negative_connection,
                     base_include, base_exclude, False)


def hop_features(adjacency, positives, negatives):
    """Separate positive and negative mass at each hop -- the multi-track representation."""
    count = adjacency.shape[0]
    degrees = np.asarray(adjacency.sum(axis=1)).ravel()
    inverse = np.divide(1.0, degrees, out=np.zeros_like(degrees), where=degrees > 0)
    transition = sparse.diags(inverse) @ adjacency
    tracks = []
    for seeds in (positives, negatives):
        vector = np.zeros(count)
        if seeds:
            vector[seeds] = 1.0
        for _ in range(HOPS):
            vector = transition @ vector
            tracks.append(vector.copy())
    return np.column_stack(tracks)


class TwoTrackPropagation:
    """Adaptive-order recombination of the two tracks, coefficients learned on development."""

    def fit(self, samples, labels, seed=0):
        X, y = np.vstack(samples), np.concatenate(labels).astype(int)
        self.scaler = StandardScaler().fit(X)
        self.model = LogisticRegression(max_iter=2000, C=1.0).fit(self.scaler.transform(X), y)
        return self

    def infer(self, adjacency, positives, negatives):
        count = adjacency.shape[0]
        probability = self.model.predict_proba(
            self.scaler.transform(hop_features(adjacency, positives, negatives)))[:, 1]
        support = np.column_stack([probability, 1.0 - probability])
        support[positives] = (1.0, 0.0)
        support[negatives] = (0.0, 1.0)
        positive_connection = connections(adjacency, positives, set(negatives))
        negative_connection = connections(adjacency, negatives, set(positives))
        return support, positive_connection, negative_connection, count
