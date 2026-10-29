from dataclasses import replace

import numpy as np
import pytest
from pydantic import ValidationError
from scipy import sparse
from test_boundary_graph import TestEncoder, features

from app.boundary_graph.inference import InferenceConfig, infer_boundary
from app.boundary_graph.service import prepare_population
from app.schemas import BoundaryProposalRequest


def graph_with_edges(tmp_path, count, edges):
    graph, _ = prepare_population(features(count), encoder=TestEncoder(), cache_directory=tmp_path)
    adjacency = sparse.lil_matrix((count, count), dtype=float)
    for source, target, weight in edges:
        adjacency[source, target] = adjacency[target, source] = weight
    return replace(graph, adjacency=adjacency.tocsr())


def infer(graph, positives=None, negatives=None, **kwargs):
    return infer_boundary(
        graph, positives or [], negatives or [], repair_action="Replace with Q2", **kwargs
    )


def test_one_supporting_example_is_useful_and_never_invents_exclusions(tmp_path):
    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (1, 2, 0.95)])
    result = infer(graph, ["case-0000"])
    assert result.evidence_state == "supporting_only"
    assert [node.suggestion for node in result.nodes] == ["likely_include"] * 3 + ["unresolved"]
    assert all(node.exclude_support == 0 and node.negative_connection == 0 for node in result.nodes)
    assert result.nodes[-1].reason_code == "disconnected"
    assert result.nodes[0].include_support == 1
    assert result.nodes[2].positive_connection == pytest.approx(0.95**2)
    assert result.converged


def test_counterexample_only_is_symmetric(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.9)])
    result = infer(graph, negatives=["case-0000"])
    assert result.evidence_state == "counterexample_only"
    assert [node.suggestion for node in result.nodes] == [
        "likely_exclude",
        "likely_exclude",
        "unresolved",
    ]
    assert all(node.include_support == 0 for node in result.nodes)


def test_conflicting_support_abstains_and_teaching_stays_hard_clamped(tmp_path):
    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (1, 2, 0.95), (0, 2, 0.9)])
    result = infer(graph, ["case-0000"], ["case-0002"])
    assert result.evidence_state == "two_sided"
    assert result.nodes[0].include_support == 1 and result.nodes[0].exclude_support == 0
    assert result.nodes[2].exclude_support == 1 and result.nodes[2].include_support == 0
    assert result.nodes[1].include_support == pytest.approx(0.49)
    assert result.nodes[1].exclude_support == pytest.approx(0.49)
    assert result.nodes[1].suggestion == "unresolved"
    assert result.nodes[1].reason_code == "conflicting_support"
    assert result.nodes[2].positive_connection == 0  # Opposite teaching stops the path.
    assert result.nodes[3].suggestion == "unresolved"


def test_two_sided_dominance_uses_separate_supports(tmp_path):
    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (1, 2, 0.95)])
    result = infer(graph, ["case-0000"], ["case-0003"])
    assert result.nodes[1].suggestion == result.nodes[2].suggestion == "likely_include"
    assert result.nodes[3].suggestion == "likely_exclude"
    assert result.nodes[1].exclude_support == 0


def test_weak_connection_cannot_be_hidden_by_row_normalization(tmp_path):
    result = infer(graph_with_edges(tmp_path, 2, [(0, 1, 0.4)]), ["case-0000"])
    assert result.nodes[1].include_support == pytest.approx(0.98)
    assert result.nodes[1].suggestion == "unresolved"
    assert result.nodes[1].reason_code == "weak_connection"


def test_no_teaching_is_all_unresolved(tmp_path):
    result = infer(graph_with_edges(tmp_path, 3, [(0, 1, 0.9)]))
    assert result.evidence_state == "no_teaching" and result.iterations == 0
    assert result.counts == {"likely_include": 0, "likely_exclude": 0, "unresolved": 3}
    assert all(node.evidence_mass == 0 for node in result.nodes)


def test_conditions_remove_paths_without_changing_graph(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.9), (1, 2, 0.9)])
    before = graph.adjacency.copy()
    result = infer(graph, ["case-0000"], eligible_ids={"case-0000", "case-0002"})
    assert result.nodes[1].reason_code == "outside_conditions"
    assert result.nodes[2].reason_code == "disconnected"
    assert (before != graph.adjacency).nnz == 0
    with pytest.raises(ValueError, match="conditions"):
        infer(graph, ["case-0000"], eligible_ids={"case-0001"})


