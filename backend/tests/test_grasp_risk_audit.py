import pyarrow as pa
import pyarrow.parquet as pq

from app.evaluation.grasp_risk_audit import (
    MODEL_FEATURES,
    _heuristic_risk,
    attach_evaluation_labels,
    build_leakage_resistant_splits,
    build_observable_cases,
)


def _row(
    target_id: str,
    *,
    table_id: str,
    mention: str,
    group_id: str,
    prediction: str,
    representative: bool = True,
    group_size: int = 1,
    safe: bool = False,
):
    candidate = {
        "uri": prediction,
        "label": mention,
        "aliases": [],
        "description": "matching entity",
        "types": [],
        "ranker_score": 0.9,
        "semantic_similarity": 0.7,
    }
    return {
        "target_id": target_id,
        "table_id": table_id,
        "row_index": 0,
        "column_index": 0,
        "predicted_entity_uri": prediction,
        "raw_value": mention,
        "normalized_value": mention.casefold(),
        "normalized_header": "name",
        "row_context": "France | capital",
        "schema_context": "name | country",
        "caption": "Cities",
        "values": [mention, "France"],
        "row_count": 1,
        "column_count": 2,
        "group_id": group_id,
        "group_size": group_size,
        "representative_target_id": target_id if representative else "a",
        "is_representative": representative,
        "context_similarity": 1.0,
        "context_homogeneity": 0.9,
        "prediction_agreement": 1.0,
        "safe_to_propagate": safe,
        "safe_member_count": group_size if safe else 1,
        "excluded_member_count": 0 if safe else group_size - 1,
        "safety_reasons": "[]",
        "candidate_list": __import__("json").dumps([candidate]),
    }


def test_primary_observable_features_exclude_ground_truth_and_annotator_disagreement():
    cases = build_observable_cases(
        [_row("a", table_id="t1", mention="Paris", group_id="g1", prediction="Q90")]
    )

    assert len(cases) == 1
    assert set(MODEL_FEATURES) <= cases[0].keys()
    assert "correct" not in cases[0]
    assert "official_label" not in cases[0]
    assert "system_disagreement" not in cases[0]


def test_split_components_prevent_table_and_normalized_pattern_leakage():
    rows = [
        _row("a", table_id="t1", mention="Paris", group_id="g1", prediction="Q90"),
        _row("b", table_id="t2", mention="Paris", group_id="g2", prediction="Q90"),
        _row("c", table_id="t3", mention="Rome", group_id="g3", prediction="Q220"),
        _row("d", table_id="t4", mention="Berlin", group_id="g4", prediction="Q64"),
    ]
    cases = build_observable_cases(rows)
    assignments, definition = build_leakage_resistant_splits(rows, cases)

    assert assignments[cases[0]["case_id"]] == assignments[cases[1]["case_id"]]
    assert definition["leakage_checks"]["table_overlap"] == 0
    assert definition["leakage_checks"]["normalized_pattern_overlap"] == 0


def test_ground_truth_labels_measure_repairable_and_harmful_boundary_members(tmp_path):
    case = {
        "representative_target_id": "a",
        "grasp_prediction_uri": "wrong",
        "member_target_ids": ["a", "b", "c"],
        "member_prediction_uris": ["wrong", "wrong", "Q3"],
        "boundary_target_ids": ["a", "b", "c"],
    }
    truth_path = tmp_path / "truth.parquet"
    pq.write_table(
        pa.Table.from_pylist(
            [
                {
                    "target_id": "a",
                    "official_label": "Q1",
                    "accepted_uris": ["Q1"],
                    "label_state": "labeled",
                },
                {
                    "target_id": "b",
                    "official_label": "Q1",
                    "accepted_uris": ["Q1"],
                    "label_state": "labeled",
                },
                {
                    "target_id": "c",
                    "official_label": "Q3",
                    "accepted_uris": ["Q3"],
                    "label_state": "labeled",
                },
            ]
        ),
        truth_path,
    )

    attach_evaluation_labels([case], truth_path)

    assert case["representative_grasp_wrong"] is True
    assert case["boundary_error_count"] == 2
    assert case["repairable_boundary_error_count"] == 2
    assert case["harmful_transfer_count"] == 1


def test_heuristic_score_ignores_post_verification_fields():
    case = build_observable_cases(
        [_row("a", table_id="t1", mention="Paris", group_id="g1", prediction="Q90")]
    )[0]
    score, reasons = _heuristic_risk(case)
    case["representative_grasp_wrong"] = not bool(score)
    case["official_label"] = "hidden"

    mutated_score, mutated_reasons = _heuristic_risk(case)

    assert score == mutated_score
    assert reasons == mutated_reasons
