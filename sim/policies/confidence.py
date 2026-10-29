"""Descending label-blind risk order, equivalent to ascending predicted confidence."""

import numpy as np
import pandas as pd

from .risk_score import label_blind_risk, label_blind_risk_legacy


def confidence_order(frame: pd.DataFrame, missing_candidate_default: float) -> np.ndarray:
    risk = label_blind_risk(frame, missing_candidate_default)
    return np.lexsort((frame["target_id"].to_numpy(), -risk))


def legacy_confidence_order(frame: pd.DataFrame, missing_candidate_default: float) -> np.ndarray:
    """Return the pre-fix label-blind ordering used for the fairness comparison."""
    risk = label_blind_risk_legacy(frame, missing_candidate_default)
    return np.lexsort((frame["target_id"].to_numpy(), -risk))