@pytest.mark.parametrize("positives,negatives", [(["unknown"], []), (["case-0000"], ["case-0000"])])
def test_invalid_teaching_is_rejected(tmp_path, positives, negatives):
    with pytest.raises(ValueError):
        infer(graph_with_edges(tmp_path, 2, []), positives, negatives)


def test_nonconvergence_abstains_but_does_not_release_clamps(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.95), (1, 2, 0.95)])
    result = infer(graph, ["case-0000"], config=InferenceConfig(max_iterations=1))
    assert not result.converged
    assert result.nodes[0].suggestion == "likely_include" and result.nodes[0].include_support == 1
    assert all(
        node.suggestion == "unresolved" and node.reason_code == "not_converged"
        for node in result.nodes[1:]
    )


def test_result_identity_binds_graph_action_conditions_and_roles(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.9)])
    first = infer(graph, ["case-0000", "case-0001"])
    second = infer(graph, ["case-0001", "case-0000", "case-0000"])
    assert first.result_key == second.result_key
    assert (
        first.result_key
        != infer_boundary(graph, ["case-0000", "case-0001"], [], repair_action="NIL").result_key
    )
    assert (
        first.result_key
        != infer(replace(graph, key="changed"), ["case-0000", "case-0001"]).result_key
    )


def test_inference_cannot_read_gold_or_authorization_fields(tmp_path):
    class CaseIdOnly:
        case_id = "case-0000"

        def __getattr__(self, name):
            raise AssertionError(f"Inference tried to access {name}")

    graph = graph_with_edges(tmp_path, 1, [])
    graph = replace(graph, representation=replace(graph.representation, features=(CaseIdOnly(),)))
    result = infer(graph, ["case-0000"])
    assert result.nodes[0].include_support == 1
    for forbidden in (
        "gold_entity",
        "gold_nil_status",
        "correctness",
        "oracle_scope",
        "explicitly_included_ids",
    ):
        with pytest.raises(ValidationError):
            BoundaryProposalRequest.model_validate(
                {
                    "region_id": "r",
                    "seed_annotation_id": "a",
                    "repair_action": "Replace",
                    forbidden: True,
                }
            )


@pytest.mark.parametrize(
    "configuration",
    [{"discount": 1}, {"discount": np.nan}, {"tolerance": np.inf}, {"include_dominance": -1}],
)
def test_invalid_configuration_is_rejected(configuration):
    with pytest.raises(ValueError):
        InferenceConfig(**configuration)


@pytest.mark.parametrize(
    "positive_weight,negative_weight,expected",
    [(0.91, 0.09, "likely_include"), (0.89, 0.11, "unresolved"), (0.14, 0.86, "likely_exclude")],
)
def test_include_requires_stricter_dominance_than_exclude(
    tmp_path, positive_weight, negative_weight, expected
):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, positive_weight), (1, 2, negative_weight)])
    result = infer(graph, ["case-0000"], ["case-0002"])
    assert result.nodes[1].suggestion == expected


def test_empty_population_is_valid_and_unresolved_count_is_zero(tmp_path):
    result = infer(graph_with_edges(tmp_path, 0, []))
    assert result.nodes == [] and result.counts["unresolved"] == 0


def test_structured_conditions_fail_explicitly_and_natural_language_is_stored_only():
    from test_boundary_graph import case

    from app.real_data.proposals import _condition_matches
    from app.schemas import AnnotationCase

    item = AnnotationCase.model_validate({**case(), "table_id": "table", "row_index": 0})
    assert _condition_matches(
        item,
        [
            {
                "modality": "natural_language",
                "field": "header",
                "operator": "equals",
                "value": "does not match",
                "instruction": "Advisory",
            }
        ],
    )
    assert _condition_matches(
        item, [{"field": "header", "operator": "contains", "value": "manufact"}]
    )
    assert not _condition_matches(
        item, [{"field": "header", "operator": "equals", "value": "different"}]
    )
    with pytest.raises(ValueError, match="field"):
        _condition_matches(item, [{"field": "unsupported", "value": "any"}])
    with pytest.raises(ValueError, match="operator"):
        _condition_matches(item, [{"field": "header", "operator": "unsupported", "value": "any"}])


