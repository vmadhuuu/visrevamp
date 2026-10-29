import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pytest
from test_boundary_graph import case
from test_boundary_inference import graph_with_edges, infer

from app.boundary_graph.refinement import (
    DecisionConfig,
    decision_config,
    decision_masks,
    infer_governed_boundary,
    margin_gate_mask,
    prepare_decision_evidence,
    refine_boundary,
)
from app.real_data.margin_baseline import runtime_margin_features, strongest_example_margin
from app.schemas import AnnotationCase, BoundaryInference, BoundaryProposalRequest


def evidence_fixture(
    tmp_path,
    edges=None,
    count=3,
    positive=None,
    negative=None,
    margin=None,
    config=DecisionConfig(),
):
    graph = graph_with_edges(
        tmp_path, count, edges if edges is not None else [(0, 1, 0.95), (1, 2, 0.95)]
    )
    base = infer(graph, positive if positive is not None else ["case-0000"], negative)
    return graph, prepare_decision_evidence(graph, base, margin=margin, config=config)


def margin_rows(
    labels=("likely_include", "likely_include", "likely_include"),
    positive=0.8,
    negative=None,
    balance=None,
):
    return [
        {
            "case_id": f"case-{i:04}",
            "suggestion": label,
            "positive_similarity": positive,
            "negative_similarity": negative,
            "margin": balance,
        }
        for i, label in enumerate(labels)
    ]


def test_one_positive_can_generalize_with_strong_support_and_local_consistency(tmp_path):
    graph, evidence = evidence_fixture(tmp_path)
    result = refine_boundary(evidence, DecisionConfig())
    assert result.counts == {"likely_include": 3, "likely_exclude": 0, "unresolved": 0}
    assert all(node.exclude_support == 0 for node in result.nodes)
    assert all(node.positive_local_consistency == 1 for node in result.nodes)
    assert (graph.adjacency != graph.adjacency.T).nnz == 0
    assert result.parameters["decision"]["one_sided_connection"] == 0.85


def test_one_sided_weak_connection_abstains_despite_high_diffusion(tmp_path):
    _, evidence = evidence_fixture(tmp_path, [(0, 1, 0.80)], count=2)
    assert evidence.base.nodes[1].suggestion == "likely_include"
    result = refine_boundary(evidence, DecisionConfig())
    assert result.nodes[1].include_support == pytest.approx(0.98)
    assert result.nodes[1].suggestion == "unresolved"
    assert result.nodes[1].reason_code == "insufficient_connection"


def test_low_absolute_support_still_generalizes_when_connection_is_strong(tmp_path):
    """Support magnitude falls as the population grows, so it must not gate the decision.

    Connection and local consistency are scale-free and carry the decision instead; the
    weak-connection guard lives in test_one_sided_weak_connection_abstains_despite_high_diffusion.
    """
    graph, evidence = evidence_fixture(tmp_path)
    nodes = [
        evidence.base.nodes[0],
        *[
            n.model_copy(
                update={"include_support": 0.4, "evidence_mass": 0.4, "support_balance": 0.4}
            )
            for n in evidence.base.nodes[1:]
        ],
    ]
    base = evidence.base.model_copy(update={"nodes": nodes})
    evidence = prepare_decision_evidence(graph, base)
    assert evidence.dominance[1] == 1 and evidence.positive_local[1] == 1
    result = refine_boundary(evidence, DecisionConfig())
    assert result.counts["likely_include"] == 3


def test_mixed_neighborhood_abstains_while_teachers_stay_clamped(tmp_path):
    config = DecisionConfig(include_connection=0.75, local_consistency=0.98)
    _, evidence = evidence_fixture(
        tmp_path,
        [(0, 1, 0.95), (1, 2, 0.09)],
        positive=["case-0000"],
        negative=["case-0002"],
        config=config,
    )
    assert evidence.base.nodes[1].suggestion == "likely_include"
    assert 0 < evidence.positive_local[1] < config.local_consistency
    result = refine_boundary(evidence, config)
    assert (
        result.nodes[1].suggestion == "unresolved"
        and result.nodes[1].reason_code == "mixed_neighborhood"
    )
    assert result.nodes[0].include_support == 1 and result.nodes[0].exclude_support == 0
    assert result.nodes[2].exclude_support == 1 and result.nodes[2].include_support == 0


def test_hybrid_gate_uses_stricter_one_sided_similarity(tmp_path):
    config = DecisionConfig(variant="hybrid_gate", margin_one_sided_positive=0.70)
    _, evidence = evidence_fixture(tmp_path, margin=margin_rows(positive=0.65), config=config)
    result = refine_boundary(evidence, config)
    assert result.counts["likely_include"] == 1
    assert result.nodes[1].reason_code == "margin_veto" and result.nodes[1].margin_gate == "vetoed"
    assert result.nodes[0].margin_gate == "fixed_teaching"
    assert result.nodes[1].exclude_support == 0


