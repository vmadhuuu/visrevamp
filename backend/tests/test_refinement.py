"""Consequence-driven steering: challenge a compiled outcome, propose a refinement, preview it, authorize it.

Real fixtures throughout: the AIDA England (text) and MAmmoTab Los Angeles (table) populations,
reviewer-authored interpretations, and recorded Wikidata answers. No network, no model provider.
"""

import json

import pytest
from sqlalchemy import func, select
from test_convention_compilation import API, kg, spec

from app.db.models import (
    AnnotationCaseRecord,
    ReferenceDecisionVersion,
    ReferenceInterpretationVersion,
)
from app.db.session import SessionLocal
from app.reference_planner.kg import KGUnavailable


def _setup(client, monkeypatch, name: str) -> dict:
    """An authorized convention, an approved interpretation and one compilation, as View 3 makes them."""
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: kg(name))
    case_id = spec(name)["case_id"]
    client.post(f"{API}/cases/{case_id}/region")
    convention = client.post(f"{API}/cases/{case_id}/conventions", json=spec(name)["convention"]).json()
    client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=spec(name)["interpretation"]).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
    compilation = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).json()
    return {"case": case_id, "convention": convention["id"], "interpretation": interpretation["id"], "compilation": compilation}


def _writes():
    with SessionLocal() as db:
        return tuple(db.scalar(select(func.count()).select_from(model)) for model in
                     (ReferenceDecisionVersion, ReferenceInterpretationVersion)) + (
            json.dumps([(r.id, r.current_prediction) for r in db.scalars(select(AnnotationCaseRecord).order_by(AnnotationCaseRecord.id))], default=str),)


def _challenge(client, ids, kind, occurrence_ids, feedback="outside what we meant"):
    response = client.post(f"{API}/interpretations/{ids['interpretation']}/challenges",
                           json={"kind": kind, "occurrence_ids": occurrence_ids, "feedback": feedback, "compilation_id": ids["compilation"]["id"]})
    assert response.status_code == 201, response.text
    return response.json()


def test_text_outside_scope_challenge_suggests_exact_exceptions_and_restrictions_and_previews_them(client, monkeypatch):
    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"])
    assert challenge["status"] == "open" and challenge["baseline"]["compilation_id"] == ids["compilation"]["id"]
    assert challenge["original"][0]["eligibility"] == "needs_review" and challenge["original"][0]["proposal"]["id"] == "Q47762"
    options = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    exception = options[0]
    assert exception["kind"] == "exception" and exception["affected"] == ["aida:1113:12"]
    assert exception["body"]["exceptions"][0]["origin"] == f"challenge {challenge['id']}"
    restriction = next(o for o in options if o["kind"] == "scope_restriction" and o["predicate"]["field"] == "before")
    assert restriction["predicate"] == {"field": "before", "key": None, "op": "ends_with", "values": ["in"], "clause": "",
                                        "origin": f"challenge {challenge['id']}"}
    assert "aida:1113:12" in restriction["affected"]  # every suggestion covers the counterexample and says what else it excludes

    before = _writes()
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": exception["body"]}).json()
    assert preview["complete"] and preview["summary"]["changed"] == 1 and preview["summary"]["precedence_preserved"]
    (diff,) = preview["diffs"]
    assert diff["occurrence_id"] == "aida:1113:12" and "applicability_changed" in diff["changes"]
    assert (diff["before"]["eligibility"], diff["after"]["eligibility"]) == ("needs_review", "not_applicable")
    assert any("exception" in reason and challenge["id"] in reason for reason in diff["because"])
    assert preview["baseline"]["interpretation_version"] == 2 and preview["semantic_adjudication"] == "not_performed"
    assert _writes() == before  # a preview writes nothing


