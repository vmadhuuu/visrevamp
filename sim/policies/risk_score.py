"""Strong label-blind error-risk baseline.

The primary signal is GRASP/Luna disagreement. Candidate support contributes the complement of
the top-1 ranker score and the complement of the top1-minus-top2 margin. Missing candidates use a
configurable default for both candidate terms. The over-link-aware term is strictly label-blind:
for a non-NIL GRASP prediction it combines a Luna NIL prediction, Luna unresolved status, and an
empty candidate set. This term makes predicted-entity-to-NIL mistakes reachable without observing
gold. The fixed weighted score is a review priority, not a calibrated probability.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sim.loaders.mammotab25 import require_policy_columns

RISK_COLUMNS = require_policy_columns(
    [
        "system_disagreement", "top1_ranker_score", "ranker_margin", "candidate_count",
        "predicted_entity_uri", "luna_predicted_entity_uri", "luna_status",
    ]
)


def label_blind_risk_legacy(frame: pd.DataFrame, missing_candidate_default: float) -> np.ndarray:
    """Pre-fix scorer retained only for the required before/after analysis."""
    values = frame.loc[:, RISK_COLUMNS]
    missing = values["candidate_count"].eq(0)
    top = values["top1_ranker_score"].clip(0, 1).fillna(1 - missing_candidate_default)
    margin = values["ranker_margin"].clip(0, 1).fillna(1 - missing_candidate_default)
    candidate_risk = np.where(missing, missing_candidate_default, 0.55 * (1 - top) + 0.45 * (1 - margin))
    return np.clip(0.68 * values["system_disagreement"].astype(float).to_numpy() + 0.32 * candidate_risk, 0, 1)


def label_blind_risk(frame: pd.DataFrame, missing_candidate_default: float) -> np.ndarray:
    values = frame.loc[:, RISK_COLUMNS]
    base = label_blind_risk_legacy(frame, missing_candidate_default)
    current_non_nil = values["predicted_entity_uri"].ne("NIL").astype(float).to_numpy()
    luna_nil = values["luna_predicted_entity_uri"].eq("NIL").astype(float).to_numpy()
    luna_unresolved = values["luna_status"].ne("predicted").astype(float).to_numpy()
    missing = values["candidate_count"].eq(0).astype(float).to_numpy()
    over_link_likeness = current_non_nil * (0.50 * luna_nil + 0.30 * luna_unresolved + 0.20 * missing)
    return np.clip(base + 0.20 * over_link_likeness, 0, 1)
