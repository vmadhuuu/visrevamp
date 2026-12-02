"""Reference-aware repair planner: semantics (synthetic unit cases), the OSCE and Wall Street
walkthroughs (recorded experiment data), and the versioned decision API."""

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.db.models import ReferenceDecision, ReferenceDecisionVersion
from app.db.session import SessionLocal
from app.reference_planner.cases import load_case
from app.reference_planner.planner import PlanningError, plan
from app.reference_planner.schemas import Case, Decision, Label

Q_A, Q_B = {"kind": "entity", "id": "QA", "title": "Alpha"}, {"kind": "entity", "id": "QB", "title": "Beta"}
NIL = {"kind": "nil"}


def occ(oid, doc, current, other, context="", predicted=None, surface="Alpha"):
    return {"id": oid, "document_id": doc, "surface": surface, "context": {"left": context, "right": ""},
            "references": {"work": current, "other": other},
            "predictions": [{"source": "model", "label": predicted or other}]}


def case(*occurrences) -> Case:
    """Synthetic unit-test case (not data): working reference 'work', competitor 'other'."""
    return Case.model_validate({"id": "unit", "title": "unit", "working_reference": "work",
                                "references": {"work": "working labels", "other": "competing reference"},
                                "occurrences": list(occurrences)})


def decision(did, kind, scope, **extra) -> Decision:
    return Decision(id=did, kind=kind, scope=scope, rationale=extra.pop("rationale", "test"), **extra)


CORPUS = {"kind": "corpus", "surface": "Alpha", "justification": "one policy for this surface"}


def status(p, oid):
    return next(o for o in p.outcomes if o.occurrence_id == oid)


# ---- semantics ----------------------------------------------------------------------------------


def test_changing_reference_authority_changes_the_plan():
    c = case(occ("a", "d1", NIL, Q_A), occ("b", "d1", Q_B, Q_A), occ("c", "d2", NIL, NIL))
    other = plan(c, [decision("x", "select_reference", CORPUS, reference="other")])
    work = plan(c, [decision("x", "select_reference", CORPUS, reference="work")])
    assert other.counts["changed"] == 2 and status(other, "c").status == "retained"
    assert work.counts["changed"] == 0 and work.counts["retained"] == 3
    assert other.fingerprint != work.fingerprint


def test_global_policy_cannot_override_exclusions_or_incompatible_contexts():
    c = case(occ("a", "d1", NIL, Q_A, "stock market"), occ("b", "d1", NIL, Q_A, "on the street"),
             occ("c", "d2", NIL, Q_A, "stock market"))
    policy = decision("policy", "select_reference", CORPUS, reference="other", exclude_ids=["a"])
    forbid = decision("forbid", "forbid_label", {"kind": "subgroup", "surface": "Alpha",
                      "conditions": [{"field": "context", "op": "contains", "value": "street"}]}, label=Q_A)
    p = plan(c, [policy, forbid])
    assert status(p, "a").status == "blocked" and status(p, "a").blocked[0].by == "exclusion"
    assert status(p, "b").status == "blocked" and status(p, "b").blocked[0].by == "constraint"
    assert status(p, "c").status == "changed"


def test_a_working_label_that_a_constraint_forbids_is_not_kept_silently():
    c = case(occ("a", "d1", Q_A, Q_A, "on the street"), occ("b", "d1", Q_A, Q_B, "on the street"))
    forbid = decision("forbid", "forbid_label", {"kind": "subgroup", "surface": "Alpha",
                      "conditions": [{"field": "context", "op": "contains", "value": "street"}]}, label=Q_A)
    p = plan(c, [forbid, decision("other", "select_reference", {"kind": "annotation", "occurrence_ids": ["b"]},
                                  reference="other")])
    assert status(p, "a").status == "unresolved" and status(p, "a").proposed is None
    assert status(p, "b").status == "changed" and status(p, "b").proposed.id == "QB"


def test_a_constraint_contradicting_an_equally_specific_decision_is_a_conflict_not_a_silent_block():
    c = case(occ("a", "d1", NIL, Q_A))
    explicit = decision("explicit", "explicit_label", {"kind": "annotation", "occurrence_ids": ["a"]}, label=Q_A)
    forbid = decision("forbid", "forbid_label", {"kind": "annotation", "occurrence_ids": ["a"]}, label=Q_A)
    assert status(plan(c, [explicit, forbid]), "a").status == "conflicting"


def test_one_annotation_can_remain_unresolved_while_the_policy_applies_elsewhere():
    c = case(occ("a", "d1", NIL, Q_A), occ("b", "d1", NIL, Q_A))
    p = plan(c, [decision("policy", "select_reference", CORPUS, reference="other"),
                 decision("wait", "defer", {"kind": "annotation", "occurrence_ids": ["b"]})])
    assert status(p, "a").status == "changed"
    b = status(p, "b")
    assert b.status == "unresolved" and b.proposed is None and b.blocked[0].by == "deferral"


