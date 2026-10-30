"""Offline tests of the opportunity and need rules (synthetic frames; no data needed)."""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from gf_common import NEEDS, norm
from gf_opportunities import mention_needs, opportunities


def frame(rows):
    return pd.DataFrame([{"mention_id": f"m{i}", "split": "test", "doc_id": d, "key": k, "mention": k, "R": r, "G": g,
                          "correct": r == g, "need13": n} for i, (d, k, r, g, n) in enumerate(rows)])


def test_opportunity_is_same_text_same_wrong_label_same_fix():
    m = frame([("d1", "x", "A", "B", ""), ("d2", "x", "A", "B", ""), ("d3", "x", "A", "C", ""), ("d4", "y", "A", "B", "")])
    o = opportunities(m).set_index(["key", "R", "G"])
    assert o.loc[("x", "A", "B")].errors == 2 and o.loc[("x", "A", "B")].docs == 2
    assert o.loc[("x", "A", "C")].errors == 1
    assert len(o) == 3


def test_mixed_when_same_text_and_label_is_right_elsewhere_or_needs_another_fix():
    m = frame([("d1", "x", "A", "B", ""), ("d2", "x", "A", "A", ""), ("d3", "z", "A", "B", ""), ("d4", "z", "A", "C", ""),
               ("d5", "w", "A", "B", "")])
    o = opportunities(m).set_index(["key", "R", "G"])
    assert o.loc[("x", "A", "B")].mixed and o.loc[("x", "A", "B")].collateral_right == 1
    assert o.loc[("z", "A", "B")].mixed and o.loc[("z", "A", "B")].other_fix == 1
    assert not o.loc[("w", "A", "B")].mixed


def test_needs_1_to_3_take_precedence_and_4_5_follow_the_mix():
    m = frame([("d1", "x", "A", "B", NEEDS[1]), ("d2", "x", "A", "A", ""), ("d3", "x", "A", "B", ""), ("d4", "w", "A", "B", "")])
    o = opportunities(m)
    e = mention_needs(m, o).set_index("mention_id").need
    assert e["m0"] == NEEDS[1]
    assert e["m2"] == NEEDS[3]  # same opportunity, no need 1-3 of its own, population is mixed
    assert e["m3"] == NEEDS[4]
    assert "m1" not in e  # agreements are not opportunities


def test_norm_is_conservative():
    assert norm("  The  OSCE. ") == "the osce"
    assert norm("Wall Street") == norm("wall  street")
