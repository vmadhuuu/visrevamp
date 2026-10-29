from copy import deepcopy

from app.evaluation.grasp_selective_evidence import (
    PolicyConfig,
    SimulationState,
    classify_critic_result,
    prepare_observable_pool,
    select_machine_case,
    simulate_selective_policy,
)


def _case(case_id: str, *, risk: float, prediction: str = "Q1") -> dict:
    suffix = case_id[-1]
    return {
        "case_id": case_id,
        "group_id": f"group-{suffix}",
        "representative_target_id": f"target-{suffix}",
        "representative_table_id": f"table-{suffix}",
        "normalized_mention": f"mention-{suffix}",
        "mention_shape": "word",
        "grasp_prediction_uri": prediction,
        "grasp_is_nil": prediction == "NIL",
        "learned_risk_score": risk,
        "heuristic_risk_score": risk,
        "proposed_boundary_size": 2,
        "boundary_target_ids": [f"target-{suffix}", f"member-{suffix}"],
        "member_table_ids": [f"table-{suffix}", f"neighbor-table-{suffix}"],
        "excluded_boundary_count": 0,
        "excluded_boundary_fraction": 0.0,
        "candidate_consistency": 1.0,
        "contextual_heterogeneity": 0.1,
        "mention_occurrences_all_tables": 2,
        "mention_table_count": 2,
        "group_size": 2,
        "group_table_count": 2,
        "predicted_candidate_rank_fraction": 0.1,
        "predicted_candidate_score": 0.9,
        "predicted_candidate_margin": 0.7,
        "predicted_candidate_missing": False,
        "surface_entity_similarity": 0.9,
        "surface_entity_similarity_missing": False,
        "predicted_context_agreement": 0.8,
        "predicted_context_agreement_missing": False,
        "neighbor_context_completeness": 1.0,
        "row_context": "context",
        "schema_context": "name | value",
        "normalized_header": "name",
        "raw_mention": f"Mention {suffix}",
        "split": "test",
        "representative_grasp_wrong": True,
        "repairable_boundary_error_count": 2,
        "harmful_transfer_count": 0,
        "official_label": "hidden-ground-truth",
        "luna_prediction_uri": "hidden-critic",
    }


def test_critic_conflict_classes_cover_entity_and_nil_directions():
    assert classify_critic_result("Q1", "Q1") == "same_prediction"
    assert classify_critic_result("Q1", "Q2") == "different_entity"
    assert classify_critic_result("Q1", "NIL") == "grasp_entity_luna_nil"
    assert classify_critic_result("NIL", "Q2") == "grasp_nil_luna_entity"


def test_observable_pool_excludes_ground_truth_and_hidden_critic():
    observable = prepare_observable_pool([_case("case-a", risk=0.8)])[0]

    assert "representative_grasp_wrong" not in observable
    assert "repairable_boundary_error_count" not in observable
    assert "official_label" not in observable
    assert "luna_prediction_uri" not in observable


def test_machine_selection_is_invariant_to_outcome_and_hidden_critic_mutation():
    cases = [_case("case-a", risk=0.9), _case("case-b", risk=0.1)]
    config = PolicyConfig("risk", 1, 0, 0, 0, 0, 0, 0)
    first_pool = prepare_observable_pool(cases)
    first = select_machine_case(first_pool, config, SimulationState())

    mutated = deepcopy(cases)
    for case in mutated:
        case["representative_grasp_wrong"] = not case["representative_grasp_wrong"]
        case["repairable_boundary_error_count"] = 0
        case["luna_prediction_uri"] = "Q999"
    second_pool = prepare_observable_pool(mutated)
    second = select_machine_case(second_pool, config, SimulationState())

    assert first is not None and second is not None
    assert first[0]["case_id"] == second[0]["case_id"] == "case-a"


def test_selective_simulation_spends_both_budgets_and_reveals_only_checked_cases():
    cases = [_case("case-a", risk=0.9), _case("case-b", risk=0.7), _case("case-c", risk=0.2)]
    observable = prepare_observable_pool(cases)
    outcomes = {case["case_id"]: case for case in cases}
    hidden = {
        "target-a": {
            "predicted_entity_uri": "Q2",
            "predicted_entity_label": "critic A",
            "annotation_source": "luna",
            "status": "predicted",
        },
        "target-b": {
            "predicted_entity_uri": "Q1",
            "predicted_entity_label": "critic B",
            "annotation_source": "luna",
            "status": "predicted",
        },
        "target-c": {
            "predicted_entity_uri": "Q3",
            "predicted_entity_label": "critic C",
            "annotation_source": "luna",
            "status": "predicted",
        },
    }
    config = PolicyConfig(
        "risk",
        1,
        0,
        0,
        0,
        0,
        0,
        0,
        escalation_threshold=0.2,
    )

    result, machine_trace, human_trace = simulate_selective_policy(
        observable,
        outcomes,
        hidden,
        {"luna": 0.01},
        config,
        machine_budget=2,
        human_budget=1,
    )

    assert result["machine_checks_used"] == 2
    assert result["human_decisions_made"] == 1
    assert result["remaining_machine_budget"] == 0
    assert result["remaining_human_budget"] == 0
    assert len(machine_trace) == 2
    assert len(human_trace) == 1
    assert {row["critic_prediction_uri_revealed"] for row in machine_trace} == {"Q1", "Q2"}
    assert all("critic_prediction_uri_revealed" in row for row in machine_trace)
    assert all("critic_prediction_uri_revealed" not in case for case in observable)
    assert human_trace[0]["case_id"] == "case-a"
    assert human_trace[0]["total_errors_fixed"] == 2