def test_missing_target_is_represented_without_inventing_an_entity():
    with pytest.raises(ValidationError):
        Label(kind="missing", id="Q999", description="local club")
    with pytest.raises(ValidationError):
        Label(kind="missing")
    c = case(occ("a", "d1", NIL, NIL))
    target = {"kind": "missing", "description": "the 1996 Hyundai baseball club (no KB entry)"}
    out = status(plan(c, [decision("supply", "explicit_label", {"kind": "annotation", "occurrence_ids": ["a"]},
                                   label=target)]), "a")
    assert out.status == "unresolved" and out.proposed.kind == "missing" and out.proposed.id is None


def test_counterexamples_stop_similarity_propagation_and_confirmations_stop_policies():
    c = case(occ("seed", "d1", NIL, Q_A, "traders on the street said shares fell"),
             occ("near", "d1", NIL, Q_A, "traders said shares fell today"),
             occ("stop", "d2", NIL, Q_A, "tourists walked down the street past the church"),
             occ("far", "d2", NIL, Q_A, "traders walked down the street past the church"))
    similar = {"kind": "similar", "surface": "Alpha", "positive_ids": ["seed"], "counterexample_ids": ["stop"],
               "threshold": 0.1}
    p = plan(c, [decision("spread", "explicit_label", similar, label=Q_A)])
    assert status(p, "near").status == "changed"
    far = status(p, "far")  # similar enough to the seed, but nearer the counterexample
    assert far.status == "blocked" and far.blocked[0].by == "counterexample" and "nearer counterexample" in far.blocked[0].detail
    assert status(p, "stop").status == "blocked"
    assert all(b.by == "counterexample" for b in status(p, "stop").blocked)
    confirmed = plan(c, [decision("policy", "select_reference", CORPUS, reference="other"),
                         decision("keep", "confirm_current", {"kind": "annotation", "occurrence_ids": ["far"]})])
    assert status(confirmed, "far").status == "blocked"
    assert status(confirmed, "far").blocked[0].by == "counterexample"


def test_same_level_disagreement_is_reported_as_conflict():
    c = case(occ("a", "d1", NIL, Q_A), occ("b", "d1", Q_A, Q_A))
    p = plan(c, [decision("authority", "select_reference", CORPUS, reference="work"),
                 decision("link", "nil_policy", CORPUS, nil_policy="link_from_sources", sources=["model"])])
    assert status(p, "a").status == "conflicting" and len(status(p, "a").conflicting) == 2
    assert status(p, "b").status == "retained"  # the NIL policy has no opinion on linked mentions


def test_scope_rules_prevent_unauthorised_propagation():
    with pytest.raises(ValidationError):
        decision("x", "select_reference", {"kind": "corpus", "surface": "Alpha"}, reference="other")
    with pytest.raises(ValidationError):
        decision("x", "select_reference", {"kind": "subgroup", "conditions": [
            {"field": "context", "op": "contains", "value": "x"}]}, reference="other")
    c = case(occ("a", "d1", NIL, Q_A), occ("z", "d1", NIL, Q_A, surface="Zeta"))
    p = plan(c, [decision("x", "select_reference", CORPUS, reference="other")])
    assert status(p, "z").status == "retained"  # a surface-scoped policy never crosses surfaces
    with pytest.raises(PlanningError):
        plan(c, [decision("x", "select_reference", CORPUS, reference="nonexistent")])


def test_plans_are_deterministic():
    c = load_case("wall-street")
    d = [decision("x", "select_reference", {**CORPUS, "surface": "Wall Street"}, reference="cleanconll")]
    assert plan(c, d) == plan(c, d)


# ---- walkthroughs on recorded data --------------------------------------------------------------


def test_osce_reference_authority_and_nil_policy():
    c = load_case("osce")
    scope = {"kind": "corpus", "surface": "OSCE", "justification": "one organisation; one policy"}
    clean = plan(c, [decision("clean", "select_reference", scope, reference="cleanconll")])
    assert clean.counts == {"changed": 8, "retained": 3, "blocked": 0, "conflicting": 0, "unresolved": 0}
    assert plan(c, [decision("aida", "select_reference", scope, reference="aida")]).counts["changed"] == 0
    link = decision("link", "nil_policy", scope, nil_policy="link_from_sources", sources=["refined"])
    assert plan(c, [link]).counts["changed"] == 11
    both = plan(c, [decision("clean", "select_reference", scope, reference="cleanconll"), link])
    conflicting = {o.occurrence_id for o in both.outcomes if o.status == "conflicting"}
    assert conflicting == {o.id for o in c.occurrences if o.references["cleanconll"].kind == "nil"}
    # The reviewer settles the one document explicitly; the occurrence-level exception survives.
    doc = {"kind": "document", "surface": "OSCE", "document_ids": ["aida-doc:1034"]}
    settled = plan(c, [decision("clean", "select_reference", scope, reference="cleanconll"), link,
                       decision("doc", "nil_policy", doc, nil_policy="link_from_sources", sources=["cleanconll", "refined"],
                                exclude_ids=["aida:1034:0"])])
    assert status(settled, "aida:1034:0").status == "conflicting"
    assert {status(settled, i).status for i in ("aida:1034:11", "aida:1034:12")} == {"changed"}


