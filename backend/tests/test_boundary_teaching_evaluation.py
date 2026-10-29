import importlib.util
import random
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.boundary_graph.cache import digest
from app.boundary_graph.refinement import decision_config
from app.boundary_graph.teaching import QueryConfig


@pytest.fixture
def harness():
    directory = Path(__file__).parents[1] / "scripts"
    sys.path.insert(0, str(directory))
    spec = importlib.util.spec_from_file_location(
        "phase5_evaluation", directory / "evaluate_boundary_teaching.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_exactly_three_methods_select_without_gold_and_with_deterministic_ties(
    harness, monkeypatch
):
    a = SimpleNamespace(case_id="a", score=0.9, components=SimpleNamespace(uncertainty=0.2))
    b = SimpleNamespace(case_id="b", score=0.5, components=SimpleNamespace(uncertainty=0.8))
    flags = []

    def query(*args, require_impact):
        flags.append(require_impact)
        return SimpleNamespace(rankings=[a, b], recommendation=a, runtime_ms=1)

    monkeypatch.setattr(harness, "rank_queries", query)
    assert harness.ALGORITHMS == ("random", "uncertainty_only", "teach_next")
    assert harness.choose_case("teach_next", None, None, None, random.Random(0))[0] == "a"
    assert harness.choose_case("uncertainty_only", None, None, None, random.Random(0))[0] == "b"
    selections = {
        harness.choose_case("random", None, None, None, random.Random(seed))[0]
        for seed in range(30)
    }
    assert selections == {"a", "b"}
    assert flags[:2] == [True, False]
    with pytest.raises(ValueError, match="three specified"):
        harness.choose_case("fourth", None, None, None, random.Random(0))


def test_neutral_query_has_no_added_judgment(harness, monkeypatch):
    monkeypatch.setattr(
        harness, "rank_queries", lambda *args, **kwargs: SimpleNamespace(rankings=[], runtime_ms=2)
    )
    assert harness.choose_case("teach_next", None, None, None, random.Random(0)) == (None, 2)


def test_held_out_requires_frozen_acquisition_config_split_and_sources(harness):
    manifest = [
        {"mention": "development", "split": "development"},
        {"mention": "held out", "split": "held_out"},
    ]
    hashes = {"runtime": "frozen"}
    protocol = {
        "split_key": digest(manifest),
        "source_sha256": hashes,
        "query_configuration": asdict(QueryConfig()),
        "inference_configuration": asdict(decision_config()),
    }
    protocol["protocol_key"] = digest(protocol)
    harness.validate_protocol(protocol, manifest, hashes)
    with pytest.raises(ValueError, match="content hash"):
        harness.validate_protocol({**protocol, "query_configuration": {}}, manifest, hashes)
    with pytest.raises(ValueError, match="unchanged population"):
        harness.validate_protocol(protocol, manifest[:1], hashes)
    with pytest.raises(ValueError, match="unchanged population"):
        harness.validate_protocol(protocol, manifest, {"runtime": "retuned"})


def test_summary_reports_stopping_actual_judgments_and_feasible_cohorts(harness):
    metrics = {
        "evaluated_cases": 10,
        "affected": 4,
        "gold_scope": 5,
        "true_positive": 3,
        "benefit": 3,
        "damage": 1,
        "unresolved": 6,
        "likely_includes": 4,
    }
    common = {
        "algorithm": "teach_next",
        "budget": 3,
        "size": "small",
        "population_kind": "exception_bearing",
        "error_type": "wrong_qid",
        "all": metrics,
        "unqueried": metrics,
        "inference_ms": 4,
        "query_ms": 1,
    }
    rows = [{**common, "judgments": 1}, {**common, "judgments": 3}]
    summary = harness.summarize(rows)["overall"][0]
    assert summary["additional_judgments"] == 4
    assert summary["mean_additional_judgments"] == 2
    assert summary["feasible_budget_scenarios"] == 1
    assert summary["all"]["benefit"] == 6
    assert summary["feasible_only"]["benefit"] == 3
    assert summary["all"]["affected_set_precision"] == 0.75
