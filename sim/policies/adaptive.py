"""Count-adaptive, label-blind risk × repair-value policy.

``P(error)`` starts from the deployable disagreement/candidate risk score. For every normalized
mention, v1 maintains counts of reviewed cases, approved repairs, discovered exceptions, and
abstentions. Its multiplier is ``(1 + exceptions) / (1 + reviewed + approved_repairs)``;
approved repairs lower residual error priority, exceptions raise it, and abstentions are recorded
as missing evidence without being treated as either success or failure.

Expected scope precision is label-blind. It is a clipped fixed estimator using only: TF-IDF
seed-to-population similarity spread, variance of candidate ranker scores, GRASP/Luna disagreement
rate in the population, and ``log1p(population size)``. Specifically it subtracts 0.30 × context
spread, 0.20 × normalized candidate variance, 0.25 × disagreement rate, and 0.15 × normalized log
size from 0.98. This deliberately represents the observed leverage/safety tension and is labeled
an uncalibrated estimator. ``repair_value = population size × expected_precision``. Candidate
actions are ranked by expected net benefit per reviewer-effort unit; a bounded compute budget may
fund one verification before the corresponding human inspection.
"""

from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from .risk_score import label_blind_risk


class AdaptivePolicy:
    def __init__(self, frame: pd.DataFrame, scopes, missing_candidate_default: float) -> None:
        self.frame, self.scopes = frame, scopes
        self.base_risk = label_blind_risk(frame, missing_candidate_default)
        self.reviewed: Counter[str] = Counter()
        self.repairs: Counter[str] = Counter()
        self.exceptions: Counter[str] = Counter()
        self.abstentions: Counter[str] = Counter()
        self.expected_precision: dict[str, float] = {}
        self.population_size: dict[str, int] = {}
        for mention, indices in scopes.populations.items():
            population = frame.loc[indices]
            centroid = scopes.text[indices].mean(axis=0)
            similarities = np.asarray(scopes.text[indices] @ centroid.T).ravel()
            spread = float(np.std(similarities))
            candidate_variance = float(population["candidate_score_variance"].fillna(0).mean())
            normalized_variance = min(1.0, candidate_variance * 8)
            disagreement = float(population["system_disagreement"].mean())
            size = len(indices)
            size_term = min(1.0, np.log1p(size) / np.log1p(561))
            precision = np.clip(
                0.98 - 0.30 * spread - 0.20 * normalized_variance
                - 0.25 * disagreement - 0.15 * size_term,
                0.05, 0.99,
            )
            self.expected_precision[str(mention)] = float(precision)
            self.population_size[str(mention)] = size
        self._base_value = np.asarray(
            [
                self.base_risk[index]
                * self.population_size[str(mention)]
                * self.expected_precision[str(mention)]
                / 2.0
                for index, mention in enumerate(self.frame["normalized_value"])
            ]
        )
        self._static_order = np.lexsort((self.frame["target_id"].to_numpy(), -self._base_value))

    def fresh(self) -> AdaptivePolicy:
        clone = object.__new__(AdaptivePolicy)
        clone.frame, clone.scopes = self.frame, self.scopes
        clone.base_risk = self.base_risk
        clone.expected_precision = self.expected_precision
        clone.population_size = self.population_size
        clone._base_value, clone._static_order = self._base_value, self._static_order
        clone.reviewed, clone.repairs = Counter(), Counter()
        clone.exceptions, clone.abstentions = Counter(), Counter()
        return clone

    def scores(self, indices: np.ndarray | None = None) -> np.ndarray:
        indices = np.arange(len(self.frame)) if indices is None else indices
        output = np.empty(len(indices), dtype=float)
        for position, index in enumerate(indices):
            mention_value = self.frame.at[int(index), "normalized_value"]
            mention = str(mention_value)
            multiplier = (1 + self.exceptions[mention]) / (
                1 + self.reviewed[mention] + self.repairs[mention]
            )
            output[position] = self._base_value[index] * multiplier
        return output

    def choose(self, available: np.ndarray) -> int | None:
        # Re-rank a bounded label-blind frontier so count updates matter without rescoring the
        # entire 84,907-row corpus after every small-budget decision.
        indices = self._static_order[available[self._static_order]][:2048]
        if not len(indices):
            return None
        scores = self.scores(indices)
        return int(indices[np.lexsort((self.frame.loc[indices, "target_id"].to_numpy(), -scores))[0]])

    def update(self, index: int, *, outcome: str, exception: bool = False) -> None:
        mention = str(self.frame.at[index, "normalized_value"])
        self.reviewed[mention] += 1
        if outcome == "repair":
            self.repairs[mention] += 1
        elif outcome == "abstain":
            self.abstentions[mention] += 1
        if exception:
            self.exceptions[mention] += 1
