"""Transactional in-memory actions and append-only decision logging."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

from .cost import CostModel
from .metrics import affected_set_precision_recall
from .oracle import OracleReviewer


@dataclass
class SimulationState:
    initial: np.ndarray
    gold: np.ndarray
    current: np.ndarray = field(init=False)
    statuses: np.ndarray = field(init=False)
    decision_log: list[dict[str, object]] = field(default_factory=list)
    action_counts: Counter[str] = field(default_factory=Counter)
    human_spent: float = 0.0
    compute_spent: float = 0.0

    def __post_init__(self) -> None:
        self.current = self.initial.copy()
        self.statuses = np.full(len(self.initial), "untouched", dtype=object)


class Actions:
    def __init__(self, state: SimulationState, oracle: OracleReviewer, costs: CostModel) -> None:
        self.state, self.oracle, self.costs = state, oracle, costs

    def _log(self, action: str, target: int, human_cost: float, status: str, **extra: object) -> None:
        self.state.human_spent += human_cost
        self.state.action_counts[action] += 1
        self.state.decision_log.append(
            {
                "action": action,
                "target": int(target),
                "cost": float(human_cost),
                "human_cost": float(human_cost),
                "resulting_status": status,
                "timestamp_index": len(self.state.decision_log),
                **extra,
            }
        )

    def inspect(self, index: int) -> str:
        decision = self.oracle.inspect(index)
        self.state.statuses[index] = "inspected"
        self._log("inspect", index, self.costs.action("inspect"), "inspected", decision=decision)
        return decision

    def repair(
        self,
        index: int,
        correction: str,
        scope: Iterable[int],
        population: Iterable[int],
        *,
        scope_name: str,
        k: int = 0,
    ) -> tuple[float, float]:
        affected = np.asarray(sorted(set(scope)), dtype=int)
        population = np.asarray(list(population), dtype=int)
        gold_scope = population[self.state.gold[population] == correction]
        precision, recall = affected_set_precision_recall(affected, gold_scope)
        self.state.current[affected] = correction
        self.state.statuses[affected] = "repaired"
        if correction == "NIL":
            self.state.action_counts["scoped_nil_repair"] += 1
        cost = self.costs.action("repair_authorize", k=k)
        self._log(
            "repair", index, cost, "repaired", correction=correction, scope=scope_name,
            affected_count=len(affected), affected_precision=precision,
            affected_recall=recall, teaching_k=int(k),
            nil_correction=correction == "NIL",
        )
        return precision, recall

    def verify(self, index: int, *, p_correct: float, rng: np.random.Generator) -> str:
        correct = bool(rng.random() < p_correct)
        if correct:
            prediction = str(self.state.gold[index])
        else:
            current = str(self.state.current[index])
            prediction = "NIL" if current != "NIL" else "http://www.wikidata.org/entity/Q0"
            if prediction == self.state.gold[index]:
                prediction = "http://www.wikidata.org/entity/Q0"
        # Verification is a proposal/signal. It never changes the authoritative annotation until
        # a reviewer inspects and authorizes the resulting action.
        self.state.statuses[index] = "touched"
        cost = self.costs.call("verify")
        self.state.compute_spent += cost
        self.state.action_counts["verify"] += 1
        self.state.decision_log.append(
            {
                "action": "verify", "target": int(index), "cost": 0.0, "human_cost": 0.0,
                "compute_cost": cost, "resulting_status": "touched",
                "timestamp_index": len(self.state.decision_log), "prediction": prediction,
            }
        )
        return prediction

    def preserve(self, index: int) -> None:
        self.state.statuses[index] = "preserved"
        self._log("preserve", index, self.costs.action("preserve"), "preserved")

    def nil(self, index: int) -> None:
        self.state.current[index] = "NIL"
        self.state.statuses[index] = "nil"
        self._log("nil", index, self.costs.action("nil"), "nil")

    def defer(self, index: int) -> None:
        self.state.statuses[index] = "deferred"
        self._log("defer", index, self.costs.action("defer"), "deferred")
