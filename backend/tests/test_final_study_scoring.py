"""The final study's reference scoring (scripts/eurovis/final_study/score_fs.py, score_references.py) on synthetic data:
the metric definitions, the table convention's "stays as it is", stratum weights, and the completeness gate that keeps
unfinished or unresolved human judgments from becoming references. No benchmark data, no model."""

import csv
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_study"


def load(name):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"{name}_under_test"] = module
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


@pytest.fixture(scope="module")
def score():
    return load("score_fs")


@pytest.fixture(scope="module")
def refs_module():
    return load("score_references")


def row(oid, baseline, resulting, case="c", action="set_entity"):
    return {"occurrence_id": oid, "baseline": baseline, "resulting": resulting, "case": case, "action": action}


def test_precision_recall_accuracy_and_harm_follow_the_protocol_definitions(score):
    refs = {"a": {"reference": "entity:Q1"}, "b": {"reference": "nil:"}, "c": {"reference": "entity:Q3"}, "d": {"reference": "entity:Q4"}, "e": {"reference": "undecidable"}}
    rows = [row("a", "entity:Q9", "entity:Q1"),       # wrong baseline corrected
            row("b", "entity:Q9", "nil:", action="set_nil"),  # wrong baseline corrected to no link
            row("c", "entity:Q3", "entity:Q7"),       # correct baseline broken (harmful)
            row("d", "entity:Q8", "entity:Q8", action="withhold"),  # wrong baseline retained (missed)
            row("e", "entity:Q5", "entity:Q6")]       # undecidable: excluded
    c = score.counts(rows, refs, {})
    r = score.ratios(c)
    assert c["decidable"] == 4 and c["undecidable"] == 1 and c["harmful"] == 1
    assert r["repair_precision"] == pytest.approx(2 / 3) and r["error_correction_recall"] == pytest.approx(2 / 3) and r["final_accuracy"] == pytest.approx(2 / 4)


def test_a_table_cell_the_row_does_not_establish_is_correct_only_when_it_stays_as_it_is(score):
    refs = {"x": {"reference": "not_established"}, "y": {"reference": "not_established"}}
    c = score.counts([row("x", "entity:Q1", "entity:Q1", action="withhold"), row("y", "entity:Q1", "entity:Q2")], refs, {})
    assert c["correct"] == 1 and c["harmful"] == 1 and c["baseline_wrong"] == 0


def test_stratum_weights_scale_each_sampled_cell_by_its_inverse_inclusion_probability(score):
    refs = {"p": {"reference": "entity:Q1"}, "q": {"reference": "entity:Q2"}}
    c = score.counts([row("p", "entity:Q1", "entity:Q1", action="keep"), row("q", "entity:Q1", "entity:Q1", action="keep")], refs, {"p": 1.0, "q": 3.0})
    assert score.ratios(c)["final_accuracy"] == pytest.approx(1 / 4)


def test_coverage_counts_only_affirmative_decisions_and_reports_exclusion_and_abstention_apart(score):
    rows = [row(str(i), "entity:Q1", "entity:Q1", action=a) for i, a in enumerate(["set_entity", "set_nil", "keep", "outside_scope", "withhold", "withhold"])]
    cov = score.coverage(rows, "B2")
    assert cov["k"] == 3 and cov["outside_scope"] == pytest.approx(1 / 6) and cov["withhold"] == pytest.approx(2 / 6)
    assert score.coverage(rows, "B0")["resolved"] is None


def write_sheet(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=columns)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def test_references_are_written_only_when_both_reviewers_finished_and_every_disagreement_is_resolved(refs_module, tmp_path, monkeypatch):
    monkeypatch.setattr(refs_module, "REFS", tmp_path)
    keys = {"T001": {"case": "c", "occurrence_id": "o1"}, "T002": {"case": "c", "occurrence_id": "o2"}, "T003": {"case": "c", "occurrence_id": "o3"}}
    (tmp_path / "keys").mkdir()
    (tmp_path / "keys" / "R1_items.json").write_text(json.dumps(keys))
    (tmp_path / "keys" / "R2_items.json").write_text("{}")
    cols = ["item", "referent_qid", "referent_is_none", "undecidable", "confidence", "reason"]
    a = [{"item": "T001", "referent_qid": "Q1", "reason": "a1"}, {"item": "T002", "referent_is_none": "yes", "reason": "a2"}, {"item": "T003", "referent_qid": "Q3", "reason": "a3"}]
    b = [{"item": "T001", "referent_qid": "Q1", "reason": "b1"}, {"item": "T002", "referent_qid": "Q2", "reason": "b2"}]  # B has not finished
    write_sheet(tmp_path / "reviewer_A" / "R1_text_referents.csv", a, cols)
    write_sheet(tmp_path / "reviewer_B" / "R1_text_referents.csv", b, cols)
    report = refs_module.score_sheet("R1")
    assert report["status"] == "in progress" and not (tmp_path / "resolved").exists()
    b.append({"item": "T003", "referent_qid": "Q3", "reason": "b3"})
    write_sheet(tmp_path / "reviewer_B" / "R1_text_referents.csv", b, cols)
    report = refs_module.score_sheet("R1")
    assert report["disagreements"] == 1 and report["unresolved"] == ["T002"] and report["status"] == "in progress"
    assert report["kappa_before_resolution"] is not None
    write_sheet(tmp_path / "resolution" / "R1_text_referents.csv", [{"item": "T002", "referent_is_none": "yes", "reason": "agreed: an idiom"}], cols)
    report = refs_module.score_sheet("R1")
    assert report["status"] == "complete"
    resolved = json.loads((tmp_path / "resolved" / "R1_text.json").read_text())["references"]
    assert resolved["o1"]["reference"] == "entity:Q1" and resolved["o2"]["reference"] == "nil:" and resolved["o2"]["resolved_by_discussion"]


def test_an_answer_must_be_exactly_one_valid_choice(refs_module):
    assert refs_module.answer({"referent_qid": "q42"}, "referent_is_none") == "entity:Q42"
    assert refs_module.answer({"referent_qid": "Q42", "undecidable": "yes"}, "referent_is_none") is None
    assert refs_module.answer({"referent_qid": "Paris"}, "referent_is_none") is None
    assert refs_module.answer({"not_established": "yes"}, "not_established") == "none"
