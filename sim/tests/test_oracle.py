from sim.oracle import OracleReviewer
from sim.tests.helpers import toy_dataset


def test_zero_error_oracle_always_matches_gold():
    dataset = toy_dataset()
    gold = dataset.gold_for_oracle()
    oracle = OracleReviewer(gold, seed=7, reviewer_error_rate=0.0, cannot_decide_rate=0.0)
    assert [oracle.inspect(index) for index in range(len(gold))] == list(gold)
