from app.evaluation.grasp_hierarchical_compiler import (
    _boundary_case,
    _context_similarity,
    _scope_evaluation,
    construct_scopes,
)


def _row(target: str, *, mention: str = "Paris", correct: bool = False) -> dict:
    return {
        "target_id": target,
        "table_id": f"table-{target}",
        "normalized_value": mention.casefold(),
        "normalized_header": "city",
        "schema_context": "city | country",
        "row_context": f"{mention} | France",
        "expected_role": "place",
        "header_role": "place",
        "structure": "geographic_or_administrative",
        "grasp_uri": "Q-wrong",
        "phase1_boundary": ["seed", "member"],
        "phase1_case_id": "case-1",
        "correct": correct,
        "label_state": "labeled",
        "accepted_uris": ["Q-correct"],
        "official_label": "Q-correct",
        "ambiguity_band": "high",
        "risk_score": 0.8,
    }


def test_shared_scope_construction_contains_nested_cell_similarity_and_context():
    seed = _row("seed")
    member = _row("member")

    scopes = construct_scopes(seed, [seed, member], [], [])

    assert {scope.scope_type for scope in scopes} == {
        "cell_only",
        "current_similarity",
        "exact_context",
        "recurring_contextual_pattern",
    }
    assert all(scope.seed_target_id == "seed" for scope in scopes)


def test_scope_evaluation_separates_fixed_and_harmful_changes():
    seed = _row("seed")
    member = _row("member")
    initially_correct = _row("correct", correct=True)
    initially_correct["grasp_uri"] = "Q-correct"
    scope = next(
        scope
        for scope in construct_scopes(seed, [seed, member, initially_correct], [], [])
        if scope.scope_type == "exact_context"
    )
    evaluation = _scope_evaluation(
        scope, {row["target_id"]: row for row in [seed, member, initially_correct]}
    )

    assert evaluation["errors_fixed"] == 2
    assert evaluation["harmful"] == 0
    assert evaluation["precision"] == 1.0


def test_boundary_selection_uses_observable_context_not_labels():
    seed = _row("seed")
    close = _row("close")
    far = _row("far")
    far["row_context"] = "Berlin | Germany"
    far["correct"] = True
    scope = next(
        scope
        for scope in construct_scopes(seed, [seed, close, far], [], [])
        if scope.scope_type == "exact_context"
    )

    selected = _boundary_case(
        scope,
        seed,
        {row["target_id"]: row for row in [seed, close, far]},
        {"seed"},
    )

    assert selected is far
    assert _context_similarity(seed, far) < _context_similarity(seed, close)
