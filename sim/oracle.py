"""Deterministic simulated reviewer backed by held-out gold decisions."""

from __future__ import annotations

import numpy as np


class OracleReviewer:
    def __init__(
        self,
        gold: np.ndarray,
        *,
        seed: int,
        cannot_decide_rate: float = 0.0,
        reviewer_error_rate: float = 0.0,
    ) -> None:
        self._gold = np.asarray(gold, dtype=object)
        self._rng = np.random.default_rng(seed)
        self._cannot = float(cannot_decide_rate)
        self._error = float(reviewer_error_rate)
        self._decisions: dict[int, str] = {}
        self._alternatives = np.unique(self._gold)

    def inspect(self, index: int) -> str:
        """Return exactly one stable decision for an inspected annotation."""
        if index in self._decisions:
            return self._decisions[index]
        if self._rng.random() < self._cannot:
            decision = "cannot decide"
        else:
            decision = str(self._gold[index])
            if self._rng.random() < self._error:
                alternatives = self._alternatives[self._alternatives != decision]
                decision = str(self._rng.choice(alternatives))
        self._decisions[index] = decision
        return decision
