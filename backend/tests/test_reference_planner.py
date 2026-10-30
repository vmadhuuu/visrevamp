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
