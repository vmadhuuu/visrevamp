from __future__ import annotations

import csv
from pathlib import Path

import pytest

from app.evaluation.wikidatatables2024_r2_unblock import (
    assert_runtime_label_isolation,
    audit_r1_overlap,
    build_pilot_context_readiness,
    resolve_oversized_buckets,
)


def _write(path: Path, rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)


def test_runtime_root_rejects_visible_gold(tmp_path: Path) -> None:
    _write(tmp_path / "tables" / "T.csv", [["h"], ["v"]])
    _write(tmp_path / "targets" / "cea_targets.csv", [["T", "1", "0"]])
    assert_runtime_label_isolation(tmp_path)
    _write(tmp_path / "gt" / "cea_gt.csv", [["T", "1", "0", "Q1"]])
    with pytest.raises(PermissionError, match="labels"):
        assert_runtime_label_isolation(tmp_path)


def test_r1_overlap_detects_exact_without_labels(tmp_path: Path) -> None:
    r2 = tmp_path / "r2"
    r1 = tmp_path / "r1"
    _write(r2 / "A.csv", [["h"], ["same"]])
    _write(r1 / "B.csv", [["different header"], ["same"]])
    rows, summary = audit_r1_overlap(r2, [("r1_test", r1)])
    assert len(rows) == 1
    assert rows[0]["match_type"] == "exact"
    assert summary["labels_used"] is False


def test_oversized_padding_bucket_is_resolved_not_compared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.evaluation.wikidatatables2024_r2_unblock as unblock

    monkeypatch.setattr(unblock, "MAX_LSH_BUCKET", 1)
    tables = tmp_path / "tables"
    _write(tables / "A.csv", [["h1", "h2"], ["a", ""]])
    _write(tables / "B.csv", [["h1", "h2"], ["b", ""]])
    components = tmp_path / "components.csv"
    _write(
        components,
        [
            ["table_id", "component_id"],
            ["A", "cmp-a"],
            ["B", "cmp-b"],
        ],
    )
    sampled = tmp_path / "sampled.csv"
    _write(
        sampled,
        [
            ["table_id", "component_id", "split"],
            ["A", "cmp-a", "pilot"],
            ["B", "cmp-b", "development"],
        ],
    )
    buckets, assignments, summary = resolve_oversized_buckets(tables, components, sampled)
    assert buckets
    assert assignments
    assert summary["unresolved_bucket_count"] == 0


def test_pilot_context_readiness_is_target_complete_but_not_fake_candidate_evidence(
    tmp_path: Path,
) -> None:
    runtime = tmp_path / "runtime"
    _write(runtime / "tables" / "T.csv", [["h"], ["value"]])
    _write(runtime / "targets" / "cea_targets.csv", [["T", "1", "0"]])
    sampled = tmp_path / "sampled.csv"
    _write(
        sampled,
        [
            [
                "target_id",
                "split",
                "table_id",
                "component_id",
                "external_row_index",
                "row_index",
                "column_index",
                "raw_value",
            ],
            ["target-1", "pilot", "T", "cmp-1", "1", "0", "0", "value"],
        ],
    )
    result = build_pilot_context_readiness(runtime, sampled, tmp_path / "context.jsonl")
    assert result["pilot_targets"] == 1
    assert result["prediction_slots"] == 1
    assert result["targets_with_candidate_evidence"] == 0
    assert result["payload_generated"] is False
