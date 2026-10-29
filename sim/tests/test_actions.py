import numpy as np

from sim.actions import Actions, SimulationState
from sim.cost import CostModel
from sim.oracle import OracleReviewer


def test_nil_is_a_scope_bearing_repair():
    gold = np.asarray(["NIL", "NIL", "Q2"], dtype=object)
    state = SimulationState(np.asarray(["Q1", "Q1", "Q1"], dtype=object), gold)
    costs = CostModel(
        reviewer={"inspect": 1, "repair_authorize": 1, "boundary_example": 0.5,
                  "boundary_counterexample": 0.5, "preserve": 0.5, "nil": 0.5, "defer": 0.25},
        compute={"verify": 1},
    )
    actions = Actions(state, OracleReviewer(gold, seed=0), costs)
    actions.inspect(0)
    precision, recall = actions.repair(0, "NIL", [0, 1, 2], [0, 1, 2], scope_name="test")
    assert list(state.current) == ["NIL", "NIL", "NIL"]
    assert precision == 2 / 3
    assert recall == 1.0
    assert state.decision_log[-1]["human_cost"] == 1.0