def test_wall_street_identical_text_does_not_imply_a_common_replacement():
    c = load_case("wall-street")
    p = plan(c, [decision("clean", "select_reference", {"kind": "corpus", "surface": "Wall Street",
                                                        "justification": "expert re-annotation governs"},
                          reference="cleanconll")])
    targets = {o.proposed.id for o in p.outcomes if o.status == "changed"}
    assert targets == {"Q11690", "Q13677"}  # Wall Street and NYSE: different replacements, same text
    assert p.counts["changed"] == 2 and p.counts["retained"] == 8


# ---- API: preview, versions, conflicts, undo, provenance ------------------------------------------


DRAFT = {"kind": "select_reference", "reference": "cleanconll", "rationale": "CleanCoNLL governs OSCE",
         "scope": {"kind": "corpus", "surface": "OSCE", "justification": "one organisation; one policy"}}


def _rows():
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(ReferenceDecision)),
                db.scalar(select(func.count()).select_from(ReferenceDecisionVersion)))


def test_preview_does_not_commit(client):
    before = _rows()
    response = client.post("/api/reference-plans/cases/osce/preview", json={"draft_decisions": [DRAFT]})
    assert response.status_code == 200, response.text
    assert response.json()["committed"] is False and response.json()["counts"]["changed"] == 8
    assert _rows() == before
    assert client.get("/api/reference-plans/cases/osce/decisions").json() == []
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 0


def test_decisions_are_versioned_conflict_checked_undoable_and_provenanced(client):
    created = client.post("/api/reference-plans/cases/osce/decisions", json=DRAFT)
    assert created.status_code == 201, created.text
    did = created.json()["id"]
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 8
    aida = {**DRAFT, "reference": "aida", "rationale": "original reference governs"}
    revised = client.patch(f"/api/reference-plans/decisions/{did}",
                           json={"expected_version": 1, "decision": aida, "reason": "use the 2011 snapshot"})
    assert revised.status_code == 200 and revised.json()["version"] == 2
    stale = client.patch(f"/api/reference-plans/decisions/{did}",
                         json={"expected_version": 1, "decision": DRAFT, "reason": "stale writer"})
    assert stale.status_code == 409
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 0
    undone = client.post(f"/api/reference-plans/decisions/{did}/revert",
                         json={"expected_version": 2, "reason": "undo"})
    assert undone.status_code == 200 and undone.json()["version"] == 3 and undone.json()["reference"] == "cleanconll"
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 8
    retracted = client.post(f"/api/reference-plans/decisions/{did}/retract",
                            json={"expected_version": 3, "reason": "withdrawn"})
    assert retracted.status_code == 200 and retracted.json()["status"] == "retracted"
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 0
    history = client.get(f"/api/reference-plans/decisions/{did}/versions").json()
    assert [v["action"] for v in history] == ["created", "revised", "reverted", "retracted"]
    assert history[2]["decision"] == history[0]["decision"]  # undo restores, history keeps everything


def test_invalid_decisions_are_rejected(client):
    bad = {**DRAFT, "reference": "nonexistent"}
    assert client.post("/api/reference-plans/cases/osce/decisions", json=bad).status_code == 422
    no_reason = {**DRAFT, "scope": {"kind": "corpus", "surface": "OSCE"}}
    assert client.post("/api/reference-plans/cases/osce/preview", json={"draft_decisions": [no_reason]}).status_code == 422
    assert client.get("/api/reference-plans/cases/unknown").status_code == 404


# ---- precedence, order independence and validation ----------------------------------------------


def _shape(p):
    """Per-occurrence result without decision ids, to compare plans across id relabelings."""
    return {o.occurrence_id: (o.status, o.proposed.key() if o.proposed else None,
                              sorted((b.by, b.would_assign.key()) for b in o.blocked), len(o.conflicting))
            for o in p.outcomes}


def test_constraint_resolution_does_not_depend_on_decision_order_or_ids():
    from itertools import permutations
    c = case(occ("a", "d1", NIL, Q_A), occ("b", "d1", NIL, Q_A))
    specs = [("explicit_label", {"kind": "document", "surface": "Alpha", "document_ids": ["d1"]}, Q_A),
             ("forbid_label", CORPUS, Q_A),
             ("forbid_label", {"kind": "annotation", "occurrence_ids": ["a"]}, Q_A)]
    shapes = []
    for order in permutations(range(3)):
        decisions = [decision(f"d{order[i]}", kind, scope, label=label) for i, (kind, scope, label) in enumerate(specs)]
        shapes.append(_shape(plan(c, list(reversed(decisions)) if order[0] else decisions)))
    assert all(s == shapes[0] for s in shapes)
    # The most specific constraint decides: the annotation constraint blocks the document label at
    # "a"; at "b" only the corpus constraint applies, which the document decision contradicts.
    assert shapes[0]["a"][0] == "blocked" and shapes[0]["a"][2] == [("constraint", "entity:QA")]
    assert shapes[0]["b"][0] == "conflicting"


