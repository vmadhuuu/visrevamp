from __future__ import annotations

import csv
import inspect
import json
from pathlib import Path

import pytest

import app.datasets.wikidatatables2024_r2 as r2
from app.datasets.wikidatatables2024_r2 import (
    audit_gold_reconciliation,
    build_components,
    prepare_label_blind_study,
    stable_target_id,
    validate_candidate_evidence,
)


def _write_csv(path: Path, rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)


def test_prepare_is_label_blind_and_maps_header_based_rows(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        r2,
        "SPLIT_QUOTAS",
        {"pilot": 1, "development": 1, "calibration": 1, "final_test": 1},
    )
    root = tmp_path / "Test"
    _write_csv(root / "tables" / "T1.csv", [["col0", "col1"], ["Alpha", "1"], ["Beta", "2"]])
    _write_csv(root / "tables" / "T2.csv", [["col0", "col1"], ["Gamma", "3"]])
    targets = [["T1", "1", "0"], ["T2", "1", "0"]]
    for index in range(2):
        table_id = f"X{index:05d}"
        _write_csv(root / "tables" / f"{table_id}.csv", [["col0"], [f"value-{index}"]])
        targets.append([table_id, "1", "0"])
    _write_csv(root / "targets" / "cea_targets.csv", targets)

    output = tmp_path / "output"
    manifest = prepare_label_blind_study(root, output)

    assert "gold" not in inspect.signature(prepare_label_blind_study).parameters
    assert manifest["labels_loaded_by_prepare"] is False
    assert manifest["sampled_target_count"] == 4
    assert manifest["luna_request_count"] == 1
    assert manifest["coordinate_contract"]["internal_row_transform"] == "external_row_index - 1"
    assert manifest["target_source"]["out_of_bounds_coordinates"] == 0
    rows = list(csv.DictReader((output / "r2_sampled_coordinate_manifest.csv").open()))
    assert len(rows) == 4
    assert all(row["label_present"] == "False" for row in rows)
    assert len({row["target_id"] for row in rows}) == 4
    assert len({row["component_id"] for row in rows}) == 4
    component_splits: dict[str, set[str]] = {}
    for row in rows:
        component_splits.setdefault(row["component_id"], set()).add(row["split"])
    assert all(len(splits) == 1 for splits in component_splits.values())
    frozen = json.loads((output / "r2_label_blind_manifest.json").read_text())
    assert frozen["request_payload_status"].startswith("not executable")
    assert frozen["candidate_evidence_contract"]["gold_conditioning_permitted"] is False


def test_gold_reconciliation_is_separate_and_structural(tmp_path: Path) -> None:
    targets = tmp_path / "targets.csv"
    gold = tmp_path / "gold.csv"
    _write_csv(targets, [["T", "1", "0"]])
    _write_csv(gold, [["T", "1", "0", "http://www.wikidata.org/entity/Q1"]])
    result = audit_gold_reconciliation(targets, gold)
    assert result["evaluation_only"] is True
    assert result["target_minus_gold"] == 0
    assert result["gold_minus_target"] == 0


def test_stable_target_id_uses_internal_coordinate() -> None:
    assert stable_target_id("T", 0, 1) == stable_target_id("T", 0, 1)
    assert stable_target_id("T", 0, 1) != stable_target_id("T", 1, 0)


def test_candidate_contract_accepts_existing_wikidata_shape_and_rejects_missing_fields() -> None:
    candidate = {
        "uri": "http://www.wikidata.org/entity/Q42",
        "label": "Douglas Adams",
        "description": "English writer",
        "aliases": ["DNA"],
        "types": ["human"],
        "retrieval_score": 0.9,
    }
    validate_candidate_evidence([candidate])
    candidate.pop("types")
    with pytest.raises(ValueError, match="types"):
        validate_candidate_evidence([candidate])


def test_r1_overlap_marks_component_as_prior_exposure(tmp_path: Path) -> None:
    tables = tmp_path / "tables"
    _write_csv(tables / "R2A.csv", [["header"], ["value"]])
    _write_csv(tables / "R2B.csv", [["header"], ["other"]])
    overlap = tmp_path / "r1_overlap.csv"
    _write_csv(
        overlap,
        [
            ["r2_table_id", "r1_table_id", "r1_fold", "match_type"],
            ["R2A", "R1A", "r1_test", "exact"],
        ],
    )

    rows, summary = build_components(tables, r1_overlap_csv=overlap)
    by_table = {row["table_id"]: row for row in rows}
    assert by_table["R2A"]["r1_exact_match_table_ids"] == ["r1_test:R1A"]
    assert by_table["R2A"]["prior_exposure_excluded"] is True
    assert by_table["R2B"]["prior_exposure_excluded"] is False
    assert summary["r1_exact_match_tables"] == 1
