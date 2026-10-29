from pathlib import Path

from sim.cost import CostModel


def test_boundary_taught_k5_costs_six_units():
    model = CostModel.from_yaml(Path(__file__).parents[1] / "configs/cost_model.yaml")
    assert model.action("repair_authorize", k=5) == 6.0
