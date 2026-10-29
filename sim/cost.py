"""Config-driven reviewer-effort and AI-computation accounting."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class CostModel:
    reviewer: dict[str, float]
    compute: dict[str, float]

    @classmethod
    def from_yaml(cls, path: str | Path) -> CostModel:
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        return cls(
            {key: float(value) for key, value in payload["reviewer"].items()},
            {key: float(value) for key, value in payload["compute"].items()},
        )

    def action(self, name: str, *, k: int = 0, include_inspect: bool = False) -> float:
        cost = self.reviewer[name]
        if include_inspect:
            cost += self.reviewer["inspect"]
        if name == "repair_authorize" and k:
            cost += k * (
                self.reviewer["boundary_example"] + self.reviewer["boundary_counterexample"]
            )
        return float(cost)

    def call(self, call_type: str) -> float:
        return float(self.compute[call_type])