def test_a_contradiction_is_reported_with_the_constraint_and_an_accurate_reason():
    c = case(occ("a", "d1", NIL, Q_A))
    p = plan(c, [decision("doc", "explicit_label", {"kind": "document", "surface": "Alpha", "document_ids": ["d1"]},
                          label=Q_A),
                 decision("forbid", "forbid_label", CORPUS, label=Q_A)])
    a = status(p, "a")
    assert a.status == "conflicting" and a.proposed is None
    assert a.conflicting == [{"decision_id": "doc", "proposed": Label(**Q_A).model_dump(), "reason": "explicit label",
                              "contradicted_by": ["forbid"]}]
    assert "same or a broader scope" in a.reason


def test_a_more_specific_decision_settles_a_lower_level_contradiction():
    c = case(occ("a", "d1", NIL, Q_A))
    p = plan(c, [decision("policy", "select_reference", CORPUS, reference="other"),
                 decision("forbid", "forbid_label", CORPUS, label=Q_A),
                 decision("here", "explicit_label", {"kind": "annotation", "occurrence_ids": ["a"]}, label=Q_B)])
    a = status(p, "a")
    assert a.status == "changed" and a.proposed.id == "QB" and a.decided_by == ["here"]
    assert [(b.decision_id, b.by) for b in a.blocked] == [("policy", "more_specific_decision")]


def test_fingerprint_covers_case_content_and_ignores_decision_order():
    d = [decision("x", "select_reference", CORPUS, reference="other"),
         decision("y", "defer", {"kind": "annotation", "occurrence_ids": ["a"]})]
    first = plan(case(occ("a", "d1", NIL, Q_A), occ("b", "d1", NIL, Q_A)), d)
    assert plan(case(occ("a", "d1", NIL, Q_A), occ("b", "d1", NIL, Q_A)), list(reversed(d))).fingerprint == first.fingerprint
    # Same case id and decisions, regenerated labels: a cached preview must not match.
    assert plan(case(occ("a", "d1", NIL, Q_A), occ("b", "d1", NIL, Q_B)), d).fingerprint != first.fingerprint


def test_scopes_that_would_silently_reach_nothing_are_rejected():
    c = case(occ("a", "d1", NIL, Q_A), occ("z", "d2", NIL, Q_A, "near the station", surface="Zeta"))
    with pytest.raises(PlanningError, match="surface 'Alpah'"):
        plan(c, [decision("x", "select_reference", {**CORPUS, "surface": "Alpah"}, reference="other")])
    with pytest.raises(PlanningError, match="contains no mention"):
        plan(c, [decision("x", "select_reference", {"kind": "document", "surface": "Alpha", "document_ids": ["d2"]},
                          reference="other")])
    with pytest.raises(PlanningError, match="contains no mention"):
        plan(c, [decision("x", "forbid_label", {"kind": "subgroup", "surface": "Alpha", "conditions": [
            {"field": "context", "op": "contains", "value": "nowhere"}]}, label=Q_A)])
    with pytest.raises(PlanningError, match="seeds"):
        plan(c, [decision("x", "explicit_label", {"kind": "similar", "surface": "Alpha", "positive_ids": ["z"]},
                          label=Q_A)])


def test_ineffective_parts_of_valid_decisions_are_warned_about():
    c = case(occ("a", "d1", NIL, Q_A), occ("b", "d1", Q_A, Q_A))
    p = plan(c, [decision("x", "explicit_label", {"kind": "annotation", "occurrence_ids": ["a"]}, label=Q_B,
                          exclude_ids=["b"]),
                 decision("y", "nil_policy", {"kind": "annotation", "occurrence_ids": ["b"]}, nil_policy="keep_nil"),
                 decision("z", "defer", {"kind": "annotation", "occurrence_ids": ["a"]}, exclude_ids=["a"])])
    assert any(w.startswith("x: exceptions ['b'] are outside its scope") for w in p.warnings)
    assert any(w.startswith("y: no mention in its scope is currently NIL") for w in p.warnings)
    assert any(w.startswith("z: every mention in its scope is excluded") for w in p.warnings)


def test_cross_surface_scope_needs_a_justification_and_reaches_other_surfaces():
    c = case(occ("a", "d1", NIL, Q_A), occ("z", "d1", NIL, Q_B, surface="Zeta"))
    with pytest.raises(ValidationError):
        decision("x", "select_reference", {"kind": "document", "document_ids": ["d1"], "cross_surface": True},
                 reference="other")
    p = plan(c, [decision("x", "select_reference", {"kind": "document", "document_ids": ["d1"], "cross_surface": True,
                                                     "justification": "one entity under two names"}, reference="other")])
    assert {status(p, i).proposed.id for i in ("a", "z")} == {"QA", "QB"}


