from app.evaluation.grasp_published import _independent_groups


def _row(target_id: str, *, raw: str, context: str, prediction: str, table: str = "t1"):
    return {
        "target_id": target_id,
        "table_id": table,
        "column_index": 0,
        "raw_value": raw,
        "normalized_value": raw.casefold(),
        "normalized_header": "name",
        "schema_context": "name|country",
        "row_context": context,
        "predicted_entity_uri": prediction,
    }


def test_grasp_groups_are_context_aware_and_independent():
    groups, stats = _independent_groups(
        [
            _row("a", raw="Paris", context="France capital", prediction="Q90"),
            _row("b", raw="Paris", context="France capital city", prediction="Q90"),
            _row("c", raw="Paris", context="Texas small town", prediction="Q16555"),
        ]
    )
    by_target = {row["target_id"]: row for row in groups}

    assert by_target["a"]["group_id"] == by_target["b"]["group_id"]
    assert by_target["c"]["group_id"] != by_target["a"]["group_id"]
    assert stats["luna_group_ids_used"] is False


def test_grasp_propagation_gate_blocks_unsafe_mentions_and_disagreement():
    groups, stats = _independent_groups(
        [
            _row("a", raw="X", context="same context", prediction="Q1"),
            _row("b", raw="X", context="same context", prediction="Q2"),
        ]
    )

    assert all(not row["safe_to_propagate"] for row in groups)
    assert all(row["safe_member_count"] == 1 for row in groups)
    assert stats["blocked_reason_counts"]["generic token"] == 1
    assert stats["blocked_reason_counts"]["independent prediction disagreement"] == 1