def test_hybrid_veto_and_intersection_are_distinct(tmp_path):
    _, evidence = evidence_fixture(
        tmp_path, margin=margin_rows(labels=("likely_include", "unresolved", "likely_exclude"))
    )
    veto = decision_masks(evidence, DecisionConfig(variant="hybrid_veto"))[0]
    intersection = decision_masks(evidence, DecisionConfig(variant="hybrid_intersection"))[0]
    assert veto.tolist() == [True, True, False]
    assert intersection.tolist() == [True, False, False]


def test_hybrid_gate_can_recover_margin_unresolved_when_graph_passes(tmp_path):
    config = DecisionConfig(
        variant="hybrid_gate",
        include_connection=0.75,
        local_consistency=0.5,
        margin_positive=0.52,
        margin_balance=0.09,
    )
    graph, evidence = evidence_fixture(
        tmp_path,
        [(0, 1, 0.95)],
        count=3,
        positive=["case-0000"],
        negative=["case-0002"],
        margin=margin_rows(
            labels=("likely_include", "unresolved", "likely_exclude"),
            positive=0.60,
            negative=0.48,
            balance=0.12,
        ),
        config=config,
    )
    result = refine_boundary(evidence, config)
    assert result.nodes[1].suggestion == "likely_include"
    assert result.nodes[1].legacy_margin == 0.12
    assert result.nodes[1].margin_gate == "passed"
    assert result.graph_key == graph.key


def test_nearest_neighborhood_is_weighted_and_deterministic(tmp_path):
    config = DecisionConfig(neighbors=1)
    _, evidence = evidence_fixture(
        tmp_path,
        [(0, 1, 0.95), (1, 2, 0.1)],
        positive=["case-0000"],
        negative=["case-0002"],
        config=config,
    )
    assert evidence.neighbor_count[1] == 1 and evidence.positive_local[1] == 1
    with pytest.raises(ValueError, match="recomputed"):
        decision_masks(evidence, replace(config, neighbors=2))


def test_refinement_cannot_promote_raw_unresolved_or_release_teaching(tmp_path):
    _, evidence = evidence_fixture(
        tmp_path, [(0, 1, 0.95), (1, 2, 0.95)], positive=["case-0000"], negative=["case-0002"]
    )
    assert evidence.base.nodes[1].suggestion == "unresolved"
    result = refine_boundary(evidence, DecisionConfig())
    assert result.nodes[1].suggestion == "unresolved"
    assert (
        result.nodes[0].suggestion == "likely_include"
        and result.nodes[2].suggestion == "likely_exclude"
    )


def test_missing_or_different_population_margin_is_rejected(tmp_path):
    _, evidence = evidence_fixture(tmp_path)
    with pytest.raises(ValueError, match="explicit margin"):
        margin_gate_mask(evidence, DecisionConfig(variant="hybrid_gate"))
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.95)])
    base = infer(graph, ["case-0000"])
    with pytest.raises(ValueError, match="exactly"):
        prepare_decision_evidence(graph, base, margin=margin_rows()[:2])
    with pytest.raises(ValueError, match="identical"):
        prepare_decision_evidence(replace(graph, key="different"), base)


def test_empty_and_no_teaching_stay_unresolved(tmp_path):
    for count in (0, 3):
        graph = graph_with_edges(tmp_path, count, [])
        base = infer(graph)
        result = refine_boundary(prepare_decision_evidence(graph, base), DecisionConfig())
        assert result.counts == {"likely_include": 0, "likely_exclude": 0, "unresolved": count}


def test_result_key_binds_decision_and_auxiliary_evidence(tmp_path):
    graph, evidence = evidence_fixture(tmp_path, margin=margin_rows())
    config = DecisionConfig(variant="hybrid_gate")
    first = refine_boundary(evidence, config)
    different = prepare_decision_evidence(graph, evidence.base, margin=margin_rows(positive=0.9))
    assert first.result_key != refine_boundary(different, config).result_key
    assert (
        first.result_key
        != refine_boundary(evidence, replace(config, local_consistency=0.80)).result_key
    )
    assert BoundaryInference.model_validate(first.model_dump()).counts == first.counts


def test_refinement_reads_only_graph_ids_and_preexisting_evidence(tmp_path):
    class IdOnly:
        case_id = "case-0000"

        def __getattr__(self, field):
            raise AssertionError(f"Forbidden feature access: {field}")

    graph = graph_with_edges(tmp_path, 1, [])
    graph = replace(graph, representation=replace(graph.representation, features=(IdOnly(),)))
    base = infer(graph, ["case-0000"])
    result = refine_boundary(prepare_decision_evidence(graph, base), DecisionConfig())
    assert result.nodes[0].suggestion == "likely_include"


