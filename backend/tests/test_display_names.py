from app.reference_planner import display
from app.reference_planner.cases import load_case


def test_bare_ids_get_stored_names_for_display_only(monkeypatch):
    case = load_case("reddit-el-man")
    before = case.model_dump(mode="json")
    bare = display.bare_entity_ids(before)
    assert "Q8441" in bare and "Q5" not in bare  # "human" already has a name of its own
    monkeypatch.setattr(display, "label_store", lambda: {"Q8441": {"label": "man", "description": "male adult human"}})
    shown = display.display_case(case)
    labels = [c["label"] for o in shown.occurrences for p in o.predictions for c in p.candidates]
    assert {"kind": "entity", "id": "Q8441", "title": "man", "description": "male adult human"} in labels
    assert all(label["id"] == raw["label"]["id"] for label, raw in zip(labels, [c for o in before["occurrences"] for p in o["predictions"] for c in p["candidates"]], strict=True))
    assert case.model_dump(mode="json") == before  # the stored case (and every request built from it) is unchanged


def test_without_a_stored_name_the_id_stays(monkeypatch):
    monkeypatch.setattr(display, "label_store", lambda: {})
    case = load_case("reddit-el-man")
    assert display.display_case(case) is case
