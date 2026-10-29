"""Offline split/selection safeguards; synthetic values below are test fixtures only."""

from collections import Counter
from pathlib import Path

import pytest

from app.boundary_graph.cache import digest


@pytest.fixture
def harness(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import evaluate_boundary_refinement

    return evaluate_boundary_refinement


def test_entire_mentions_are_split_once_and_previously_exposed_populations_are_development(harness):
    populations = Counter({f"mention-{i}": (10, 50, 150)[i % 3] for i in range(360)})
    populations.update({"labour": 150, "12 years a slave": 13, "united states": 561})
    rows = harness.split_populations(populations)
    assert rows == harness.split_populations(Counter(dict(reversed(list(populations.items())))))
    development = {r["mention"] for r in rows if r["split"] == "development"}
    held_out = {r["mention"] for r in rows if r["split"] == "held_out"}
    assert development.isdisjoint(held_out)
    assert len(rows) == len(development) + len(held_out)
    assert {"labour", "12 years a slave", "united states"} <= development
    for _, lower, upper in harness.STRATA:
        exposed = sorted(
            (m for m, n in populations.items() if lower <= n < upper), key=harness.order_key
        )[:20]
        assert set(exposed) <= development


def point(identifier, variant="support", precision=0.85, recall=0.4, damage=3):
    metrics = {"affected_set_precision": precision, "affected_set_recall": recall, "damage": damage}
    return {
        "id": identifier,
        "configuration": {"variant": variant},
        "all": metrics,
        "nonteacher": metrics,
    }


def test_selection_rejects_precision_and_damage_regressions_before_recall(harness):
    baseline = point("margin", precision=0.8, recall=0.3, damage=5)
    graph = point("raw", precision=0.5, recall=0.7, damage=15)
    candidates = [
        point("unsafe-precision", precision=0.79, recall=0.6),
        point("unsafe-damage", recall=0.6, damage=6),
        point("good"),
    ]
    selected = harness.choose_operating_point(candidates, baseline, graph)
    assert selected["selected_id"] == "good"
    assert selected["target_met_on_development"]
    assert selected["feasible_count"] == 1


def test_selection_uses_nonteacher_precision_and_breaks_ties_by_simplicity(harness):
    baseline = point("margin", precision=0.8, recall=0.3, damage=5)
    graph = point("raw", precision=0.5, recall=0.7, damage=15)
    misleading = point("teacher-inflated", recall=0.6)
    misleading["nonteacher"] = {**misleading["nonteacher"], "affected_set_precision": 0.7}
    result = harness.choose_operating_point(
        [misleading, point("veto", "hybrid_veto"), point("support")], baseline, graph
    )
    assert result["selected_id"] == "support"


def test_unmet_recall_target_is_reported_instead_of_claimed(harness):
    baseline = point("margin", precision=0.8, recall=0.3, damage=5)
    graph = point("raw", precision=0.5, recall=0.7, damage=15)
    result = harness.choose_operating_point([point("safe", recall=0.31)], baseline, graph)
    assert result["safety_feasible_on_development"]
    assert not result["target_met_on_development"]


def test_held_out_requires_unchanged_frozen_selection_and_population_manifest(harness):
    manifest = [{"mention": "one", "split": "development"}, {"mention": "two", "split": "held_out"}]
    selection = {"split_key": digest(manifest), "candidate": point("support")}
    selection["selection_key"] = digest(selection)
    harness.validate_frozen_selection(selection, manifest)
    with pytest.raises(ValueError, match="content hash"):
        harness.validate_frozen_selection({**selection, "candidate": point("tampered")}, manifest)
    with pytest.raises(ValueError, match="different population split"):
        harness.validate_frozen_selection(selection, manifest[:1])
    duplicate = [*manifest, {"mention": "one", "split": "held_out"}]
    selection = {"split_key": digest(duplicate)}
    selection["selection_key"] = digest(selection)
    with pytest.raises(ValueError, match="exactly one split"):
        harness.validate_frozen_selection(selection, duplicate)
