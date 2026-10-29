"""Offline tests: normalization, gold isolation, population components, repair application and
boundary metrics. Run: ../../backend/.venv/bin/pytest -q tests"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from audit import components  # noqa: E402
from common import GOLD, assert_no_gold_path, conservative_key, exact_key, qid  # noqa: E402


def test_conservative_key_keeps_distinct_names_distinct():
    assert conservative_key("  New   York ") == "new york"
    assert conservative_key('"Paris"') == "paris"
    assert conservative_key("Bára") != conservative_key("Bara")
    assert conservative_key("U.S.") == "u.s"
    assert conservative_key("U.S.") != conservative_key("US")
    assert exact_key(" Paris ") == "Paris"


def test_qid_parsing():
    assert qid("http://www.wikidata.org/entity/Q42") == "Q42"
    assert qid("NIL") is None and qid(None) is None and qid("") is None


def test_components_merge_intersecting_answer_sets():
    sets = [frozenset({"Q1", "Q2"}), frozenset({"Q2"}), frozenset({"Q3"}), frozenset({"NIL", "Q3"}), frozenset({"NIL"})]
    comp = components(sets)
    assert comp[0] == comp[1]
    assert comp[2] == comp[3] == comp[4]
    assert comp[0] != comp[2]


def test_gold_path_guard():
    with pytest.raises(PermissionError):
        assert_no_gold_path(GOLD / "aida" / "gold.parquet")
    assert_no_gold_path(GOLD.parent / "corpus" / "aida" / "occurrences.parquet")


@pytest.mark.parametrize("module", ["agent.py", "initial_links.py", "adapters.py"])
def test_agent_side_modules_never_reference_gold(module):
    tree = ast.parse((SRC / module).read_text())
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
    assert "GOLD" not in names
    assert "gold_qids" not in (SRC / module).read_text()


def test_repair_application_rejects_unverified_qids():
    from evaluate import _repair_finals

    run = {"allowed_qids": ["Q2"], "final": {"groups": [
        {"label": "a", "context_rule": "", "occurrence_ids": ["o1", "o2"], "action": "relink", "entity_id": "Q2", "evidence": ""},
        {"label": "b", "context_rule": "", "occurrence_ids": ["o2", "o3"], "action": "relink", "entity_id": "Q999", "evidence": ""},
        {"label": "c", "context_rule": "", "occurrence_ids": ["o4"], "action": "nil", "entity_id": None, "evidence": ""}]}}
    finals, groups = _repair_finals(run, ["o1", "o2", "o3", "o4", "o5"], {o: "Q1" for o in ["o1", "o2", "o3", "o4", "o5"]})
    assert finals == {"o1": "Q2", "o2": "Q2", "o3": "Q1", "o4": None, "o5": "Q1"}  # o2 counted once; Q999 never returned by a tool
    assert [g["valid"] for g in groups] == [True, False, True]


def test_boundary_set_metrics():
    from evaluate import _set_metrics

    m = _set_metrics({"a", "b", "c"}, {"a", "b", "d"}, ["a", "b", "c", "d", "e"], set(), {"a": False, "b": True, "c": True, "d": False, "e": True})
    assert (m["tp"], m["fp_incorrect_inclusions"], m["fn_incorrect_exclusions"], m["tn"]) == (2, 1, 1, 1)
    assert m["fixed"] == 1 and m["broken"] == 1
    assert m["precision"] == pytest.approx(2 / 3) and m["recall"] == pytest.approx(2 / 3)


def test_text_mention_fits_visrevamp_annotation_case_schema():
    """A real AIDA mention, adapted, validates against the production AnnotationCase schema."""
    from adapters import TextAdapter, text_occurrence_as_visrevamp_case

    if not (GOLD.parent / "corpus" / "aida" / "docs.parquet").exists():
        pytest.skip("AIDA not imported")
    sys.path.insert(0, str(SRC.parents[2] / "backend"))
    from app.schemas import AnnotationCase

    adapter = TextAdapter("aida")
    doc_id = sorted(adapter.mentions_by_doc)[0]
    occ = SimpleNamespace(**adapter.mentions_by_doc[doc_id].iloc[3].to_dict())
    case = text_occurrence_as_visrevamp_case(adapter, occ, "Q30")
    notes = case.pop("adapter_notes")
    parsed = AnnotationCase.model_validate(case)
    assert parsed.surface_value == occ.mention and parsed.column_index == 0
    assert notes["row_index_means"] == "sentence index"
    assert f"[[{occ.mention}]]" in case["row_context"]["values"][3]


def test_text_adapter_marks_mention_and_groups_by_topic():
    from adapters import TextAdapter

    if not (GOLD.parent / "corpus" / "aida" / "docs.parquet").exists():
        pytest.skip("AIDA not imported")
    adapter = TextAdapter("aida")
    occ = SimpleNamespace(**adapter.mentions_by_doc["aida-doc:1163"].iloc[0].to_dict()) if "aida-doc:1163" in adapter.mentions_by_doc else None
    if occ is None:
        doc_id = next(iter(adapter.mentions_by_doc))
        occ = SimpleNamespace(**adapter.mentions_by_doc[doc_id].iloc[0].to_dict())
    rendered = adapter.render(occ, "compact")
    assert f"[[{occ.mention}]]" in rendered["sentence_with_mention_marked"]
    assert adapter.context_group(occ).startswith("topic:")
    assert "gold" not in str(rendered).lower()
