from app.evaluation.grasp_diagnostic_repair import (
    DiagnosticRule,
    _result_metrics,
    construct_diagnostic_proposals,
)


def _row(target: str, *, correct: bool = False) -> dict:
    return {
        "target_id": target,
        "table_id": f"table-{target}",
        "raw_value": "ABC",
        "normalized_value": "abc",
        "normalized_header": "party",
        "schema_context": "party | country",
        "row_context": "ABC | France",
        "expected_role": "organization",
        "predicted_role": "place",
        "header_role": "organization",
        "structure": "organizational",
        "mechanism_hint": "organization_or_party_confusion",
        "mention_shape": "acronym",
        "ambiguity_band": "high",
        "grasp_uri": "Q-wrong",
        "grasp_is_nil": False,
        "phase1_boundary": ["seed", "member"],
        "phase1_case_id": "case-1",
        "correct": correct,
        "label_state": "labeled",
        "accepted_uris": ["Q-correct"],
        "official_label": "Q-correct",
        "component_id": "component-1",
        "candidates": [
            {
                "uri": "Q-correct",
                "label": "ABC",
                "description": "political organization in France",
                "aliases": [],
                "ranker_score": 0.9,
                "ranker_signals": {},
            }
        ],
    }


def _rule(intervention: str) -> DiagnosticRule:
    return DiagnosticRule(
        policy_id=f"policy-{intervention}",
        intervention=intervention,
        conditions=(("mechanism_hint", "organization_or_party_confusion"),),
        action="select_context_compatible_candidate"
        if intervention == "candidate_policy_repair"
        else None,
        mechanism="organization_or_party_confusion",
        train_support=20,
        train_error_rate=0.8,
        validation_support=5,
        validation_error_rate=0.8,
        validation_action_precision=1.0 if intervention == "candidate_policy_repair" else None,
        validation_errors_fixed=4,
        validation_counterexample_ids=("validation-counterexample",),
        explanation="test rule",
    )


def test_candidate_policy_uses_each_rows_cached_candidate_not_seed_label():
    seed = _row("seed")
    member = _row("member")
    member["candidates"][0]["uri"] = "Q-member-correct"
    member["accepted_uris"] = ["Q-member-correct"]
    member["official_label"] = "Q-member-correct"

    proposal = next(
        proposal
        for proposal in construct_diagnostic_proposals(
            seed,
            [seed, member],
            [_rule("candidate_policy_repair")],
            exact_threshold=0.0,
        )
        if proposal.intervention == "candidate_policy_repair"
    )

    assert proposal.member_actions["seed"] == "Q-correct"
    assert proposal.member_actions["member"] == "Q-member-correct"


def test_quarantine_proposal_never_assigns_a_replacement_label():
    seed = _row("seed")
    member = _row("member")

    proposal = next(
        proposal
        for proposal in construct_diagnostic_proposals(
            seed, [seed, member], [_rule("quarantine")], exact_threshold=0.0
        )
        if proposal.intervention == "quarantine"
    )

    assert proposal.members == ["seed", "member"]
    assert proposal.member_actions == {}


def test_exact_context_is_suppressed_below_validation_threshold():
    seed = _row("seed")
    member = _row("member")
    member["row_context"] = "different context"

    proposals = construct_diagnostic_proposals(seed, [seed, member], [], exact_threshold=0.99)

    assert all(proposal.intervention != "exact_context_correction" for proposal in proposals)


def test_metrics_separate_correction_from_risk_containment():
    direct = _row("direct")
    contained = _row("contained")
    correct_quarantined = _row("correct", correct=True)
    correct_quarantined["grasp_uri"] = "Q-correct"

    result, _outcomes = _result_metrics(
        "diagnostic_repair_planner",
        2,
        [direct, contained, correct_quarantined],
        {"direct"},
        {"direct"},
        {},
        {},
        {"contained": "quarantine", "correct": "quarantine"},
        [],
        [],
    )

    assert result["total_errors_corrected"] == 1
    assert result["wrong_annotations_prevented_from_automatic_trust"] == 1
    assert result["correct_annotations_unnecessarily_quarantined"] == 1
    assert result["risk_containment_is_not_accuracy_improvement"] is True
