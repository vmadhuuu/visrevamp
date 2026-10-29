"""Phase 41: feedback-conditioned population selection.

OBSERVABILITY CONTRACT. Opening a population costs 2 judgments and reveals exactly
what the simulated reviewer interaction reveals:
  * wrong        - whether the inspected prediction was wrong (a session formed)
  * region_size  - how many cells the authorized repair changed
  * entity       - the reviewer-supplied replacement URI
It does NOT reveal helped / hurt / net, which require gold on every affected cell.
Those remain evaluation-only. Nothing about unopened populations is revealed.
"""
import numpy as np
from sklearn.ensemble import GradientBoostingRegressor
from selector_fit import ExpectedRepairUtility, FAMILIES, matrix

ALL_FEATURES = [n for fam in FAMILIES.values() for n in fam]


class StaticModels:
    """The frozen Phase 40 utility model plus an observable-signal expectation model.

    Both are fit on development only. The region model predicts an OBSERVABLE
    quantity (repair-region size), so a deployed system could fit it the same way.
    """

    def __init__(self, dev_rows):
        X = matrix(dev_rows, ALL_FEATURES)
        y_net = np.array([r["y_net"] for r in dev_rows], dtype=float)
        self.utility = ExpectedRepairUtility("gbm", seed=0).fit(X, y_net)
        self.scaler = self.utility.scaler
        Xs = self.scaler.transform(X)
        region = np.log1p(np.array([r["y_changed"] for r in dev_rows], dtype=float))
        self.region = GradientBoostingRegressor(n_estimators=200, max_depth=3,
                                                learning_rate=0.05, subsample=0.8,
                                                random_state=0).fit(Xs, region)

    def score(self, rows):
        return self.utility.predict(matrix(rows, ALL_FEATURES))

    def p_wrong(self, rows):
        Xs = self.scaler.transform(matrix(rows, ALL_FEATURES))
        return self.utility.clf.predict_proba(Xs)[:, 1]

    def expected_region(self, rows):
        return self.region.predict(self.scaler.transform(matrix(rows, ALL_FEATURES)))

    def standardize(self, rows):
        return self.scaler.transform(matrix(rows, ALL_FEATURES))


def neighbour_order(Z):
    """Indices of every other population, nearest first, in standardized space."""
    sq = (Z ** 2).sum(1)
    d2 = sq[:, None] + sq[None, :] - 2.0 * (Z @ Z.T)
    np.fill_diagonal(d2, np.inf)
    return np.argsort(d2, axis=1)


def weights_from_order(order, n_neighbors):
    """Binary k-nearest-neighbour weights, one row per population."""
    n = len(order)
    W = np.zeros((n, n))
    rows = np.repeat(np.arange(n), n_neighbors)
    W[rows, order[:, :n_neighbors].ravel()] = 1.0
    return W


def simulate(rows, static_score, W, p_wrong, expected_region, k, alpha, signal):
    """Greedy sequential selection with feedback reranking.

    alpha = 0 reproduces the static policy exactly. Returns the chosen order and,
    for diagnostics, the static-only order so reranking can be measured.
    """
    n = len(rows)
    wrong = np.array([1.0 if r["y_has_session"] else 0.0 for r in rows])
    region = np.log1p(np.array([r["y_changed"] for r in rows], dtype=float))

    adjust = np.zeros(n)
    weight_mass = np.zeros(n)
    opened, chosen = np.zeros(n, dtype=bool), []
    for _ in range(min(k, n)):
        score = static_score + (alpha * adjust / np.maximum(weight_mass, 1.0))
        score = np.where(opened, -np.inf, score)
        pick = int(np.argmax(score))
        chosen.append(pick)
        opened[pick] = True
        # ---- observe only what the reviewer would observe, then propagate credit
        residual = 0.0
        if signal in ("wrong", "both"):
            residual += wrong[pick] - p_wrong[pick]
        if signal in ("region", "both"):
            residual += region[pick] - expected_region[pick]
        adjust += W[pick] * residual
        weight_mass += W[pick]
    return chosen


def realized(rows, order, k_values):
    net = np.array([rows[i]["y_net"] for i in order], dtype=float)
    cum = np.cumsum(net)
    return {k: float(cum[min(k, len(cum)) - 1]) for k in k_values}
