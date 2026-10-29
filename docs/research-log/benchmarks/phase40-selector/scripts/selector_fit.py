"""Fit a pre-review population selector on development, freeze, evaluate on held-out.

No gold labels, realized yield or oracle net benefit are used as ranking features.
Gold enters only through the target y_net during development fitting, and through
the evaluation itself.
"""
import json
import numpy as np
from pathlib import Path
from sklearn.ensemble import GradientBoostingRegressor, GradientBoostingClassifier
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).parent
RNG = np.random.default_rng(20260924)
PERMUTATIONS = 2000
BUDGETS = [2, 4, 6, 10, 20, 30, 50]          # judgments
K_VALUES = [b // 2 for b in BUDGETS]          # populations opened (2 judgments each)

FAMILIES = {
    "structure": ["size", "log_size", "n_tables", "tables_per_cell", "n_headers",
                  "n_columns", "headers_per_cell"],
    "prediction_diversity": ["pred_distinct", "pred_distinct_ratio", "pred_entropy",
                             "pred_dominant_share", "pred_nil_rate"],
    "grasp_safety": ["ctx_homogeneity_mean", "ctx_homogeneity_min", "ctx_homogeneity_std",
                     "pred_agreement_mean", "pred_agreement_min", "safe_to_propagate_rate",
                     "group_size_mean", "group_size_max", "blast_radius_mean",
                     "excluded_mean", "reason_numeric", "reason_short", "reason_dispersion"],
    "surface": ["mention_len", "mention_is_numeric", "mention_n_tokens"],
    "graph": ["graph_nodes", "graph_components", "graph_largest_comp_frac", "graph_density",
              "graph_deg_mean", "graph_deg_min", "graph_w_mean", "graph_w_min",
              "graph_w_std", "graph_isolated_frac"],
}


def matrix(rows, names):
    out = np.zeros((len(rows), len(names)), dtype=float)
    for i, row in enumerate(rows):
        for j, name in enumerate(names):
            value = row.get(name)
            out[i, j] = 0.0 if value is None else float(value)
    return out


def cumulative_net(rows, order, k_values):
    """Realized net benefit after opening the first k populations in `order`."""
    nets = np.array([rows[i]["y_net"] for i in order], dtype=float)
    cumulative = np.cumsum(nets)
    return {k: float(cumulative[min(k, len(cumulative)) - 1]) for k in k_values}


def rank_by(rows, scores):
    """Descending by score; ties broken deterministically by mention, never by gold."""
    keys = [(-float(s), rows[i]["mention"]) for i, s in enumerate(scores)]
    return sorted(range(len(rows)), key=lambda i: keys[i])


def random_curve(rows, k_values, permutations=PERMUTATIONS):
    nets = np.array([r["y_net"] for r in rows], dtype=float)
    n = len(nets)
    draws = {k: np.empty(permutations) for k in k_values}
    for p in range(permutations):
        perm = RNG.permutation(n)
        cumulative = np.cumsum(nets[perm])
        for k in k_values:
            draws[k][p] = cumulative[min(k, n) - 1]
    summary = {}
    for k in k_values:
        d = draws[k]
        summary[k] = {
            "mean": float(d.mean()),
            "sd": float(d.std(ddof=1)),
            "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
        }
    return summary


# ---------------------------------------------------------------- learned model

class ExpectedRepairUtility:
    """P(a repair region exists) x E[net | it exists].

    Two interpretable stages rather than one regressor on a spiky, zero-inflated
    target. Both stages see identical features.
    """

    def __init__(self, kind="gbm", seed=0):
        self.kind = kind
        self.seed = seed

    def fit(self, X, y):
        self.scaler = StandardScaler().fit(X)
        Xs = self.scaler.transform(X)
        has = (y > 0).astype(int)
        if self.kind == "gbm":
            self.clf = GradientBoostingClassifier(
                n_estimators=200, max_depth=3, learning_rate=0.05,
                subsample=0.8, random_state=self.seed)
            self.reg = GradientBoostingRegressor(
                n_estimators=200, max_depth=3, learning_rate=0.05,
                subsample=0.8, random_state=self.seed)
        else:
            self.clf = LogisticRegression(max_iter=2000, C=1.0)
            self.reg = Ridge(alpha=1.0)
        self.clf.fit(Xs, has)
        positive = y > 0
        if positive.sum() >= 10:
            self.reg.fit(Xs[positive], np.log1p(y[positive]))
            self.has_reg = True
        else:
            self.has_reg = False
            self.fallback = float(np.expm1(np.log1p(y[positive]).mean())) if positive.any() else 0.0
        return self

    def predict(self, X):
        Xs = self.scaler.transform(X)
        p = self.clf.predict_proba(Xs)[:, 1]
        if self.has_reg:
            magnitude = np.expm1(np.clip(self.reg.predict(Xs), 0.0, 6.0))
        else:
            magnitude = np.full(len(Xs), self.fallback)
        return p * magnitude


class SingleStage:
    def __init__(self, kind="ridge"):
        self.kind = kind

    def fit(self, X, y):
        self.scaler = StandardScaler().fit(X)
        Xs = self.scaler.transform(X)
        self.model = (Ridge(alpha=1.0) if self.kind == "ridge"
                      else GradientBoostingRegressor(n_estimators=200, max_depth=3,
                                                     learning_rate=0.05, subsample=0.8,
                                                     random_state=0))
        self.model.fit(Xs, np.log1p(np.clip(y, 0, None)))
        return self

    def predict(self, X):
        return self.model.predict(self.scaler.transform(X))


def dev_cv_score(rows, names, factory, folds=5):
    """Mean out-of-fold cumulative net at the 3-5 opportunity regime, on development."""
    X = matrix(rows, names)
    y = np.array([r["y_net"] for r in rows], dtype=float)
    kf = KFold(n_splits=folds, shuffle=True, random_state=7)
    scores = []
    for train_idx, test_idx in kf.split(X):
        model = factory().fit(X[train_idx], y[train_idx])
        fold_rows = [rows[i] for i in test_idx]
        order = rank_by(fold_rows, model.predict(X[test_idx]))
        curve = cumulative_net(fold_rows, order, [3, 5])
        scores.append((curve[3] + curve[5]) / 2.0)
    return float(np.mean(scores)), scores