POISSON = InferenceConfig(operator="poisson_hybrid")


def uniform_graph(tmp_path, count=8, weight=0.999):
    """Near-uniform clique: the regime where clamped propagation degenerates."""
    edges = [(i, j, weight) for i in range(count) for j in range(i + 1, count)]
    return graph_with_edges(tmp_path, count, edges)


def test_unknown_propagation_operator_is_rejected():
    with pytest.raises(ValueError, match="Unknown propagation operator"):
        InferenceConfig(operator="diffusion")


def test_clamped_operator_is_the_default():
    assert InferenceConfig().operator == "clamped"


def test_poisson_hybrid_falls_back_to_clamping_when_teaching_is_one_sided(tmp_path):
    graph = uniform_graph(tmp_path)
    baseline = infer(graph, ["case-0000"])
    hybrid = infer(graph, ["case-0000"], config=POISSON)
    assert [node.suggestion for node in hybrid.nodes] == [n.suggestion for n in baseline.nodes]
    assert [node.include_support for node in hybrid.nodes] == [
        n.include_support for n in baseline.nodes
    ]


def test_clamped_two_sided_teaching_ties_on_a_uniform_graph(tmp_path):
    """The degeneracy the hybrid exists to remove; guards against silently regressing to it."""
    graph = uniform_graph(tmp_path)
    result = infer(graph, ["case-0000"], ["case-0001"])
    untaught = [n for n in result.nodes if n.teaching_role == "none"]
    assert untaught
    assert all(n.include_support == pytest.approx(n.exclude_support) for n in untaught)


def test_poisson_hybrid_breaks_the_two_sided_tie(tmp_path):
    graph = uniform_graph(tmp_path)
    result = infer(graph, ["case-0000"], ["case-0001"], config=POISSON)
    untaught = [n for n in result.nodes if n.teaching_role == "none"]
    assert untaught
    assert any(n.include_support != pytest.approx(n.exclude_support) for n in untaught)
    assert all(0 <= n.include_support <= 1 and 0 <= n.exclude_support <= 1 for n in result.nodes)


def test_poisson_hybrid_keeps_teaching_clamped_and_flags_unreachable_cases(tmp_path):
    # Two disjoint pairs: case-0002/0003 have no path to either teaching example.
    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (2, 3, 0.95)])
    result = infer(graph, ["case-0000"], ["case-0001"], config=POISSON)
    by_id = {node.case_id: node for node in result.nodes}
    assert by_id["case-0000"].suggestion == "likely_include"
    assert by_id["case-0001"].suggestion == "likely_exclude"
    for identifier in ("case-0002", "case-0003"):
        assert by_id[identifier].suggestion == "unresolved"
        assert by_id[identifier].reason_code == "disconnected"


def test_row_value_conditions_match_the_named_source_column_and_never_a_missing_one():
    from test_boundary_graph import case

    from app.real_data.proposals import _condition_matches
    from app.schemas import AnnotationCase

    def row(headers, values):
        return AnnotationCase.model_validate({**case(), "table_id": "table", "row_index": 0,
                                             "table_context": {"headers": headers}, "row_context": {"values": values}})

    season = {"field": "row_value", "header": "Season", "operator": "equals", "value": "2001"}
    assert _condition_matches(row(["Season", "Club", "League"], ["2001", "Kofu", "J2 League"]), [season])
    assert not _condition_matches(row(["Season", "Club", "League"], ["2015", "Kofu", "J2 League"]), [season])
    # A table without a Season column is out of scope, not a match.
    assert not _condition_matches(row(["Club", "League"], ["Kofu", "J2 League"]), [season])
    assert _condition_matches(row(["Season", "League"], ["2015", "J2 League"]), [{**season, "operator": "not equals"}])
    with pytest.raises(ValueError, match="source header"):
        _condition_matches(row(["Season"], ["2001"]), [{"field": "row_value", "value": "2001"}])
