import pytest

from sim import metrics


def test_metrics_on_hand_built_twenty_annotation_corpus():
    # Twelve initial correct and eight initial errors. Five errors are repaired and two initially
    # correct annotations are damaged, leaving 15/20 correct.
    gold = [f"Q{i}" for i in range(20)]
    initial = gold[:12] + [f"WRONG{i}" for i in range(12, 20)]
    current = initial.copy()
    current[0] = "DAMAGED0"
    current[1] = "DAMAGED1"
    for index in range(12, 17):
        current[index] = gold[index]
    statuses = [
        "verified",
        "repaired",
        "preserved",
        "nil",
        "verified",
        "repaired",
        "preserved",
        "nil",
        "deferred",
        "deferred",
        "deferred",
        "touched",
        *(["untouched"] * 8),
    ]
    actions = [{"human_cost": value} for value in [1.0, 1.0, 0.5, 0.25]]
    calls = [{"call_type": "verify"}, {"call_type": "verify"}]

    assert metrics.benefit(initial, current, gold) == 5
    assert metrics.damage(initial, current, gold) == 2
    assert metrics.net_benefit(initial, current, gold) == 3
    assert metrics.trusted_coverage(statuses) == pytest.approx(8 / 20)
    assert metrics.unresolved(statuses) == 3
    assert metrics.human_effort(actions) == 2.75
    assert metrics.compute_cost(calls, {"verify": 1.5}) == 3.0
    assert metrics.accuracy(current, gold) == 15 / 20
    assert metrics.annotations_touched(statuses) == 12
    assert metrics.net_benefit_per_effort_unit(3, 2.75) == pytest.approx(3 / 2.75)


def test_affected_set_precision_recall():
    precision, recall = metrics.affected_set_precision_recall({1, 2, 3, 4}, {2, 3, 5})
    assert precision == 0.5
    assert recall == pytest.approx(2 / 3)


def test_paper_definitions_remain_verbatim():
    assert metrics.benefit.__doc__ == "benefit = count(incorrect in S0 AND correct in S)"
    assert metrics.damage.__doc__ == "damage = count(correct in S0 AND incorrect in S)"
    assert metrics.net_benefit.__doc__ == "net_benefit = benefit - damage"
    assert metrics.unresolved.__doc__ == "unresolved = count(status == deferred)"
    assert metrics.accuracy.__doc__ == "accuracy = fraction correct vs G"
    assert metrics.annotations_touched.__doc__ == "annotations_touched = count(status != untouched)"


def test_gold_free_projection_imports_and_runs_without_gold_columns():
    observations = {
        "current_prediction": ["Q1", "Q2", "NIL"],
        "system_disagreement": [0.0, 1.0, 1.0],
        "context_similarity": [1.0, 0.8, 0.3],
    }
    result = metrics.compute_consequence_facts(
        current_predictions=observations["current_prediction"],
        seed_current_prediction="Q1",
        proposed_correction="Q3",
        annotator_disagreements=observations["system_disagreement"],
        context_similarities=observations["context_similarity"],
        population_size=3,
        would_change_positions=[0, 1],
        current_authorized_include_positions=[0],
        authorized_include_positions=[0],
        explicitly_deferred_positions=[2],
        corpus_size=30,
        ai_calls=[{"call_type": "verify"}],
        compute_costs={"verify": 1.0},
    )

    assert result.would_change == metrics.MetricValue(2, "computed")
    assert result.divergent_label == metrics.MetricValue(1, "computed")
    assert result.nil_mismatch == metrics.MetricValue(0, "computed")
    assert result.annotator_disagree == metrics.MetricValue(1, "computed")
    assert result.trusted_coverage_current.count.value == 1
    assert result.trusted_coverage_projected.count.value == 2
    assert result.explicitly_deferred.value == 1
    assert result.unreviewed.value == 0
    assert result.trusted_coverage_corpus_projected.fraction.value == pytest.approx(2 / 30)


def test_sloppy_scope_visibly_changes_exact_boundary_evidence():
    common = {
        "current_predictions": ["Q-seed", "Q-unrelated", "NIL"],
        "seed_current_prediction": "Q-seed",
        "proposed_correction": "Q-new",
        "annotator_disagreements": [1.0, 0.0, 0.0],
        "context_similarities": [1.0, 0.08, 0.02],
        "population_size": 3,
        "authorized_include_positions": [0, 1, 2],
    }
    careful = metrics.compute_consequence_facts(would_change_positions=[0], **common)
    sloppy = metrics.compute_consequence_facts(would_change_positions=[0, 1, 2], **common)

    assert careful.divergent_label.value == 0
    assert sloppy.divergent_label.value == 2
    assert careful.similarity_spread.minimum.value == 1.0
    assert sloppy.similarity_spread.minimum.value == 0.02
