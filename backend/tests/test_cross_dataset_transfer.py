from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from app.evaluation.cross_dataset_transfer import (
    PATTERNS,
    _pattern_flags,
    build_transfer_artifacts,
)


def test_candidate_ambiguity_is_runtime_only() -> None:
    case = {
        "cell_value": "Ford",
        "candidate_count": 3,
        "candidate_margin": 0.01,
        "original_prediction": "http://www.wikidata.org/entity/Q1",
        "neighbor_context_completeness": 1,
    }
    assert "ambiguous_or_homonymous_surface" in _pattern_flags(case)
    assert "official_label" not in PATTERNS["ambiguous_or_homonymous_surface"]["runtime_evidence"]


def test_missing_candidates_support_abstention_not_fabrication() -> None:
    case = {
        "cell_value": "unknown",
        "candidate_count": 0,
        "original_prediction": "NIL",
        "neighbor_context_completeness": 1,
    }
    flags = _pattern_flags(case)
    assert "missing_unsuitable_or_outdated_candidate" in flags
    assert "nil_or_insufficient_evidence" in flags
    actions = PATTERNS["missing_unsuitable_or_outdated_candidate"]["actions"]
    assert "abstain or defer" in actions


def test_contextual_exception_never_implies_shared_correction() -> None:
    actions = PATTERNS["recurring_pattern_with_contextual_exceptions"]["actions"]
    assert "include or exclude from a repair boundary" in actions
    assert "targeted reannotation" not in actions


def test_local_frozen_case_inventory_reconciles(tmp_path: Path) -> None:
    repository = Path(__file__).resolve().parents[2]
    summary = build_transfer_artifacts(repository, tmp_path)
    assert summary["case_count"] == 222
    assert summary["dataset_counts"] == {
        "MAmmoTab25": 116,
        "BioDivTab": 99,
        "Tough Tables": 7,
    }
    prevalence = list(csv.DictReader((tmp_path / "pattern_prevalence.csv").open()))
    denominators = {
        row["dataset"]: int(row["available_evaluated_cases"])
        for row in prevalence
        if row["pattern_id"] == "ambiguous_or_homonymous_surface"
    }
    assert denominators == {"MAmmoTab25": 116, "BioDivTab": 95, "Tough Tables": 7}
    freeze = json.loads((tmp_path / "freeze_manifest.json").read_text())
    assert freeze["r2_labels_or_outcomes_used"] is False
    assert "runtime_feature_freeze.json" in freeze["artifacts"]
    assert "targeting_and_metrics_freeze.json" in freeze["artifacts"]
    for filename, expected_hash in freeze["artifacts"].items():
        assert hashlib.sha256((tmp_path / filename).read_bytes()).hexdigest() == expected_hash
    feature_contract = json.loads((tmp_path / "runtime_feature_freeze.json").read_text())
    assert "official_label" in feature_contract["prohibited_features"]