def test_table_exception_withdraws_exactly_one_proposal_then_authorization_recompiles_traceably(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    assert ids["compilation"]["summary"]["proposed_changes"] == 17
    challenge = _challenge(client, ids, "outside_scope", ["mammotab:SDQMMGHJ:14:3"], "the 2008 AL West row is a playoff table quirk")
    exception = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"][0]
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": exception["body"]}).json()
    assert preview["summary"]["by_change"] == {"withdrawn_out_of_scope": 1}
    assert (preview["summary"]["proposals_before"], preview["summary"]["proposals_after"]) == (17, 16)
    assert sum(o["status"] == "changed" for o in preview["candidate_plan"]["outcomes"]) == 16

    drafted = client.patch(f"{API}/challenges/{challenge['id']}", json={"expected_version": 1, "preview": preview["summary"],
                                                                         "action": {"kind": "exception", "description": exception["description"], "body": exception["body"]}}).json()
    assert drafted["status"] == "drafted" and drafted["action"]["body"]["exceptions"][0]["occurrence_id"] == "mammotab:SDQMMGHJ:14:3"
    # A suggested amendment is not an authorized one: View 3 saves it as a proposed version, the reviewer approves it.
    revised = client.patch(f"{API}/interpretations/{ids['interpretation']}", json={"expected_version": 2, "body": exception["body"],
                                                                                   "reason": "refinement from View 4", "challenge_ids": [challenge["id"]]}).json()
    assert (revised["status"], revised["challenges"]) == ("proposed", [challenge["id"]])
    assert client.get(f"{API}/challenges/{challenge['id']}").json()["status"] == "drafted"
    client.post(f"{API}/interpretations/{ids['interpretation']}/approve", json={"expected_version": 3, "reason": "accept the refinement"})
    resolved = client.get(f"{API}/challenges/{challenge['id']}").json()
    assert resolved["status"] == "authorized" and resolved["resolution"]["reference"] == f"interpretation {ids['interpretation']} v4"

    # Recompiling reuses the pinned evidence: the fallback KG is never asked.
    class Unreachable:
        source = "unreachable"

        def select(self, *args):
            raise KGUnavailable("should not be needed")

        def facts(self, *args):
            raise KGUnavailable("should not be needed")

    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: Unreachable())
    recompiled = client.post(f"{API}/interpretations/{ids['interpretation']}/compile", json={}).json()
    assert recompiled["interpretation_version"] == 4 and recompiled["stale"] == []
    assert recompiled["summary"]["proposed_changes"] == 16
    cell = next(a for a in recompiled["assessments"] if a["occurrence_id"] == "mammotab:SDQMMGHJ:14:3")
    assert cell["applicability"]["status"] == "out_of_scope" and challenge["id"] in cell["applicability"]["reasons"][0]


def test_wrong_target_becomes_a_reviewer_decision_that_prevails_never_a_convention_change(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "wrong_target", ["mammotab:SDQMMGHJ:13:3"], "this row is the Dodgers")
    suggestion = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()
    assert "does not reconsider single occurrences" in suggestion["agent"]
    candidates = suggestion["options"][0]["candidates"]
    assert [c["role"] for c in candidates[:2]] == ["proposal", "current"] and candidates[1]["id"] == "Q334634"
    assert any(c["role"] == "linker candidate" for c in candidates)
    decision = {"kind": "explicit_label", "label": {"kind": "entity", "id": "Q334634", "title": "Los Angeles Dodgers"},
                "scope": {"kind": "annotation", "occurrence_ids": ["mammotab:SDQMMGHJ:13:3"]}, "rationale": f"challenge {challenge['id']}"}
    before = _writes()
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"decisions": [decision]}).json()
    (diff,) = preview["diffs"]
    assert diff["occurrence_id"] == "mammotab:SDQMMGHJ:13:3" and diff["changes"][0] == "withheld"
    assert diff["after"]["eligibility"] == "not_eligible" and any("draft-1" in reason for reason in diff["because"])
    assert preview["summary"]["precedence_preserved"] and preview["candidate"]["body_changed"] is False
    assert _writes() == before


def test_insufficient_evidence_withholds_without_claiming_the_target_is_wrong(client, monkeypatch):
    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "insufficient_evidence", ["aida:1078:4"], "one AI source is not enough")
    options = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    withhold = next(o for o in options if o["kind"] == "withhold")
    assert withhold["decisions"][0]["kind"] == "defer"
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"decisions": withhold["decisions"]}).json()
    (diff,) = preview["diffs"]
    assert (diff["before"]["eligibility"], diff["after"]["eligibility"], diff["after"]["planner_status"]) == ("eligible", "not_eligible", "unresolved")
    assert diff["after"]["proposal"]["id"] == "Q47762"  # the proposal is withheld, not declared wrong


