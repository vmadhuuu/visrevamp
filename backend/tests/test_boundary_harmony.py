"""HarmonyGNN + R1 live mechanism: the PyTorch checkpoint against the evaluation, gates, dispatch."""

import hashlib
import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import torch
from scipy import sparse
from test_boundary_graph import case, features

from app.boundary_graph import harmony, harmony_model
from app.boundary_graph import harmony_core as core
from app.boundary_graph.inspection import attach_inspection_evidence
from app.boundary_graph.mechanism import infer_live_boundary, mechanism_of
from app.boundary_graph.service import prepare_population
from app.schemas import AnnotationCase, BoundaryProposalRequest

FIXTURE = Path(__file__).with_name("fixtures") / "harmony_parity.json"


class Encoder384:
    """Deterministic stand-in with the MiniLM channel's shape, so HarmonyGNN can run."""

    __test__ = False
    version = "fixture-semantic-384"

    def encode(self, texts):
        rows = []
        for text in texts:
            seed = int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)
            vector = np.random.default_rng(seed).normal(size=384).astype(np.float32)
            rows.append(vector / np.linalg.norm(vector))
        return np.asarray(rows, dtype=np.float32)


def request(positive=(), negative=()):
    return BoundaryProposalRequest(
        region_id="test",
        seed_annotation_id="case-0000",
        repair_action="Replace with Q2",
        positive_example_ids=list(positive),
        counterexample_ids=list(negative),
    )


def cases(count):
    return [
        AnnotationCase.model_validate(
            {**case(f"case-{i:04}"), "table_id": f"table-{i}", "row_index": i}
        )
        for i in range(count)
    ]


def test_live_pytorch_model_reproduces_the_evaluation_on_real_populations():
    checkpoint = harmony.harmony_checkpoint()
    populations = json.loads(FIXTURE.read_text())["populations"]
    assert {bool(item["negatives"]) for item in populations} == {True, False}
    for item in populations:
        n = item["n"]
        adjacency = sparse.csr_matrix(
            (np.asarray(item["data"]), np.asarray(item["indices"]), np.asarray(item["indptr"])),
            shape=(n, n),
        )
        x = np.asarray(item["x"], dtype=np.float32)
        embedding = harmony_model.embed(checkpoint, x, adjacency)
        signed = harmony_model.prototype_scores(embedding, item["positives"], item["negatives"])
        np.testing.assert_allclose(signed, item["reference_signed"], atol=1e-6)
        decision = core.decide(adjacency, signed, item["positives"], item["negatives"])
        assert decision.include.tolist() == item["reference_include"]


@pytest.mark.parametrize("name", harmony_model.CHECKPOINT_FILES)
def test_checkpoint_is_refused_unless_it_matches_its_manifest(tmp_path, name):
    source = harmony.WEIGHTS_DIRECTORY
    assert harmony_model.load_checkpoint(source).sha256["harmony.pt"].startswith("d36dbc3c")
    copy = tmp_path / "harmony"
    shutil.copytree(source, copy)
    (copy / name).write_bytes((copy / name).read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="checksum"):
        harmony_model.load_checkpoint(copy)


def test_one_sided_change_needs_both_the_connection_gate_and_tau():
    # Chain 0-1-2-3: node 1 is well connected, node 3 is too far (0.95 * 0.95 * 0.9 < 0.85).
    adjacency = sparse.csr_matrix(
        np.array(
            [
                [0, 0.95, 0, 0],
                [0.95, 0, 0.95, 0],
                [0, 0.95, 0, 0.9],
                [0, 0, 0.9, 0],
            ]
        )
    )
    # Learned score: node 1 and node 3 look like the example; node 2 does not (share < tau).
    signed = np.array([1.0, 0.9, 0.2, 0.9], dtype=np.float32)
    decision = core.decide(adjacency, signed, [0], [])
    assert decision.one_sided
    assert decision.include.tolist() == [True, True, False, False]
    assert decision.positive_connection[3] < core.ONE_SIDED_CONNECTION  # fails connection
    assert decision.dominance[2] < core.TAU  # fails tau despite a strong connection


