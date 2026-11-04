"""Source containers (text documents and real tables) and the planner's medium-blindness."""

import json

import pytest
from pydantic import ValidationError

from app.reference_planner.cases import load_case
from app.reference_planner.planner import context_tokens, plan
from app.reference_planner.region_bridge import annotation_cases
from app.reference_planner.schemas import Case, Decision
from app.reference_planner.sources import condition_text, container, context_text

Q_A, Q_B, Q_C = ({"kind": "entity", "id": f"Q{n}", "title": t} for n, t in ((1, "Alpha"), (2, "Beta"), (3, "Gamma")))
NIL = {"kind": "nil"}


def text_occ(oid, doc, current, other, left="", right="", surface="Alpha", features=None):
    return {"id": oid, "document_id": doc, "surface": surface, "context": {"left": left, "right": right},
            "features": features or {}, "references": {"other": other},
            "predictions": [{"source": "model", "label": current}]}


def text_case(*occurrences) -> Case:
    """Synthetic (not data): the AI run 'model' is under review; 'other' is an optional reference."""
    return Case.model_validate({"id": "unit", "title": "unit", "working_reference": "model",
                                "references": {"other": "a competing reference"}, "occurrences": list(occurrences)})


def as_table(case: Case) -> Case:
    """The same population as table cells whose context carries exactly the same words: the text
    before the mention as the table caption, the text after it in an unlabelled neighbouring cell."""
    data = json.loads(case.model_dump_json())
    data["medium"] = "table"
    for item in data["occurrences"]:
        context = item.pop("context")
        item["cell"] = {"table_id": item["document_id"], "row_index": 0, "column_index": 0, "headers": ["", ""],
                        "caption": context.get("left", ""), "rows": [[item["surface"], context.get("right", "")]],
                        "target_row_offset": 0}
    return Case.model_validate(data)


def decision(did, kind, scope, **extra) -> Decision:
    return Decision(id=did, kind=kind, scope=scope, rationale="test", **extra)


SURFACE = {"surface": "Alpha"}
POPULATION = text_case(
    text_occ("a", "d1", Q_A, Q_B, "shares on the stock exchange", "fell sharply"),
    text_occ("b", "d1", Q_A, Q_B, "traders at the stock exchange", "closed lower"),
    text_occ("c", "d2", Q_A, Q_C, "the film premiered", "in cinemas", features={"section": "arts"}),
    text_occ("d", "d2", NIL, Q_B, "critics praised", "the director", features={"section": "arts"}),
    text_occ("e", "d3", Q_A, Q_A, "the band played", "on tour"),
    text_occ("f", "d3", Q_B, Q_A, "stock exchange regulators", "warned traders"),
)
DECISIONS = [
    # an ordinary correction, a document-scoped target, a feature-scoped (per-layout) target,
    # a similarity scope stopped by a counterexample, a corpus authority, a constraint, a NIL policy
    # and a deferral: every decision kind and scope level
    [decision("x1", "explicit_label", {"kind": "annotation", "occurrence_ids": ["a"]}, label=Q_B)],
    [decision("x1", "explicit_label", {"kind": "document", "document_ids": ["d1"], **SURFACE}, label=Q_B),
     decision("x2", "explicit_label", {"kind": "subgroup", "conditions": [
         {"field": "feature", "key": "section", "op": "equals", "value": "arts"}], **SURFACE}, label=Q_C)],
    [decision("x1", "explicit_label", {"kind": "similar", "positive_ids": ["a"], "counterexample_ids": ["e"],
                                       "threshold": 0.1, **SURFACE}, label=Q_B)],
    [decision("x1", "select_reference", {"kind": "corpus", "justification": "j", **SURFACE}, reference="other"),
     decision("x2", "forbid_label", {"kind": "subgroup", "conditions": [
         {"field": "context", "op": "contains", "value": "stock exchange"}], **SURFACE}, label=Q_B)],
    [decision("x1", "nil_policy", {"kind": "corpus", "justification": "j", **SURFACE}, nil_policy="link_from_sources",
              sources=["other"]),
     decision("x2", "defer", {"kind": "document", "document_ids": ["d3"], **SURFACE})],
    # conflict: two same-level decisions asking for different targets
    [decision("x1", "explicit_label", {"kind": "document", "document_ids": ["d2"], **SURFACE}, label=Q_B),
     decision("x2", "explicit_label", {"kind": "document", "document_ids": ["d2"], **SURFACE}, label=Q_C)],
]


