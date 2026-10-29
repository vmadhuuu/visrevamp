import json
from pathlib import Path

import yaml

from sim import runner
from sim.tests.helpers import toy_dataset


def test_full_runner_pass_on_toy_produces_five_plots(tmp_path, monkeypatch):
    config = {
        "run_id": "toy", "dataset": "mammotab25",
        "human_effort_budgets": {"headline": [2, 5], "saturation": [10]},
        "compute_budgets": [0], "seeds": [0],
        "policies": ["random", "confidence", "uniform_reannotate", "adaptive", "size_greedy"],
        "scope": {"tau_values": [0.8, 1.0], "k_values": [1, 3], "policy_tau": 0.9,
                  "adaptive_k": 1, "benchmark_min_per_stratum": 3, "benchmark_seed": 7},
        "reviewer": {"cannot_decide_rate": 0.0, "reviewer_error_rate": 0.0},
        "verification": {"calibration": "toy", "p_strong_correct_values": [0.5]},
        "risk_score": {"missing_candidate_default": 0.65, "sensitivity_values": [0.5, 0.65]},
        "sampling": {"enabled": False, "sample_size": None, "seed": 7},
        "sensitivity": {"reviewer_error_rates": [0.0], "cannot_decide_rates": [0.0],
                        "compute_budget": 0},
    }
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.setattr(runner, "load_dataset", lambda _name: toy_dataset())
    output = runner.run(config_path, tmp_path)
    expected = {
        "net_benefit_vs_human_effort.pdf", "damage_vs_human_effort.pdf",
        "trusted_coverage_vs_human_effort.pdf", "annotations_touched_vs_human_effort.pdf",
        "affected_set_precision_recall_vs_k.pdf",
    }
    assert expected <= {path.name for path in Path(output).glob("*.pdf")}
    assert (output / "summary.json").exists()
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["nil_actions_by_policy_budget"]
    assert all("mean_actions_nil" in row and "mean_scoped_nil_repairs" in row
               for row in summary["nil_actions_by_policy_budget"])


def test_every_repair_capable_policy_fixes_an_all_overlink_corpus():
    import numpy as np

    from sim.cost import CostModel
    from sim.loaders.mammotab25 import SimulationDataset
    from sim.policies import AdaptivePolicy
    from sim.scope import ScopeModels

    dataset = toy_dataset()
    initial = np.full(20, "Q1", dtype=object)
    gold = np.full(20, "NIL", dtype=object)
    dataset = SimulationDataset("all-overlink", dataset.observations, gold, initial,
                                np.zeros(20), dataset.calibration)
    scopes = ScopeModels(dataset.observations, seed=7)
    adaptive = AdaptivePolicy(dataset.observations, scopes, 0.65)
    costs = CostModel.from_yaml(Path(__file__).parents[1] / "configs/cost_model.yaml")
    config = {
        "scope": {"policy_tau": 0.9, "adaptive_k": 1},
        "reviewer": {"cannot_decide_rate": 0.0, "reviewer_error_rate": 0.0},
        "verification": {"p_strong_correct": 1.0},
        "risk_score": {"missing_candidate_default": 0.65},
    }
    for policy in ["random", "confidence", "uniform_reannotate", "adaptive", "size_greedy"]:
        row, _ = runner.run_one(dataset, scopes, adaptive, costs, config,
                                policy_name=policy, budget=10, compute_budget=20, seed=0)
        assert row["benefit"] > 0, policy