def test_two_sided_r1_adds_the_agreement_gate():
    # A complete 5-node graph: the supporting example (0) and the counterexample (4) are both
    # neighbours of every case, so no untaught case reaches 95% agreement.
    adjacency = sparse.csr_matrix(np.ones((5, 5)) - np.eye(5)) * 0.9
    signed = np.array([1.0, 0.95, 0.9, -0.2, -1.0], dtype=np.float32)
    decision = core.decide(adjacency, signed, [0], [4])
    assert not decision.one_sided
    assert decision.dominance[1] >= core.INCLUDE_DOMINANCE
    assert decision.positive_local[1] < core.TWO_SIDED_LOCAL_CONSISTENCY
    assert decision.include.tolist() == [True, False, False, False, False]


def test_live_route_runs_harmony_and_its_result_carries_its_own_identity(tmp_path):
    graph, _ = prepare_population(features(6), encoder=Encoder384(), cache_directory=tmp_path)
    edges = [(0, 1, 0.95), (1, 2, 0.93), (2, 3, 0.9), (3, 4, 0.6), (4, 5, 0.95)]
    adjacency = sparse.lil_matrix((6, 6), dtype=float)
    for source, target, weight in edges:
        adjacency[source, target] = adjacency[target, source] = weight
    graph = replace(graph, adjacency=adjacency.tocsr())
    result = infer_live_boundary(graph, request(["case-0000"]), cases(6))
    assert result.model_version == harmony.MODEL_VERSION
    assert result.parameters["mechanism"] == "harmonygnn_r1"
    assert result.parameters["backbone"]["checkpoint_sha256"].startswith("d36dbc3c")
    assert result.parameters["backbone"]["framework"] == f"PyTorch {torch.__version__}"
    assert result.parameters["gates"]["change"] == {
        "connection": 0.85,
        "learned_share": 0.9,
        "agreement": None,
        "relative_support": None,
    }
    assert mechanism_of(result) == "harmonygnn_r1"
    # The inspection witnesses must agree with the connections the gates used.
    inspected = attach_inspection_evidence(graph, result, cases(6))
    assert inspected.nodes[1].supporting_witness.connection_strength == pytest.approx(0.95)
    assert result.nodes[0].reason_code == "clamped_teaching"
    assert result.nodes[5].reason_code in {"insufficient_connection", "disconnected"}
    # A tampered policy is refused rather than silently compared.
    tampered = result.model_copy(
        update={"parameters": {**result.parameters, "decision": {"variant": "x"}}}
    )
    with pytest.raises(ValueError, match="different frozen policy"):
        mechanism_of(tampered)


def test_fallback_to_clamped_is_visible_in_the_result(tmp_path):
    from test_boundary_inference import graph_with_edges

    graph = graph_with_edges(tmp_path, 4, [(0, 1, 0.95), (1, 2, 0.95)])  # 3-d fixture encoder
    fallback = infer_live_boundary(graph, request(["case-0000"]), cases(4))
    assert fallback.parameters["mechanism"] == "conservative_clamped"
    assert "384-d MiniLM" in fallback.parameters["mechanism_fallback"]
    pinned = infer_live_boundary(
        graph, request(["case-0000"]), cases(4), mechanism="conservative_clamped"
    )
    assert "mechanism_fallback" not in pinned.parameters
    assert mechanism_of(pinned) == "conservative_clamped"


def test_missing_pytorch_falls_back_to_clamped_visibly(tmp_path, monkeypatch):
    graph, _ = prepare_population(features(6), encoder=Encoder384(), cache_directory=tmp_path)

    def without_torch():
        raise ImportError("No module named 'torch'")

    monkeypatch.setattr(harmony, "harmony_checkpoint", without_torch)
    result = infer_live_boundary(graph, request(["case-0000"]), cases(6))
    assert result.parameters["mechanism"] == "conservative_clamped"
    assert "PyTorch is not installed" in result.parameters["mechanism_fallback"]