def test_table_cells_are_validated_against_their_real_table_shape():
    table = as_table(POPULATION)
    assert table.medium == "table" and all(o.cell is not None for o in table.occurrences)
    bad = json.loads(table.model_dump_json())
    bad["occurrences"][0]["cell"]["rows"] = [["only one value"]]
    with pytest.raises(ValidationError, match="one value per header"):
        Case.model_validate(bad)
    mixed = json.loads(table.model_dump_json())
    del mixed["occurrences"][0]["cell"]
    with pytest.raises(ValidationError, match="must carry a table cell"):
        Case.model_validate(mixed)
    # A text case serialises exactly as before the medium existed (bridged digests stay put).
    assert '"medium"' not in POPULATION.model_dump_json() and '"cell"' not in POPULATION.model_dump_json()


def test_text_and_table_occurrences_with_the_same_context_get_identical_planner_semantics():
    table = as_table(POPULATION)
    for o, t in zip(POPULATION.occurrences, table.occurrences, strict=True):
        assert context_tokens(o) == context_tokens(t)
    for decisions in DECISIONS:
        a, b = plan(POPULATION, decisions), plan(table, decisions)
        strip = lambda p: [o.model_dump() for o in p.outcomes]  # noqa: E731
        assert strip(a) == strip(b), decisions
        assert a.counts == b.counts and a.scope_members == b.scope_members and a.warnings == b.warnings
    # the cases above reach every outcome status
    statuses = {o.status for decisions in DECISIONS for o in plan(table, decisions).outcomes}
    assert statuses == {"changed", "retained", "blocked", "conflicting", "unresolved"}


def table_case() -> Case:
    """Synthetic table population (not data): one surface in two real-header tables."""
    def cell(oid, table, row, rows, current, caption):
        return {"id": oid, "document_id": table, "document_title": f"{table} page", "surface": rows[row][0],
                "features": {"column_header": "Club"},
                "predictions": [{"source": "grasp", "label": current, "candidates": [{"label": Q_B, "score": 0.4}]}],
                "cell": {"table_id": table, "row_index": row, "column_index": 0, "headers": ["Club", "Season", "League"],
                         "caption": caption, "rows": rows, "target_row_offset": row,
                         "provenance": {"headers": "verified source headers"}}}
    t1 = [["Alpha", "1998", "Premier"], ["Delta", "1999", "Premier"]]
    t2 = [["Omega", "2001", "Serie A"], ["Alpha", "2002", "Serie A"]]
    return Case.model_validate({"id": "unit-table", "title": "Alpha in tables", "medium": "table", "working_reference": "grasp",
                                "references": {}, "occurrences": [cell("t1:0", "t1", 0, t1, Q_A, "Career"),
                                                                  cell("t2:1", "t2", 1, t2, Q_A, "Loans")]})


def test_the_table_adapter_gives_native_rows_real_headers_context_and_features():
    c = table_case()
    source = container(c)
    assert (source.medium, source.unit) == ("table", "table")
    o = c.occurrences[1]
    native = source.native(o, [o])
    assert native["row_index"] == 1 and native["column_index"] == 0
    assert native["table_context"]["headers"] == ["Club", "Season", "League"] and native["table_context"]["caption"] == "Loans"
    assert native["row_context"]["values"] == ["Alpha", "2002", "Serie A"]
    assert source.attributes(o) == [("caption", "Loans"), ("header", "Club"), ("row", "Season: 2002; League: Serie A")]
    assert source.features(o) == {"table": "t2", "column_header": "Club"}
    assert context_text(o) == "Loans Club Season: 2002; League: Serie A" and condition_text(o).endswith(" Alpha")


def test_a_table_case_bridges_to_its_real_table_layout_not_before_mention_after():
    for item in annotation_cases(table_case()):
        assert item.table_context["headers"] == ["Club", "Season", "League"]
        assert item.column_context["header"] == "Club" and item.dataset_metadata["medium"] == "table"
        assert item.row_context["values"][item.column_index] == item.surface_value
    text = annotation_cases(load_case("osce"))[0]
    assert text.table_context["headers"] == ["Before", "Mention", "After"] and text.dataset_metadata["medium"] == "text"


def test_scoped_decisions_give_a_heterogeneous_population_several_targets_without_learning_rules():
    """Per-table targets are explicit human decisions at table scope; nothing is generalised."""
    c = table_case()
    per_table = [decision("x1", "explicit_label", {"kind": "document", "document_ids": ["t1"], **SURFACE}, label=Q_B),
                 decision("x2", "explicit_label", {"kind": "document", "document_ids": ["t2"], **SURFACE}, label=Q_C)]
    p = plan(c, per_table)
    assert [(o.status, o.proposed.id) for o in p.outcomes] == [("changed", "Q2"), ("changed", "Q3")]
