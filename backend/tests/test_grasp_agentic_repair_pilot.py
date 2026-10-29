from app.evaluation.grasp_agentic_repair_pilot import (
    _build_input,
    _confirmatory_components,
    _reconciliation,
    _request_payload,
    validate_agent_decision,
)


def test_repair_input_whitelists_retrieved_candidate_uris():
    row = {
        "target_id": "target-1",
        "table_id": "table-1",
        "row_index": 0,
        "column_index": 1,
        "raw_value": "Paris",
        "column_name": "City",
        "normalized_header": "city",
        "row_context": "Paris | France",
        "schema_context": "city | country",
        "expected_role": "place",
        "predicted_entity_label": "Paris",
        "grasp_uri": "Q90",
        "predicted_role": "place",
        "grasp_is_nil": False,
        "candidates": [
            {
                "uri": "Q90",
                "label": "Paris",
                "description": "capital of France",
                "aliases": [],
                "types": ["city"],
                "ranker_score": 0.9,
            }
        ],
    }

    payload = _build_input(
        row,
        {"policy_id": "quarantine-1"},
        {
            "table-1": {
                "page_topic": "French cities",
                "caption": "",
                "column_headers": ["Country", "City"],
            }
        },
        {("table-1", 0): ["France", "Paris"]},
    )

    assert payload["allowed_candidate_uris"] == ["Q90"]
    assert payload["context"]["page_topic"] == "French cities"
    assert "official_label" not in payload
    request = _request_payload("target-1", payload)
    assert request["body"]["max_output_tokens"] == 500
    assert request["body"]["text"]["format"]["strict"] is True
    invalid = validate_agent_decision(
        payload,
        {
            "decision": "select_candidate",
            "selected_uri": "Q-invented",
        },
    )
    assert invalid == {
        "decision": "unresolved",
        "selected_uri": None,
        "valid": False,
    }


def test_confirmatory_selection_keeps_whole_components():
    rows = [
        {"target_id": "a1", "component_id": "a"},
        {"target_id": "a2", "component_id": "a"},
        {"target_id": "b1", "component_id": "b"},
        {"target_id": "c1", "component_id": "c"},
    ]
    split = _confirmatory_components(rows, {row["target_id"] for row in rows})

    selected = set(split["component_ids"])
    assert selected
    assert split["annotation_count"] == sum(row["component_id"] in selected for row in rows)


def test_reconciliation_explains_gated_and_ungated_exact_context():
    seeds = [f"target-{index}" for index in range(15)]
    phase26 = {
        "regions": {
            "test": {
                "shared_seed_stream": seeds,
                "results": {
                    "exact_context": {
                        "15": {
                            "human_decisions_used": 15,
                            "direct_errors_fixed": 7,
                            "propagated_errors_fixed": 10,
                            "harmful_changes": 0,
                        }
                    }
                },
            }
        }
    }
    phase27 = {
        "regions": {
            "test": {
                "target_count": 5635,
                "shared_seed_stream": seeds,
                "results": {
                    "exact_context": {
                        "15": {
                            "human_decisions_used": 15,
                            "incorrect_annotations_directly_corrected": 7,
                            "incorrect_annotations_corrected_through_exact_propagation": 0,
                            "errors_corrected_through_candidate_policy_repair": 0,
                            "harmful_automated_changes": 0,
                        }
                    },
                    "diagnostic_repair_planner": {
                        "15": {
                            "human_decisions_used": 15,
                            "incorrect_annotations_directly_corrected": 7,
                            "incorrect_annotations_corrected_through_exact_propagation": 0,
                            "errors_corrected_through_candidate_policy_repair": 0,
                            "wrong_annotations_prevented_from_automatic_trust": 86,
                            "correct_annotations_unnecessarily_quarantined": 30,
                            "harmful_automated_changes": 0,
                            "trusted_set_coverage": 1 - 116 / 5635,
                        }
                    },
                },
            }
        }
    }

    reconciliation = _reconciliation(phase26, phase27)

    assert reconciliation["same_seed_stream_first_15"] is True
    assert reconciliation["quarantine_coverage_reconciliation"]["matches"] is True
    assert "ungated" in reconciliation["why_17_vs_7"]
