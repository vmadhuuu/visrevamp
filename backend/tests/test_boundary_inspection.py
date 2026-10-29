from dataclasses import replace

import pytest
from test_boundary_graph import case
from test_boundary_inference import graph_with_edges, infer

from app.boundary_graph.inspection import attach_inspection_evidence, inspection_case
from app.schemas import AnnotationCase, BoundaryInference


def contexts(count):
    return [
        AnnotationCase.model_validate(
            {**case(f"case-{i:04}"), "table_id": f"table-{i}", "row_index": i}
        )
        for i in range(count)
    ]


def test_inspection_adds_strongest_path_witnesses_without_changing_any_inference_field(tmp_path):
    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (1, 2, 0.8), (2, 3, 0.9)])
    base = infer(graph, ["case-0000"], ["case-0003"])
    enriched = attach_inspection_evidence(graph, base, contexts(4))
    witness = enriched.nodes[2].supporting_witness
    assert witness.teaching_case_id == "case-0000"
    assert witness.path_case_ids == ["case-0002", "case-0001", "case-0000"]
    assert witness.connection_strength == pytest.approx(base.nodes[2].positive_connection)
    assert enriched.nodes[2].counterexample_witness.path_case_ids == ["case-0002", "case-0003"]
    assert witness.first_hop_channels == pytest.approx(graph.edge_evidence(1, 2))
    # No scores, suggestion, binding, convergence, config, model, or inference runtime changes.
    before = base.model_dump(
        exclude={"nodes", "inspection_version", "inspection_cases", "inspection_runtime_ms"}
    )
    after = enriched.model_dump(
        exclude={"nodes", "inspection_version", "inspection_cases", "inspection_runtime_ms"}
    )
    assert before == after
    for original, node in zip(base.nodes, enriched.nodes, strict=True):
        assert original.model_dump(
            exclude={"supporting_witness", "counterexample_witness"}
        ) == node.model_dump(exclude={"supporting_witness", "counterexample_witness"})
    assert all(node.supporting_witness is None for node in base.nodes)
    assert BoundaryInference.model_validate(enriched.model_dump()).result_key == base.result_key


def test_witness_ties_use_canonical_teaching_id_and_teachers_keep_self_paths(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 2, 0.9), (1, 2, 0.9)])
    result = attach_inspection_evidence(
        graph, infer(graph, ["case-0001", "case-0000"]), contexts(3)
    )
    assert result.nodes[2].supporting_witness.teaching_case_id == "case-0000"
    assert result.nodes[1].supporting_witness.path_case_ids == ["case-0001"]
    assert result.nodes[1].supporting_witness.first_hop_channels == {}


def test_unit_weight_cycles_do_not_create_cyclic_witnesses(tmp_path):
    graph = graph_with_edges(tmp_path, 4, [(0, 2, 1), (1, 3, 1), (2, 3, 1), (0, 1, 1)])
    result = attach_inspection_evidence(
        graph, infer(graph, ["case-0000", "case-0001"]), contexts(4)
    )
    for node in result.nodes:
        path = node.supporting_witness.path_case_ids
        assert len(path) == len(set(path))
        assert path[-1] == node.supporting_witness.teaching_case_id


def test_witness_paths_respect_eligibility_and_opposite_clamps(tmp_path):
    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (1, 2, 0.95), (2, 3, 0.95)])
    base = infer(graph, ["case-0000"], ["case-0001"])
    result = attach_inspection_evidence(graph, base, contexts(4))
    assert result.nodes[2].supporting_witness is None
    assert result.nodes[0].counterexample_witness is None
    masked = infer(graph, ["case-0000"], eligible_ids={"case-0000", "case-0002", "case-0003"})
    result = attach_inspection_evidence(graph, masked, contexts(4))
    assert all(node.supporting_witness is None for node in result.nodes[1:])


def test_no_teaching_has_no_path_witnesses(tmp_path):
    graph = graph_with_edges(tmp_path, 3, [(0, 1, 0.95)])
    result = attach_inspection_evidence(graph, infer(graph), contexts(3))
    assert all(
        node.supporting_witness is None and node.counterexample_witness is None
        for node in result.nodes
    )
    assert result.counts["unresolved"] == 3


def test_inspection_rejects_mismatched_graph_context_or_connection(tmp_path):
    graph = graph_with_edges(tmp_path, 2, [(0, 1, 0.95)])
    base = infer(graph, ["case-0000"])
    with pytest.raises(ValueError, match="exact inference graph"):
        attach_inspection_evidence(replace(graph, key="other"), base, contexts(2))
    with pytest.raises(ValueError, match="exactly"):
        attach_inspection_evidence(graph, base, contexts(1))
    corrupted = base.model_copy(
        update={
            "nodes": [base.nodes[0], base.nodes[1].model_copy(update={"positive_connection": 0.2})]
        }
    )
    with pytest.raises(ValueError, match="agree with frozen"):
        attach_inspection_evidence(graph, corrupted, contexts(2))


def test_inspection_context_whitelist_never_serializes_nested_gold_or_authorization():
    class Poison:
        def __str__(self):
            raise AssertionError("Forbidden field access")

    original = contexts(1)[0]
    poisoned = original.model_copy(
        update={
            "risk_signals": {"correctness": Poison()},
            "dataset_metadata": {
                "annotation_type": "CEA",
                "gold": Poison(),
                "authorization": Poison(),
            },
            "table_context": {**original.table_context, "accepted_uris": Poison()},
            "row_context": {
                **original.row_context,
                "gold": Poison(),
                "values": [*original.row_context["values"], {"gold": Poison()}],
            },
        }
    )
    sanitized = inspection_case(poisoned).model_dump()
    assert sanitized["risk_signals"] == {}
    assert sanitized["dataset_metadata"] == {"annotation_type": "CEA"}
    assert sanitized["row_context"]["values"][-1] is None
    assert "accepted_uris" not in sanitized["table_context"]
