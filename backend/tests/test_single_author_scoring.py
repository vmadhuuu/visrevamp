"""The final study's single-author reference mode (scripts/eurovis/final_study/single_author.py) on synthetic data.

The gate: an AI suggestion becomes a reference only through an explicit author decision, and an AI placeholder cannot
be "confirmed". Other properties tested:
- undecidable references leave every denominator;
- no agreement statistic is produced;
- the table weights are applied;
- the 6.2 convention bootstrap is deterministic, with paired differences.
No benchmark data, no model."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_study"


@pytest.fixture(scope="module")
def sa():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("single_author_under_test", SCRIPTS / "single_author.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["single_author_under_test"] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


KEYS = {"T1": {"case": "c1", "occurrence_id": "o1"}, "T2": {"case": "c1", "occurrence_id": "o2"},
        "T3": {"case": "c2", "occurrence_id": "o3"}, "T4": {"case": "c2", "occurrence_id": "o4"}}
AI = [
    {"item": "T1", "referent_qid": "Q5", "referent_is_none": "", "undecidable": "", "reason": "General use; inspect contextual qualifiers and alternative meanings before accepting."},
    {"item": "T2", "referent_qid": "", "referent_is_none": "", "undecidable": "yes",
     "reason": "A specific group. Needs author check; undecidable here means AI cannot safely assign a verified QID, not necessarily genuinely undecidable for a human."},
    {"item": "T3", "referent_qid": "", "referent_is_none": "yes", "undecidable": "", "reason": "Verb use."},
    {"item": "T4", "referent_qid": "Q9", "referent_is_none": "", "undecidable": "", "reason": "x"},
]


def author(item, status="", qid="", none="", reason=""):
    return {"item": item, "author_status": status, "referent_qid": qid, "referent_is_none": none, "author_reason": reason}


def test_unconfirmed_ai_suggestions_are_never_references(sa):
    result = sa.resolve_sheet("R1", [author(i) for i in KEYS], AI, KEYS)
    assert result["status"] == "not started" and result["references"] == {} and result["counts"]["pending"] == 4


def test_a_placeholder_cannot_be_confirmed_and_partial_sheets_are_not_complete(sa):
    rows = [author("T1", "confirmed"), author("T2", "confirmed"), author("T3", "confirmed"), author("T4")]
    result = sa.resolve_sheet("R1", rows, AI, KEYS)
    assert "T2" in result["invalid_rows"] and result["status"] == "incomplete" and result["references"] == {}


def test_author_decisions_become_references_with_provenance_and_no_agreement_statistic(sa):
    rows = [author("T1", "confirmed"), author("T2", "corrected", qid="Q77", reason="the group named in the title"),
            author("T3", "confirmed"), author("T4", "undecidable", reason="the thread does not say which")]
    result = sa.resolve_sheet("R1", rows, AI, KEYS)
    refs = result["references"]
    assert result["status"] == "complete"
    assert refs["o1"] | {} == refs["o1"] and refs["o1"]["reference"] == "entity:Q5" and refs["o1"]["origin"] == "ai_suggestion_confirmed_by_author"
    assert refs["o1"]["reason"] == "General use." and refs["o1"]["reason_origin"] == "ai_suggestion"  # review boilerplate removed
    assert refs["o2"] == refs["o2"] | {"reference": "entity:Q77", "origin": "author_answer", "reason_origin": "author"}
    assert refs["o3"]["reference"] == "nil:" and refs["o4"]["reference"] == "undecidable"
    assert result["counts"]["undecidable_excluded_from_denominators"] == 1
    assert "kappa" not in json.dumps(result).lower() and result["reference_process"] == "single_author_ai_assisted"


def test_confirmed_with_a_different_answer_and_undecidable_without_reason_are_invalid(sa):
    rows = [author("T1", "confirmed", qid="Q6"), author("T2", "undecidable"), author("T3", "corrected"), author("T4", "maybe")]
    problems = sa.resolve_sheet("R1", rows, AI, KEYS)["invalid_rows"]
    assert set(problems) == {"T1", "T2", "T3", "T4"}


def test_table_none_means_not_established(sa):
    keys = {"C1": {"case": "t", "occurrence_id": "x", "stratum": "T1_change"}}
    ai = [{"item": "C1", "referent_qid": "", "not_established": "", "undecidable": "yes", "reason": "r"}]
    result = sa.resolve_sheet("R2", [{"item": "C1", "author_status": "corrected", "referent_qid": "", "not_established": "yes", "author_reason": ""}], ai, keys)
    assert result["references"]["x"] == result["references"]["x"] | {"reference": "not_established", "stratum": "T1_change"}


def test_undecidable_is_excluded_and_weights_apply_through_the_frozen_scorer(sa):
    import score_fs

    rows = [{"occurrence_id": o, "baseline": "entity:Q1", "resulting": r, "case": c, "action": "set_entity"}
            for o, r, c in (("a", "entity:Q2", "c1"), ("b", "entity:Q1", "c1"), ("u", "entity:Q2", "c2"))]
    refs = {"a": {"reference": "entity:Q2"}, "b": {"reference": "entity:Q2"}, "u": {"reference": "undecidable"}}
    counts = score_fs.counts(rows, refs, {"a": 10.0, "b": 1.0, "u": 5.0})
    assert counts["decidable"] == 11 and counts["undecidable"] == 5 and counts["correct"] == 10 and counts["harmful"] == 0


def test_curve_bootstrap_is_deterministic_and_paired(sa):
    budgets = [0, 10]
    case_of = {"o1": "c1", "o2": "c1", "o3": "c2"}
    per = {"S1": {"o1": [[0, 0], [1, 1]], "o2": [[0, 0], [0, 0]], "o3": [[1, 1], [1, 1]]},
           "S3": {"o1": [[0, 0], [1, 1]], "o2": [[0, 0], [1, 1]], "o3": [[1, 1], [1, 1]]}}
    a = sa.curve_bootstrap(per, case_of, ["S1", "S3"], budgets, resamples=200)
    b = sa.curve_bootstrap(per, case_of, ["S1", "S3"], budgets, resamples=200)
    assert a == b and a["clusters"] == 2
    assert a["curves"]["S1"]["mean"] == pytest.approx([1 / 3, 2 / 3]) and a["curves"]["S3"]["mean"] == pytest.approx([1 / 3, 1.0])
    diff = a["paired_differences"]["S1-S3"]
    assert diff["mean"] == pytest.approx([0.0, -1 / 3]) and diff["ci95"][0] == [0.0, 0.0]


def test_correctness_by_occurrence_skips_undecidable(sa):
    import oracle_sim

    refs = {"o1": oracle_sim.Answer("entity:Q1"), "o2": oracle_sim.Answer("undecidable")}
    run = SimpleNamespace(condition="S1", snapshots={0: {"o1": "entity:Q1", "o2": None}, 10: {"o1": "nil:", "o2": None}})
    out = sa.correctness_by_occurrence([run], refs, ["o1", "o2"], [0, 10])
    assert dict(out["S1"]) == {"o1": [[1.0], [0.0]]}
