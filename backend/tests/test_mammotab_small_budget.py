from app.evaluation.mammotab_small_budget import (
    AdaptiveState,
    _adaptive_multipliers,
    _revised_score,
)


def _case():
    return {
        "observable_risk": 0.6,
        "context_homogeneity": 0.9,
        "candidate_agreement": 1.0,
        "boundary_safety": 1.0,
        "proposed_blast_radius": 4,
        "table_count": 3,
        "risk_class": "disagreement",
    }


def test_revised_score_has_no_ground_truth_dependency():
    case = _case()
    score, components = _revised_score(case)
    case["official_label"] = "Q-hidden"
    case["correct"] = False

    mutated_score, mutated_components = _revised_score(case)

    assert score == mutated_score
    assert components == mutated_components


def test_adaptive_multiplier_uses_only_previously_revealed_outcomes():
    state = AdaptiveState()
    initial = _adaptive_multipliers(_case(), state)
    state.reviewed["disagreement"] = 1
    state.representative_errors["disagreement"] = 1
    state.propagated_total["disagreement"] = 3
    state.propagated_correct["disagreement"] = 2
    updated = _adaptive_multipliers(_case(), state)

    assert initial == (1.0, 1.0)
    assert updated != initial
