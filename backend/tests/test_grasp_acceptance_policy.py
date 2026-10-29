import csv
import json
from pathlib import Path

import pyarrow.parquet as pq

from app.evaluation.grasp_acceptance_policy import run_acceptance_policy_analysis


def test_frozen_acceptance_policy_analysis_reconciles_and_is_reproducible(tmp_path: Path):
    data_root = Path("data/mammotab25")
    output = tmp_path / "acceptance"
    result = run_acceptance_policy_analysis(
        data_root,
        data_root / "analysis/grasp-agentic-repair-pilot-v1",
        data_root / "analysis/grasp-verification-risk-v1",
        output,
        bootstrap_samples=100,
    )

    assert result["known_findings_reproduced"] is True
    validation = json.loads((output / "validation.json").read_text())
    assert validation["frozen_test_annotations"] == 5_635
    assert validation["risky_region_original_errors"] == 86
    assert validation["risky_region_original_correct"] == 30
    assert validation["targeted_verifier_missing_or_mismatched_ids"] == 0
    assert validation["all_immutable_findings_reproduced"] is True

    canonical = pq.read_table(output / "canonical_annotations.parquet")
    assert canonical.num_rows == 116
    assert len(set(canonical.column("target_id").to_pylist())) == 116

    with (output / "policy_summary.csv").open(newline="") as handle:
        policies = {row["policy_id"]: row for row in csv.DictReader(handle)}
    assert int(policies["accept_first_pass"]["errors_repaired"]) == 9
    assert int(policies["accept_first_pass"]["correct_annotations_damaged"]) == 1
    assert int(policies["accept_complete_verifier"]["errors_repaired"]) == 18
    assert int(policies["accept_complete_verifier"]["correct_annotations_damaged"]) == 5
    assert int(policies["agreement_preserve"]["net_error_reduction"]) == 8


def test_repeated_run_produces_identical_machine_readable_summaries(tmp_path: Path):
    data_root = Path("data/mammotab25")
    outputs = [tmp_path / "first", tmp_path / "second"]
    for output in outputs:
        run_acceptance_policy_analysis(
            data_root,
            data_root / "analysis/grasp-agentic-repair-pilot-v1",
            data_root / "analysis/grasp-verification-risk-v1",
            output,
            bootstrap_samples=50,
        )

    for filename in (
        "policy_summary.csv",
        "policy_summary.json",
        "frontier.json",
        "validation.json",
    ):
        assert (outputs[0] / filename).read_bytes() == (outputs[1] / filename).read_bytes()