def test_reach_counts_and_exclusions_inside_a_similarity_scope():
    c = case(occ("seed", "d1", NIL, Q_A, "traders said shares fell"),
             occ("near", "d1", NIL, Q_A, "traders said shares fell today"),
             occ("far", "d2", NIL, Q_A, "the parade went down the avenue"))
    similar = {"kind": "similar", "surface": "Alpha", "positive_ids": ["seed"], "threshold": 0.3}
    p = plan(c, [decision("spread", "explicit_label", similar, label=Q_A, exclude_ids=["near"])])
    near = status(p, "near")
    assert near.status == "blocked" and [b.by for b in near.blocked] == ["exclusion"]
    assert status(p, "far").status == "retained" and status(p, "seed").status == "changed"
    assert p.reach == {"spread": {"in": 1, "excluded": 1, "stopped": 0}}



def test_scope_members_are_the_exact_applicability_sets_not_the_outcomes():
    """Applicability (scope membership) is reported per mention, apart from what the decision did."""
    c = case(occ("a", "d1", NIL, Q_A), occ("linked", "d1", Q_A, NIL), occ("b", "d2", NIL, Q_A),
             occ("x", "d2", NIL, Q_A), occ("other", "d2", NIL, Q_A, surface="Beta"))
    p = plan(c, [decision("link", "nil_policy", CORPUS, nil_policy="link_from_sources", sources=["other"], exclude_ids=["x"]),
                 decision("same", "select_reference", {"kind": "document", "surface": "Alpha", "document_ids": ["d1"]},
                          reference="other")])
    assert p.scope_members["link"] == {"in": ["a", "b", "linked"], "excluded": ["x"], "stopped": []}
    assert p.scope_members["same"] == {"in": ["a", "linked"], "excluded": [], "stopped": []}
    assert p.reach == {d: {k: len(v) for k, v in sets.items()} for d, sets in p.scope_members.items()}
    # Outcomes alone would miss applicability: the NIL policy holds "linked" but has no opinion there,
    # and on "a" it agrees with the more specific decision, so only "same" is named as deciding it.
    assert "link" not in status(p, "linked").decided_by + [b.decision_id for b in status(p, "linked").blocked]
    assert status(p, "a").decided_by == ["same"] and not status(p, "a").blocked
    assert "other" not in {i for sets in p.scope_members.values() for ids in sets.values() for i in ids}


# ---- NIL policies, references without labels, same-level agreement ------------------------------


def test_nil_policies_follow_source_order_and_keep_nil_overrides_a_broader_link_policy():
    c = case(occ("a", "d1", NIL, Q_A, predicted=Q_B), occ("b", "d1", NIL, NIL, predicted=Q_B),
             occ("c", "d2", NIL, NIL, predicted=NIL), occ("linked", "d2", Q_A, NIL))
    other_first = plan(c, [decision("link", "nil_policy", CORPUS, nil_policy="link_from_sources",
                                    sources=["other", "model"])])
    assert status(other_first, "a").proposed.id == "QA"  # the first listed source with an entity wins
    assert status(other_first, "b").proposed.id == "QB"  # a NIL from the first source falls through
    assert status(other_first, "c").status == "unresolved" and status(other_first, "c").proposed is None
    assert status(other_first, "linked").status == "retained"  # linked mentions are not governed
    model_first = plan(c, [decision("link", "nil_policy", CORPUS, nil_policy="link_from_sources",
                                    sources=["model", "other"])])
    assert status(model_first, "a").proposed.id == "QB"
    keep = plan(c, [decision("link", "nil_policy", CORPUS, nil_policy="link_from_sources", sources=["other", "model"]),
                    decision("snapshot", "nil_policy", {"kind": "document", "surface": "Alpha", "document_ids": ["d1"]},
                             nil_policy="keep_nil")])
    a = status(keep, "a")
    assert a.status == "blocked" and a.decided_by == ["snapshot"] and a.proposed.kind == "nil"
    assert [(b.decision_id, b.by) for b in a.blocked] == [("link", "more_specific_decision")]
    assert status(keep, "c").status == "unresolved"  # d2 is still governed by the link policy


def test_a_reference_without_a_label_leaves_the_occurrence_unresolved():
    c = Case.model_validate({"id": "unit", "title": "unit", "working_reference": "work",
                             "references": {"work": "working", "other": "competing"},
                             "occurrences": [{"id": "a", "document_id": "d1", "surface": "Alpha",
                                              "references": {"work": NIL}}]})
    out = status(plan(c, [decision("x", "select_reference", CORPUS, reference="other")]), "a")
    assert out.status == "unresolved" and out.proposed is None and "has no annotation" in out.reason


