"""Offline tests: answer logic, partition hygiene, detector behaviour on toy data, SQL tool safety."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import detect
from baseline_llm import sql_tool
from fcommon import (
    answer_of,
    compatible,
    components,
    is_generic,
    partition,
    previously_examined_keys,
    stable_hash,
)


def test_answers_and_compatibility():
    assert answer_of(["Q2", "Q1"], False) == "Q1|Q2"
    assert answer_of([], True) == "NIL"
    assert compatible("Q1|Q2", "Q2") and not compatible("Q1", "NIL")
    assert len(set(components(["Q1|Q2", "Q2", "Q3", "NIL"]))) == 3


def test_previous_examples_forced_into_dev():
    forced = previously_examined_keys()
    for key in ("yugoslavia", "zairean", "england", "costa", "dc-9-30"):
        assert key in forced and partition(key, forced) == "dev"


def test_generic_keys_excluded():
    assert is_generic("2016") and is_generic("n/a") and is_generic("-") and not is_generic("liberal")


def _toy(dataset: str = "aida") -> pd.DataFrame:
    rows = [
        # same doc, incompatible answers -> A1; identical context across docs -> A2
        ("u1", "d1", "f1", "Q1", "lorem <E> ipsum", "LOC", "SOCCER"),
        ("u2", "d1", "f1", "Q2", "x <E> y", "LOC", "SOCCER"),
        ("u3", "d2", "f2", "Q2", "lorem <E> ipsum", "LOC", "SOCCER"),
        ("u4", "d3", "f3", "Q1", "a <E> b", "LOC", "SOCCER"),
        ("u5", "d4", "f4", "Q2", "c <E> d", "LOC", "SOCCER"),
    ]
    return pd.DataFrame([{"unit_id": u, "dataset": dataset, "source_id": s, "family_id": f, "answer": a, "ctx_sig": c, "role": r, "topic": t,
                          "key": "foo", "mention": "Foo", "col": -1, "ctx": f"pre [[Foo]] post {u}"} for u, s, f, a, c, r, t in rows])


def test_method_a_on_toy_data():
    groups = detect.method_a(_toy(), "aida", "heldout", {"min_independent_sources_per_side": 2})
    kinds = {g["detector"] for g in groups}
    assert kinds == {"A1_same_container", "A2_identical_context", "A3_convention_split"}
    a2 = next(g for g in groups if g["detector"] == "A2_identical_context")
    assert json.loads(a2["unit_ids"]) == ["u1", "u3"]


def test_a3_requires_independent_support_on_both_sides():
    toy = _toy()
    toy.loc[toy.unit_id.isin(["u4"]), "family_id"] = "f1"  # Q1 now supported by one family only
    toy = toy[toy.unit_id != "u4"].assign(family_id=lambda f: f.family_id)
    groups = detect.method_a(toy, "aida", "heldout", {"min_independent_sources_per_side": 2})
    assert "A3_convention_split" not in {g["detector"] for g in groups}


def test_detector_config_is_frozen():
    cfg = json.loads((ROOT / "configs" / "detectors.json").read_text())
    assert (ROOT / "configs" / "detectors.sha256").read_text().strip() == stable_hash(cfg, 64)
    assert set(cfg["tau"]) == {"aida", "mammotab", "biodivtab", "toughtables"}


def test_sql_tool_is_read_only():
    import duckdb

    con = duckdb.connect()
    con.execute("CREATE TABLE units AS SELECT 1 AS x")
    assert "error" in sql_tool(con, "DROP TABLE units")
    assert "error" in sql_tool(con, "SELECT 1; DELETE FROM units")
    assert "error" in sql_tool(con, "WITH a AS (SELECT 1) INSERT INTO units SELECT * FROM a")
    assert sql_tool(con, "SELECT x FROM units")["rows"] == [["1"]]
