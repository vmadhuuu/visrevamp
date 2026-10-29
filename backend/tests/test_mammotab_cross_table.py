from app.evaluation.mammotab_cross_table import _safe_mention, _simulate


def _row(target: str, table: str, truth: str):
    return {
        "target_id": target,
        "table_id": table,
        "representative_target_id": "a",
        "label_state": "labeled",
        "accepted_uris": [truth],
        "official_label": truth,
    }


def test_structural_safety_gate_blocks_generic_and_numeric_mentions():
    assert _safe_mention("paris")
    assert not _safe_mention("x")
    assert not _safe_mention("2016")


def test_simulated_transfer_uses_truth_only_after_group_selection():
    groups = {
        ("paris",): [
            _row("a", "table-1", "Q90"),
            _row("b", "table-2", "Q90"),
            _row("c", "table-3", "Q123"),
        ]
    }

    result = _simulate(groups, lambda members: len(members) == 3)
    final = result["curve"][-1]

    assert result["eligible_groups"] == 1
    assert final["annotations_reached"] == 3
    assert final["safely_covered_annotations"] == 2
    assert final["harmful_transfers"] == 1