@pytest.mark.parametrize(("first", "second", "expected"), [
    ({"kind": "confirm_current"}, {"kind": "explicit_label", "label": Q_B}, "conflicting"),
    ({"kind": "confirm_current"}, {"kind": "explicit_label", "label": Q_A}, "retained"),
    ({"kind": "defer"}, {"kind": "explicit_label", "label": Q_B}, "conflicting"),
    ({"kind": "defer"}, {"kind": "explicit_label", "label": {"kind": "missing", "description": "club"}}, "conflicting"),
    ({"kind": "explicit_label", "label": {"kind": "missing", "description": "club"}},
     {"kind": "explicit_label", "label": {"kind": "missing", "description": "a different club"}}, "conflicting"),
    ({"kind": "explicit_label", "label": {"kind": "missing", "description": "club"}},
     {"kind": "explicit_label", "label": {"kind": "missing", "description": "Club "}}, "unresolved"),
    ({"kind": "defer"}, {"kind": "defer"}, "unresolved"),
])
def test_same_level_decisions_must_agree(first, second, expected):
    c = case(occ("a", "d1", Q_A, Q_B))
    here = {"kind": "annotation", "occurrence_ids": ["a"]}
    p = plan(c, [decision("one", first.pop("kind"), here, **first), decision("two", second.pop("kind"), here, **second)])
    out = status(p, "a")
    assert out.status == expected
    if expected != "conflicting":
        assert out.decided_by == ["one", "two"] and out.conflicting == []


def test_defer_agrees_with_a_reference_that_has_no_label_at_the_same_level():
    c = Case.model_validate({"id": "unit", "title": "unit", "working_reference": "work",
                             "references": {"work": "working", "other": "competing"},
                             "occurrences": [{"id": "a", "document_id": "d1", "surface": "Alpha",
                                              "references": {"work": NIL}}]})
    p = plan(c, [decision("x", "select_reference", CORPUS, reference="other"),
                 decision("y", "defer", CORPUS)])
    assert status(p, "a").status == "unresolved" and status(p, "a").decided_by == ["x", "y"]


def test_fixtures_contain_dev_mentions_only():
    for case_id in ("osce", "wall-street"):
        c = load_case(case_id)
        assert "dev mentions only" in c.provenance["split_policy"]
        assert {o.features["split"] for o in c.occurrences} == {"dev"}
        # AIDA CoNLL testa (dev) documents are numbered 947-1162.
        assert all(947 <= int(o.document_id.split(":")[1]) <= 1162 for o in c.occurrences)
        assert not any("test" in u.counted_over for u in c.reference_usage)


