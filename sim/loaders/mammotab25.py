"""Whitelisted, offline MAmmoTab25 loader.

Policies receive only ``observations``. Gold and gold-derived fields are held in private arrays on
``SimulationDataset`` and are exposed to the oracle/metrics through explicit methods. This makes
the policy boundary structural rather than relying on callers to remember forbidden names.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = ROOT / "backend/data/mammotab25"
EVALUATED = DATA_ROOT / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
GROUPS = DATA_ROOT / "external_baselines/adfr_grasp_published/groups.parquet"
RANKER = DATA_ROOT / (
    "annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623/predictions/part-ranker.parquet"
)
LEARNED = DATA_ROOT / "analysis/grasp-verification-risk-v1/pattern_features.parquet"
PILOT = DATA_ROOT / "analysis/grasp-agentic-repair-pilot-v1/evaluation_joined.parquet"

BANNED_COLUMNS = frozenset(
    {
        "learned_risk_score",
        "correct",
        "luna_correct",
        "official_label",
        "accepted_uris",
        "label_state",
        "gold_decision",
        "initial_correct",
        "representative_grasp_wrong",
        "boundary_error_count",
        "repairable_boundary_error_count",
        "harmful_transfer_count",
        "representative_oracle_evaluation_only",
    }
)

POLICY_COLUMNS = (
    "target_id",
    "table_id",
    "row_index",
    "column_index",
    "raw_value",
    "normalized_value",
    "normalized_header",
    "row_context",
    "schema_context",
    "predicted_entity_uri",
    "luna_predicted_entity_uri",
    "luna_status",
    "system_disagreement",
    "candidate_count",
    "top1_ranker_score",
    "ranker_margin",
    "candidate_score_variance",
    "grasp_group_id",
    "grasp_safe_to_propagate",
    "grasp_context_homogeneity",
)


class PolicyView(pd.DataFrame):
    """A DataFrame that raises immediately when policy code requests a banned column."""

    @property
    def _constructor(self):  # type: ignore[no-untyped-def]
        return PolicyView

    def __getitem__(self, key):  # type: ignore[no-untyped-def]
        requested = {key} if isinstance(key, str) else set(key) if isinstance(key, (list, tuple)) else set()
        forbidden = requested & BANNED_COLUMNS
        if forbidden:
            raise PermissionError(f"Gold-derived columns are unavailable to policies: {sorted(forbidden)}")
        return super().__getitem__(key)


@dataclass(frozen=True)
class SimulationDataset:
    name: str
    observations: PolicyView
    _gold: np.ndarray
    _initial: np.ndarray
    _learned_ceiling: np.ndarray
    calibration: dict[str, object]

    def gold_for_oracle(self) -> np.ndarray:
        return self._gold.copy()

    def initial_for_metrics(self) -> np.ndarray:
        return self._initial.copy()

    def learned_ceiling_for_plotting(self) -> np.ndarray:
        return self._learned_ceiling.copy()


def _candidate_features(value: object) -> tuple[int, float, float, float]:
    candidates = json.loads(value or "[]") if isinstance(value, str) else list(value or [])
    scores = sorted((float(item.get("ranker_score", 0.0)) for item in candidates), reverse=True)
    if not scores:
        return 0, np.nan, np.nan, np.nan
    margin = scores[0] - scores[1] if len(scores) > 1 else scores[0]
    return len(scores), scores[0], margin, float(np.var(scores))


def _assert_policy_whitelist(frame: pd.DataFrame) -> None:
    extras = set(frame.columns) - set(POLICY_COLUMNS)
    missing = set(POLICY_COLUMNS) - set(frame.columns)
    if extras or missing or set(frame.columns) & BANNED_COLUMNS:
        raise ValueError(f"Invalid policy view; extra={sorted(extras)}, missing={sorted(missing)}")


def load(*, limit: int | None = None) -> SimulationDataset:
    """Load MAmmoTab25 through the convention-based loader interface."""
    source_columns = [
        "target_id", "table_id", "row_index", "column_index", "raw_value",
        "normalized_value", "normalized_header", "row_context", "schema_context",
        "predicted_entity_uri", "luna_predicted_entity_uri", "luna_status",
        "system_disagreement", "accepted_uris", "label_state",
    ]
    base = pd.read_parquet(EVALUATED, columns=source_columns).sort_values("target_id").reset_index(drop=True)
    ranker = pd.read_parquet(RANKER, columns=["target_id", "candidate_list"])
    features = ranker["candidate_list"].map(_candidate_features)
    ranker[["candidate_count", "top1_ranker_score", "ranker_margin", "candidate_score_variance"]] = pd.DataFrame(
        features.tolist(), index=ranker.index
    )
    groups = pd.read_parquet(
        GROUPS,
        columns=["target_id", "group_id", "safe_to_propagate", "context_homogeneity"],
    ).rename(
        columns={
            "group_id": "grasp_group_id",
            "safe_to_propagate": "grasp_safe_to_propagate",
            "context_homogeneity": "grasp_context_homogeneity",
        }
    )
    learned = pd.read_parquet(LEARNED, columns=["group_id", "learned_risk_score"])
    merged = base.merge(ranker.drop(columns="candidate_list"), on="target_id", validate="one_to_one")
    merged = merged.merge(groups, on="target_id", validate="one_to_one")
    gold = np.where(
        merged["label_state"].eq("NIL"),
        "NIL",
        merged["accepted_uris"].map(lambda values: values[0] if len(values) else "NIL"),
    ).astype(object)
    initial = merged["predicted_entity_uri"].to_numpy(dtype=object, copy=True)
    ceiling_by_group = learned.set_index("group_id")["learned_risk_score"]
    ceiling = merged["grasp_group_id"].map(ceiling_by_group).fillna(0.0).to_numpy(float)
    observations = PolicyView(merged.loc[:, POLICY_COLUMNS].copy())
    _assert_policy_whitelist(observations)
    if limit is not None:
        observations = PolicyView(observations.iloc[:limit].reset_index(drop=True))
        gold, initial, ceiling = gold[:limit], initial[:limit], ceiling[:limit]
    pilot = pd.read_parquet(PILOT, columns=["arm", "final_correctness"])
    random_control = pilot.loc[pilot["arm"].eq("random_first_pass"), "final_correctness"]
    calibration = {
        "source": str(PILOT.relative_to(ROOT)),
        "arm": "random_first_pass",
        "sample_size": len(random_control),
        "correct": int(random_control.sum()),
        "p_strong_correct": float(random_control.mean()),
    }
    return SimulationDataset("mammotab25", observations, gold, initial, ceiling, calibration)


def require_policy_columns(columns: Iterable[str]) -> tuple[str, ...]:
    """Validate columns requested by policy/scorer code."""
    requested = tuple(columns)
    forbidden = set(requested) & BANNED_COLUMNS
    unknown = set(requested) - set(POLICY_COLUMNS)
    if forbidden:
        raise PermissionError(f"Gold-derived columns are unavailable to policies: {sorted(forbidden)}")
    if unknown:
        raise KeyError(f"Columns are not in the policy whitelist: {sorted(unknown)}")
    return requested