@pytest.mark.parametrize(
    "configuration",
    [
        {"one_sided_connection": 0.5},
        {"margin_one_sided_positive": 0.5},
        {"neighbors": 0},
        {"local_consistency": np.nan},
        {"variant": "unknown"},
    ],
)
def test_invalid_decision_configuration_is_rejected(configuration):
    with pytest.raises(ValueError):
        DecisionConfig(**configuration)


def test_sparse_teacher_pairs_reproduce_frozen_heuristic_exactly():
    cases = [
        AnnotationCase.model_validate(
            {
                **case(
                    identifier,
                    header="manufacturer" if identifier != "n" else "species",
                    values=["Triumph", "automobile" if identifier != "n" else "flora", "England"],
                ),
                "table_id": "table",
                "row_index": 0,
            }
        )
        for identifier in ("p", "n", "x", "y")
    ]
    for negative in ([], ["n"]):
        request = BoundaryProposalRequest(
            region_id="offline",
            seed_annotation_id="p",
            repair_action="Replace",
            positive_example_ids=["p"],
            counterexample_ids=negative,
        )
        assert strongest_example_margin(cases, request) == strongest_example_margin(
            cases, request, teacher_pairs_only=True
        )
    assert strongest_example_margin([], request, teacher_pairs_only=True) == []


def test_auxiliary_margin_features_ignore_nested_gold_and_authorization():
    class Poison:
        def __str__(self):
            raise AssertionError("Evaluation/authorization data must not be read")

    original = AnnotationCase.model_validate(
        {**case("p", header="manufacturer"), "table_id": "t", "row_index": 0}
    )
    poisoned = original.model_copy(
        update={
            "table_context": {**original.table_context, "gold": Poison()},
            "column_context": {**original.column_context, "authorization": Poison()},
            "dataset_metadata": {**original.dataset_metadata, "correctness": Poison()},
            "row_context": {
                "values": [*original.row_context["values"], {"gold": Poison()}],
                "evaluation": Poison(),
            },
        }
    )
    assert runtime_margin_features(poisoned) == runtime_margin_features(original)


def test_runtime_wrapper_has_one_shared_result_and_unchanged_support(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.95), (1, 2, 0.95)])
    cases = [
        AnnotationCase.model_validate({**case(f"case-{i:04}"), "table_id": "table", "row_index": i})
        for i in range(3)
    ]
    request = BoundaryProposalRequest(
        region_id="r",
        seed_annotation_id="case-0000",
        repair_action="Replace",
        positive_example_ids=["case-0000"],
    )
    result = infer_governed_boundary(
        graph, request, cases, config=DecisionConfig(variant="hybrid_gate")
    )
    original = infer(graph, ["case-0000"])
    assert [n.include_support for n in result.nodes] == [n.include_support for n in original.nodes]
    assert result.graph_key == graph.key and result.runtime_ms > 0
    assert result.parameters["decision"] == asdict(DecisionConfig(variant="hybrid_gate"))
    assert result.counts["likely_include"] == 3


FROZEN_POINT = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "docs/benchmarks/phase36-authorization/frozen-operating-point.json"
    ).read_text()
)


def test_relative_support_gate_is_disabled_by_default():
    """Shipped behaviour must be unchanged until the frozen point is applied explicitly."""
    assert DecisionConfig().minimum_relative_support == 0.0
    assert decision_config().minimum_relative_support == 0.0


def test_frozen_operating_point_is_constructible_and_unchanged():
    """Pins the frozen authorization rule so it cannot drift before held-out is opened."""
    frozen = FROZEN_POINT["decision_config"]
    assert frozen["local_consistency"] == 0.95
    assert frozen["minimum_relative_support"] == 0.94
    assert FROZEN_POINT["inference_config"]["operator"] == "poisson_hybrid"
    assert FROZEN_POINT["feasibility"]["all_three_satisfied"] is True
    config = DecisionConfig(**{**asdict(decision_config()), **frozen})
    assert config.minimum_relative_support == 0.94


def test_relative_support_is_population_normalized_and_gates_weak_cases(tmp_path):
    """The gate must cut on support relative to the population peak, not absolute support."""
    _, evidence = evidence_fixture(tmp_path, [(0, 1, 0.95), (1, 2, 0.95)])
    untaught = ~evidence.supporting & ~evidence.counterexample
    assert evidence.relative_support[untaught].max() == pytest.approx(1.0)
    assert np.all(evidence.relative_support <= 1.0 + 1e-9)
    permissive = decision_masks(evidence, DecisionConfig(minimum_relative_support=0.0))[0]
    strict = decision_masks(evidence, DecisionConfig(minimum_relative_support=1.0))[0]
    assert strict.sum() <= permissive.sum()
    # Teaching examples stay authorized regardless of the gate.
    assert strict[evidence.supporting].all()
