from sim.scope import ScopeModels
from sim.tests.helpers import toy_dataset


def test_propagate_all_tau_one_equals_exact_mention_set_for_identical_contexts():
    dataset = toy_dataset()
    scopes = ScopeModels(dataset.observations)
    result = scopes.propagate_all(0, 1.0)
    assert set(result.indices) == set(range(8))