def test_migration_0013_creates_and_drops_the_ledger_tables_idempotently():
    import importlib.util
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import create_engine, inspect

    path = Path(__file__).parents[1] / "migrations/versions/0013_reference_decisions.py"
    spec = importlib.util.spec_from_file_location("migration_0013", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite://")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        module.upgrade()
        module.upgrade()  # 0001 may already have created them: checkfirst keeps this a no-op
        tables = set(inspect(connection).get_table_names())
        assert {"reference_decisions", "reference_decision_versions"} <= tables
        indexes = {i["name"] for i in inspect(connection).get_indexes("reference_decision_versions")}
        assert "uq_reference_decision_version" in indexes
        module.downgrade()
        assert not {"reference_decisions", "reference_decision_versions"} & set(inspect(connection).get_table_names())


# ---- API: preview options, limits, ledger edge cases, concurrency ------------------------------


def test_preview_options_select_which_saved_decisions_count(client):
    did = client.post("/api/reference-plans/cases/osce/decisions", json=DRAFT).json()["id"]
    url = "/api/reference-plans/cases/osce/preview"
    assert client.post(url, json={}).json()["counts"]["changed"] == 8
    assert client.post(url, json={"include_saved": False}).json()["counts"]["changed"] == 0
    assert client.post(url, json={"without_saved_ids": [did]}).json()["counts"]["changed"] == 0
    aida = {**DRAFT, "reference": "aida"}
    replaced = client.post(url, json={"without_saved_ids": [did], "draft_decisions": [aida]}).json()
    assert replaced["counts"]["changed"] == 0 and set(replaced["decisions"]) == {"draft-1"}
    assert replaced["reach"] == {"draft-1": {"in": 11, "excluded": 0, "stopped": 0}}


def test_preview_rejects_invalid_or_oversized_requests_without_writing(client):
    before = _rows()
    url = "/api/reference-plans/cases/osce/preview"
    typo = {**DRAFT, "scope": {**DRAFT["scope"], "surface": "OSEC"}}
    assert client.post(url, json={"draft_decisions": [typo]}).status_code == 422
    assert client.post(url, json={"draft_decisions": [DRAFT] * 51}).status_code == 422
    assert client.post(url, json={"draft_decisions": [{**DRAFT, "rationale": "x" * 2001}]}).status_code == 422
    assert _rows() == before


def test_ledger_rejects_impossible_transitions(client):
    base = "/api/reference-plans/decisions"
    did = client.post("/api/reference-plans/cases/osce/decisions", json=DRAFT).json()["id"]
    assert client.post(f"{base}/{did}/revert", json={"expected_version": 1, "reason": "undo"}).status_code == 409
    assert client.post(f"{base}/{did}/retract", json={"expected_version": 1, "reason": "withdraw"}).status_code == 200
    assert client.post(f"{base}/{did}/retract", json={"expected_version": 2, "reason": "again"}).status_code == 409
    revise = {"expected_version": 2, "decision": DRAFT, "reason": "edit"}
    assert client.patch(f"{base}/{did}", json=revise).status_code == 409
    assert client.post(f"{base}/{did}/revert", json={"expected_version": 1, "reason": "stale"}).status_code == 409
    for path, method in (("", "patch"), ("/revert", "post"), ("/retract", "post")):
        body = revise if method == "patch" else {"expected_version": 1, "reason": "x"}
        assert getattr(client, method)(f"{base}/dec_unknown{path}", json=body).status_code == 404
    assert client.get(f"{base}/dec_unknown/versions").status_code == 404


def test_undoing_a_retraction_reactivates_the_decision_and_keeps_history(client):
    base = "/api/reference-plans/decisions"
    did = client.post("/api/reference-plans/cases/osce/decisions", json=DRAFT).json()["id"]
    client.post(f"{base}/{did}/retract", json={"expected_version": 1, "reason": "withdraw"})
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 0
    undone = client.post(f"{base}/{did}/revert", json={"expected_version": 2, "reason": "undo withdrawal"})
    assert undone.status_code == 200 and undone.json()["status"] == "active" and undone.json()["version"] == 3
    assert client.get("/api/reference-plans/cases/osce/plan").json()["counts"]["changed"] == 8
    history = client.get(f"{base}/{did}/versions").json()
    assert [(v["action"], v["status"]) for v in history] == [
        ("created", "active"), ("retracted", "retracted"), ("reverted", "active")]


def test_concurrent_writers_on_the_same_version_produce_one_version_and_one_conflict(client):
    from app.reference_planner.ledger import (
        DecisionConflictError,
        create_decision,
        decision_history,
        revise_decision,
    )
    from app.reference_planner.schemas import DecisionDraft

    draft = DecisionDraft.model_validate(DRAFT)
    with SessionLocal() as db:
        did = create_decision(db, "osce", draft).id
    with SessionLocal() as first, SessionLocal() as second:
        first.get(ReferenceDecision, did)  # the first writer has read version 1 ...
        revise_decision(second, did, 1, draft.model_copy(update={"reference": "aida"}), "second writer")
        with pytest.raises(DecisionConflictError):  # ... and its stale in-memory row loses at insert time
            revise_decision(first, did, 1, draft, "first writer")
    with SessionLocal() as db:
        history = decision_history(db, did)
    assert [(v["version"], v["reason"]) for v in history] == [(1, DRAFT["rationale"]), (2, "second writer")]


# ---- dataset-agnostic scopes and sources ------------------------------------------------------


def test_feature_condition_scopes_a_decision_to_a_label_free_context_group():
    """Any grouping a dataset provides in `features` can bound a scope, not only the fixed fields."""
    c = case({**occ("a", "d1", NIL, Q_A), "features": {"desk": "SOCCER"}},
             {**occ("b", "d2", NIL, Q_A), "features": {"desk": "NEWS"}},
             {**occ("c", "d3", NIL, Q_A), "features": {}})
    scope = {"kind": "subgroup", "surface": "Alpha", "conditions": [{"field": "feature", "key": "desk", "op": "equals", "value": "soccer"}]}
    p = plan(c, [decision("x", "explicit_label", scope, label=Q_B)])
    assert [status(p, o).status for o in "abc"] == ["changed", "retained", "retained"]
    assert p.reach["x"]["in"] == 1
    with pytest.raises(ValidationError, match="feature key"):
        decision("y", "explicit_label", {**scope, "conditions": [{"field": "feature", "op": "equals", "value": "x"}]}, label=Q_B)
    with pytest.raises(ValidationError, match="feature key"):
        decision("y", "explicit_label", {**scope, "conditions": [{"field": "context", "key": "desk", "op": "contains", "value": "x"}]}, label=Q_B)


def test_an_ai_prediction_source_can_be_adopted_when_a_dataset_has_one_reference():
    """select_reference names a source: a reference or a prediction source; unknown names are 422."""
    single = Case.model_validate({"id": "unit", "title": "unit", "working_reference": "work", "references": {"work": "working labels"},
                                  "occurrences": [{"id": "a", "document_id": "d1", "surface": "Alpha", "references": {"work": NIL},
                                                   "predictions": [{"source": "model", "label": Q_A}]},
                                                  {"id": "b", "document_id": "d1", "surface": "Alpha", "references": {"work": Q_B},
                                                   "predictions": []}]})
    p = plan(single, [decision("x", "select_reference", CORPUS, reference="model")])
    assert status(p, "a").status == "changed" and status(p, "a").reason == "authority: model"
    assert status(p, "b").status == "unresolved"  # the source says nothing here; nothing is silently kept
    with pytest.raises(PlanningError, match="unknown source"):
        plan(single, [decision("x", "select_reference", CORPUS, reference="nobody")])


def test_cases_name_their_dataset_and_its_annotation_versions(client):
    """Every example case belongs to one dataset; references and AI sources are versions of it, not datasets."""
    datasets = {d["id"]: d for d in client.get("/api/reference-plans/datasets").json()}
    assert {"aida-conll-yago", "aida-stress-tests", "msnbc", "reddit-el"} <= set(datasets)
    stress = datasets["aida-stress-tests"]
    kinds = {v["source"]: v["kind"] for v in stress["annotation_versions"]}
    assert kinds == {"aida": "reference", "cleanconll": "reference", "refined": "prediction", "prior_linker": "prediction"}
    # The AIDA dataset itself is reviewed like MSNBC and Reddit: AI links under repair, both references withheld.
    aida = datasets["aida-conll-yago"]
    assert {v["source"]: v["kind"] for v in aida["annotation_versions"]} == {"refined": "prediction"}
    assert aida["evaluation_withheld"] == ["AIDA original annotation", "CleanCoNLL re-annotation"]
    cases = client.get("/api/reference-plans/cases").json()
    assert {c["dataset_id"] for c in cases} == set(datasets)
    for dataset in datasets.values():
        assert sorted(c["id"] for c in cases if c["dataset_id"] == dataset["id"]) == sorted(dataset["cases"])
    by_id = {c["id"]: c for c in cases}
    assert by_id["washington"]["prediction_sources"] == ["refined"] and by_id["washington"]["disputed_count"] == 0
    assert by_id["osce"]["disputed_count"] == 11


# ---- generality: one AI source, optional references, anonymous annotator panels ----------------

def ai_case(*occurrences, references=None) -> Case:
    """Synthetic: the working labels are an AI run's ('model'); human references are optional."""
    return Case.model_validate({"id": "ai-unit", "title": "ai", "working_reference": "model",
                                "references": references or {}, "occurrences": list(occurrences)})


def ai_occ(oid, doc, predicted, candidates=(), references=None, panel=None):
    item = {"id": oid, "document_id": doc, "surface": "Alpha", "context": {"left": "", "right": ""},
            "predictions": [{"source": "model", "label": predicted,
                             "candidates": [{"label": c, "score": 0.1} for c in candidates]}]}
    if references is not None:
        item["references"] = references
    if panel is not None:
        item["panel"] = panel
    return item


def test_a_case_needs_no_reference_and_invents_no_disagreement():
    c = ai_case(ai_occ("a", "d1", Q_A, [Q_B]), ai_occ("b", "d2", Q_A))
    assert c.references == {} and c.current(c.occurrences[0]) == Label(**Q_A)
    p = plan(c, [])
    assert p.counts["retained"] == 2 and all(o.dispute == {} for o in p.outcomes)
    # Ordinary correction and a scoped policy work with the AI run as the only source.
    fix = decision("d1", "explicit_label", {"kind": "annotation", "occurrence_ids": ["a"]}, label=Q_B)
    keep = decision("d2", "confirm_current", {"kind": "document", "document_ids": ["d2"], "surface": "Alpha"})
    p = plan(c, [fix, keep])
    assert status(p, "a").status == "changed" and status(p, "a").proposed == Label(**Q_B)
    assert status(p, "b").status == "retained" and status(p, "b").decided_by == ["d2"]


def test_a_working_source_must_label_every_mention_but_references_may_skip_some():
    with pytest.raises(ValidationError, match="without a working"):
        Case.model_validate({"id": "x", "title": "x", "working_reference": "other-model", "references": {},
                             "occurrences": [ai_occ("a", "d1", Q_A)]})
    c = ai_case(ai_occ("a", "d1", Q_A, references={"human": Q_B}), ai_occ("b", "d1", Q_A),
                references={"human": "a partial human reference"})
    adopt = decision("d1", "select_reference", {"kind": "corpus", "surface": "Alpha", "justification": "j"}, reference="human")
    p = plan(c, [adopt])
    assert status(p, "a").status == "changed" and status(p, "a").dispute == {"human": Label(**Q_B)}
    assert status(p, "b").status == "unresolved" and "has no annotation here" in status(p, "b").reason


def test_an_annotator_panel_is_evidence_and_is_left_out_of_digests_when_absent():
    vote = lambda label, n, surface="Alpha": {"label": label, "annotators": n, "surface": surface}  # noqa: E731
    split = {"size": 3, "marked_by": 3, "disagreement": "entity", "votes": [vote(Q_B, 2), vote(Q_A, 1)]}
    c = ai_case(ai_occ("a", "d1", Q_A, references={"majority": Q_B}, panel=split), references={"majority": "2+ of 3 annotators"})
    assert c.occurrences[0].panel.votes[0].annotators == 2
    assert '"panel"' in c.model_dump_json() and '"panel"' not in ai_case(ai_occ("b", "d1", Q_A)).model_dump_json()
    with pytest.raises(ValidationError):  # a panel without votes says nothing
        ai_case(ai_occ("a", "d1", Q_A, panel={**split, "votes": []}))


def test_the_recorded_aida_cases_keep_their_digests():
    """Bridged regions are drift-checked by digest; schema generalisation must not move them."""
    from app.reference_planner.region_bridge import case_digest
    assert {c: case_digest(load_case(c)) for c in ("england", "osce", "wall-street", "washington", "world-cup")} == {
        "england": "381f2bd3e213e0d2", "osce": "9ae1b419da99e00e", "wall-street": "2f80cb49007cad8c",
        "washington": "b0b785814a9927f5", "world-cup": "429e7e871f4cb0a7"}
