"""Consequence observations built exclusively from runtime source artifacts, never evaluation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# Kept identical to the offline observation contract; gold-bearing SimulationDataset is not used.
SOURCE_COLUMNS = (
    "target_id",
    "table_id",
    "row_index",
    "column_index",
    "raw_value",
    "normalized_value",
    "normalized_header",
    "row_context",
    "schema_context",
)
PREDICTION_COLUMNS = ("target_id", "predicted_entity_uri")
ALTERNATIVE_COLUMNS = ("target_id", "predicted_entity_uri", "status", "candidate_list")
GROUP_COLUMNS = ("target_id", "group_id", "safe_to_propagate", "context_homogeneity")


@dataclass(frozen=True)
class RuntimeObservations:
    observations: pd.DataFrame


def _candidate_features(value: object) -> tuple[int, float, float, float]:
    candidates = json.loads(value or "[]") if isinstance(value, str) else list(value or [])
    scores = sorted((float(item.get("ranker_score", 0.0)) for item in candidates), reverse=True)
    return (
        (
            len(scores),
            scores[0],
            scores[0] - scores[1] if len(scores) > 1 else scores[0],
            float(np.var(scores)),
        )
        if scores
        else (0, np.nan, np.nan, np.nan)
    )


def load_runtime_observations(root: Path) -> RuntimeObservations:
    base = pd.read_parquet(
        root / "benchmark/semtab-2025-round-1/targets.parquet", columns=list(SOURCE_COLUMNS)
    )
    predictions = pd.read_parquet(
        root / "external_baselines/adfr_grasp_published/predictions.parquet",
        columns=list(PREDICTION_COLUMNS),
    )
    ranker = pd.read_parquet(
        root
        / "annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623/predictions/part-ranker.parquet",
        columns=list(ALTERNATIVE_COLUMNS),
    )
    candidate_values = ranker["candidate_list"].map(_candidate_features)
    ranker[
        ["candidate_count", "top1_ranker_score", "ranker_margin", "candidate_score_variance"]
    ] = pd.DataFrame(candidate_values.tolist(), index=ranker.index)
    ranker = ranker.drop(columns="candidate_list").rename(
        columns={"predicted_entity_uri": "luna_predicted_entity_uri", "status": "luna_status"}
    )
    groups = pd.read_parquet(
        root / "external_baselines/adfr_grasp_published/groups.parquet", columns=list(GROUP_COLUMNS)
    ).rename(
        columns={
            "group_id": "grasp_group_id",
            "safe_to_propagate": "grasp_safe_to_propagate",
            "context_homogeneity": "grasp_context_homogeneity",
        }
    )
    frame = (
        base.merge(predictions, on="target_id", validate="one_to_one")
        .merge(ranker, on="target_id", validate="one_to_one")
        .merge(groups, on="target_id", validate="one_to_one")
    )
    frame["system_disagreement"] = frame["predicted_entity_uri"].ne(
        frame["luna_predicted_entity_uri"]
    )
    return RuntimeObservations(frame.sort_values("target_id").reset_index(drop=True))