def test_existing_human_decisions_stay_protected_under_a_refinement(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    client.post(f"{API}/cases/{ids['case']}/decisions", json={"kind": "explicit_label", "rationale": "the club, by the reviewer",
                                                            "label": {"kind": "entity", "id": "Q334634", "title": "Los Angeles Dodgers"},
                                                            "scope": {"kind": "annotation", "occurrence_ids": ["mammotab:SDQMMGHJ:1:6"]}})
    challenge = _challenge(client, ids, "outside_scope", ["mammotab:SDQMMGHJ:10:6"])
    body = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"][0]["body"]
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": body}).json()
    assert preview["summary"]["precedence_preserved"]
    assert "mammotab:SDQMMGHJ:1:6" not in {d["occurrence_id"] for d in preview["diffs"]}
    kept = next(o for o in preview["candidate_plan"]["outcomes"] if o["occurrence_id"] == "mammotab:SDQMMGHJ:1:6")
    assert kept["proposed"]["id"] == "Q334634"


def test_a_preview_that_needs_unrecorded_knowledge_says_so_instead_of_guessing(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    body = spec("mammotab-los-angeles")["interpretation"]
    body["target"]["constraints"][1]["properties"] = ["P571"]  # a different question: never recorded
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": body}).json()
    assert preview["complete"] is False and "did not record" in preview["reason"] and "diffs" not in preview


@pytest.mark.parametrize("change, message", [
    (lambda b: b["applies_when"].append({"field": "row", "key": "Year", "op": "is_year", "values": [], "clause": ""}), "only for table cells"),
    (lambda b: b["exceptions"].append({"occurrence_id": "aida:9999:9", "reason": "x"}), "no occurrence"),
    (lambda b: b["outside_scope"].append({"field": "before", "op": "matches", "values": ["(a+)+$"], "clause": ""}), ""),
])
def test_an_unsafe_or_impossible_refinement_is_rejected(client, monkeypatch, change, message):
    ids = _setup(client, monkeypatch, "england")
    body = spec("england")["interpretation"]
    body.setdefault("exceptions", [])
    change(body)
    response = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": body})
    assert response.status_code == 422 and message in response.text


def test_a_decision_refinement_is_resolved_once_with_its_reference_and_history_kept(client, monkeypatch):
    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "insufficient_evidence", ["aida:1078:4"])
    resolved = client.post(f"{API}/challenges/{challenge['id']}/resolve",
                           json={"expected_version": 1, "status": "authorized", "reference": "decision dec_x"})
    assert resolved.status_code == 200 and resolved.json()["resolution"] == {"status": "authorized", "reference": "decision dec_x"}
    again = client.post(f"{API}/challenges/{challenge['id']}/resolve", json={"expected_version": 2, "status": "withdrawn", "reference": "x"})
    assert again.status_code == 409
    listed = client.get(f"{API}/cases/england/challenges").json()
    assert [c["status"] for c in listed] == ["authorized"] and listed[0]["original"][0]["proposal"]["id"] == "Q47762"


# ---- an AI revision informed by the challenge --------------------------------------------------

def test_a_challenge_and_its_feedback_inform_an_ai_revision_previewed_and_authorized_like_any_refinement(client, monkeypatch):
    from test_convention_compilation import _FakeClient

    from app.reference_planner import compiler
    from app.reference_planner.interpretation import InterpretationBody, Predicate

    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"], feedback="a place name after 'in' is the country")
    revised = InterpretationBody.model_validate(spec("england")["interpretation"])
    revised.outside_scope.append(Predicate(field="before", op="ends_with", values=["in"], clause="A dateline place name stays the country"))
    fake = _FakeClient(revised)
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    real = compiler.propose
    monkeypatch.setattr(compiler, "propose", lambda *a, **k: real(*a, **{**k, "client": fake}))
    before = _writes()
    option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision").json()
    assert option["kind"] == "agent_revision" and option["proposed_by"]["prompt_version"].endswith("+revision-v1")
    assert _writes() == before  # suggesting stores nothing
    sent = json.loads(fake.calls[0]["input"][1]["content"])
    assert sent["revision"]["challenge"]["feedback"] == "a place name after 'in' is the country"
    assert sent["revision"]["challenge"]["occurrences"][0]["proposed"]  # what the reviewer saw, label-free context
    assert "aida" not in json.dumps(sent["revision"]).lower() and "cleanconll" not in json.dumps(sent).lower()  # no reference source
    # Preview it with the existing what-if, then save it as a proposed version: it is the agent's, unapproved.
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": option["body"]}).json()
    assert preview["complete"] and "aida:1113:12" in [d["occurrence_id"] for d in preview["diffs"]]
    saved = client.patch(f"{API}/interpretations/{ids['interpretation']}", json={
        "expected_version": 2, "body": option["body"], "reason": "AI revision", "challenge_ids": [challenge["id"]], "suggestion_id": option["suggestion_id"]}).json()
    assert saved["state"] == "proposed" and saved["proposed_by"]["kind"] == "agent" and saved["challenges"] == [challenge["id"]]
    assert client.get(f"{API}/challenges/{challenge['id']}").json()["status"] == "open"  # only approval authorizes it
    approved = client.post(f"{API}/interpretations/{ids['interpretation']}/approve", json={"expected_version": 3, "reason": "answers my challenge"}).json()
    assert approved["state"] == "approved"
    assert client.get(f"{API}/challenges/{challenge['id']}").json()["status"] == "authorized"


def test_the_ai_revision_is_unavailable_without_a_provider_and_not_offered_for_missing_evidence(client, monkeypatch):
    from app.core.config import get_settings

    ids = _setup(client, monkeypatch, "england")
    monkeypatch.setattr(get_settings(), "openai_api_key", None)
    scope = _challenge(client, ids, "outside_scope", ["aida:1113:12"])
    assert client.post(f"{API}/challenges/{scope['id']}/agent-revision").status_code == 503
    evidence = _challenge(client, ids, "insufficient_evidence", ["aida:1113:12"])
    assert client.post(f"{API}/challenges/{evidence['id']}/agent-revision").status_code == 409
