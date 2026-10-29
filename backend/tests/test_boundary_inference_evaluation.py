"""Evaluation metrics are tested offline; this module never contributes runtime features."""

import importlib.util
import sys
from pathlib import Path


def harness():
    scripts = Path(__file__).parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    try:
        spec = importlib.util.spec_from_file_location(
            "offline_boundary_evaluation", scripts / "evaluate_boundary_inference.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(scripts))


def test_hypothetical_repair_metrics_and_held_out_teaching():
    evaluation = harness()
    ids = ["seed", "good", "damage", "still_wrong", "unchanged", "missed"]
    predictions = dict(zip(ids, ["old", "old", "other", "wrong", "new", "old"], strict=True))
    accepted = {
        "seed": {"new"},
        "good": {"new", "alias"},
        "damage": {"other"},
        "still_wrong": {"different"},
        "unchanged": {"new"},
        "missed": {"new"},
    }
    included = {"seed", "good", "damage", "still_wrong", "unchanged"}
    result = evaluation.metrics(ids, predictions, accepted, "new", included, {"missed"})
    assert result == {
        "evaluated_cases": 6,
        "affected": 4,
        "gold_scope": 3,
        "true_positive": 2,
        "benefit": 2,
        "damage": 1,
        "unresolved": 1,
    }
    totals = evaluation.aggregate([result])
    assert totals["affected_set_precision"] == 0.5
    assert totals["affected_set_recall"] == 2 / 3
    assert totals["unresolved_fraction"] == 1 / 6
    held_out = evaluation.metrics(ids, predictions, accepted, "new", included, {"missed"}, ["seed"])
    assert held_out["benefit"] == 1 and held_out["gold_scope"] == 2
    empty = evaluation.aggregate(
        [evaluation.metrics(ids, predictions, accepted, "new", set(), set(ids))]
    )
    assert empty["affected_set_precision"] is None and empty["affected_set_recall"] == 0


def test_preserved_margin_baseline_uses_strongest_match_and_margin():
    from test_boundary_graph import case

    from app.real_data.margin_baseline import strongest_example_margin
    from app.schemas import AnnotationCase, BoundaryProposalRequest

    cases = [
        AnnotationCase.model_validate({**case(identifier), "table_id": "table", "row_index": 0})
        for identifier in ("p", "n", "x")
    ]
    request = BoundaryProposalRequest(
        region_id="offline",
        seed_annotation_id="p",
        repair_action="Replace",
        positive_example_ids=["p"],
    )
    one_sided = strongest_example_margin(cases, request)
    assert all(node["suggestion"] == "likely_include" for node in one_sided)
    request.counterexample_ids = ["n"]
    two_sided = strongest_example_margin(cases, request)
    assert two_sided[2]["suggestion"] == "unresolved"
    assert two_sided[2]["positive_similarity"] == two_sided[2]["negative_similarity"] == 1
    assert two_sided[2]["margin"] == 0
