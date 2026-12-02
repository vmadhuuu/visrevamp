"""The first author's review page (scripts/eurovis/final_study/review_page.py, decision 313).

The page carries only the sheets' context columns, never an AI suggestion. `apply` turns each kind of decision into
author columns that the resolvers accept. No sheet is written by these tests."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "eurovis" / "final_study"


@pytest.fixture(scope="module")
def rp():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("review_page_under_test", SCRIPTS / "review_page.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def test_page_items_carry_context_only(rp):
    items = rp.items()
    assert {i["sheet"] for i in items} == {"R1", "R2", "R3"}
    allowed = {"sheet", "item", "convention", "concept", "source", "text", "header", "rows"}
    assert all(set(i) <= allowed for i in items)
    blob = json.dumps(items)
    assert "ai_suggestion" not in blob and "ai_reason" not in blob and "ai_confidence" not in blob
    assert all(i["text"].count("[[") == 1 for i in items if "text" in i)
    assert all(i["rows"].count("[[") == 1 for i in items if "rows" in i)


@pytest.mark.parametrize(("sheet", "none_column", "answer_status"), [("R1", "referent_is_none", "corrected"),
                                                                     ("R2", "not_established", "corrected"),
                                                                     ("R3", "referent_is_none", "decided")])
def test_each_decision_kind_maps_to_valid_author_columns(rp, sheet, none_column, answer_status):
    assert rp.values_for(sheet, {"kind": "entity", "qid": "Q42"}) == {
        "author_status": answer_status, "referent_qid": "Q42", none_column: "", "author_reason": ""}
    assert rp.values_for(sheet, {"kind": "none", "reason": "idiom"})[none_column] == "yes"
    assert rp.values_for(sheet, {"kind": "undecidable", "reason": "no item"})["author_status"] == "undecidable"
    with pytest.raises(ValueError):
        rp.values_for(sheet, {"kind": "undecidable"})
    with pytest.raises(ValueError):
        rp.values_for(sheet, {"kind": "entity", "qid": "42"})


def test_page_decisions_pass_the_resolvers_checks(rp, tmp_path):
    decisions = []
    for n, it in enumerate(rp.items()):
        kind = ("entity", "none", "undecidable")[n % 3]
        decisions.append({"sheet": it["sheet"], "item": it["item"], "kind": kind, "qid": "Q42", "reason": "quoted words"})
    export = tmp_path / "export.json"
    export.write_text(json.dumps({"decisions": decisions}))
    before = {s: spec["path"].read_bytes() for s, spec in rp.SHEETS.items()}
    report = rp.apply(export, dry_run=True, replace=False)
    assert {s: spec["path"].read_bytes() for s, spec in rp.SHEETS.items()} == before  # dry run writes nothing
    for sheet in ("R1", "R2", "R3"):
        assert report[sheet]["after"]["invalid"] == 0 and report[sheet]["after"]["pending"] == 0


def test_sheet_round_trip_is_byte_identical(rp, tmp_path):
    for sheet, spec in rp.SHEETS.items():
        fields, rows = rp.read(spec["path"])
        out = tmp_path / f"{sheet}.csv"
        rp.write(out, fields, rows)
        assert out.read_bytes() == spec["path"].read_bytes()


def test_page_text_names_no_convention_word(rp):
    """The decision guide's made-up examples and every other page text must not steer an answer: no convention word or
    named concept appears in the template (outside the CSS @media rule)."""
    import re

    text = rp.TEMPLATE.lower().replace("@media", "")
    words = set()
    for it in rp.items():
        words.add(re.search(r"“([^”]+)”", it["convention"]).group(1).lower())
        if it["concept"]:
            words.add(it["concept"]["label"].lower())
    assert len(words) > 40
    assert not sorted(w for w in words if re.search(r"\b" + re.escape(w.rstrip("s")) + r"(s|es)?\b", text))
