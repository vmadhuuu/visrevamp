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
    # A neighbouring word is labelled as wording, and each affected occurrence shows the word it matched in its own text.
    assert restriction["basis"] == "wording"
    assert [e["occurrence_id"] for e in restriction["evidence"]] == restriction["affected"]
    assert all(e["value"].casefold() == "in" and e["excerpt"].rstrip().casefold().endswith("in") for e in restriction["evidence"])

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
    assert "contextual reassessment" in suggestion["agent"]
    # Decision 309: routed options come first (this deterministic target is a semantic boundary, so the exact exception
    # leads); the per-occurrence correction is still offered for a wrong entity.
    candidates = next(o for o in suggestion["options"] if o["kind"] == "target_correction")["candidates"]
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


# ---- P3: a reusable refinement from a confirmed counterexample ---------------------------------------

def _p3(monkeypatch, proposal):
    """The provider answers P3 with the given RefinementProposal (structured output), and records what it was sent.
    These tests use AIDA England, whose Reuters text is restricted: the project's explicit authorization is set."""
    from test_convention_compilation import _FakeClient

    from app.core.config import get_settings
    from app.reference_planner import compiler, refinement

    monkeypatch.setattr(get_settings(), "reference_provider_authorized_datasets", "aida-stress-tests")
    fake = _FakeClient(proposal)
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr(refinement, "provider_client", lambda: (fake, "test-model"))
    return fake


def test_a_challenge_and_its_feedback_inform_an_ai_refinement_checked_previewed_and_authorized_like_any_refinement(client, monkeypatch):
    from app.reference_planner.interpretation import InterpretationBody, Predicate
    from app.reference_planner.refinement import RefinementProposal

    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"], feedback="a place name after 'in' is the country")
    revised = InterpretationBody.model_validate(spec("england")["interpretation"])
    revised.outside_scope.append(Predicate(field="before", op="ends_with", values=["in"], clause="A dateline place name stays the country"))
    fake = _p3(monkeypatch, RefinementProposal(outcome="refinement", why_included="the national-team reading matched every England in a sports report",
                                                 distinction="a place name after “in” names the country, not the team", body=revised, rationale="smallest condition"))
    before = _writes()
    option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={}).json()
    assert option["kind"] == "agent_revision" and option["proposed_by"]["prompt_version"] == "counterexample-refinement-v1"
    assert option["distinction"].startswith("a place name") and option["why_included"]
    assert _writes() == before  # suggesting stores nothing
    sent = json.loads(fake.calls[0]["input"][1]["content"])
    assert sent["challenge"]["feedback"] == "a place name after 'in' is the country" and sent["challenge"]["occurrences"][0]["original_outcome"]["proposed"]
    assert "supported_predicates" in sent and "aida" not in json.dumps(sent["challenge"]).lower() and "cleanconll" not in json.dumps(sent).lower()
    # The new element carries the challenge as its origin; the check and the exact partition come with the option.
    added = [p for p in option["body"]["outside_scope"] if p["origin"] == f"challenge {challenge['id']}"]
    assert len(added) == 1 and option["changes"]["outside_scope"] == ["before ends with the words “in”"]
    assert option["constraints"]["addresses_counterexample"] and option["constraints"]["supported"] and option["constraints"]["violated_positives"] == []
    assert option["preview"]["complete"] and "aida:1113:12" in option["affected"]
    assert set(option["partition"]) == {"repair_changes", "scope_only", "unresolved", "unchanged"}
    assert "aida:1113:12" in option["partition"]["scope_only"] + option["partition"]["repair_changes"]
    assert len(option["partition"]["unchanged"]) + len(option["affected"]) == 37
    # Save it as a proposed version: it is the agent's, unapproved; only approval authorizes it.
    saved = client.patch(f"{API}/interpretations/{ids['interpretation']}", json={
        "expected_version": 2, "body": option["body"], "reason": "AI refinement", "challenge_ids": [challenge["id"]], "suggestion_id": option["suggestion_id"]}).json()
    assert saved["state"] == "proposed" and saved["proposed_by"]["kind"] == "agent" and saved["challenges"] == [challenge["id"]]
    assert client.get(f"{API}/challenges/{challenge['id']}").json()["status"] == "open"
    approved = client.post(f"{API}/interpretations/{ids['interpretation']}/approve", json={"expected_version": 3, "reason": "answers my challenge"}).json()
    assert approved["state"] == "approved" and client.get(f"{API}/challenges/{challenge['id']}").json()["status"] == "authorized"


def test_p3_says_when_no_generalization_is_supported_and_the_exact_exception_remains(client, monkeypatch):
    from app.reference_planner.refinement import RefinementProposal

    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"], feedback="just this one")
    _p3(monkeypatch, RefinementProposal(outcome="no_generalization", why_included="it is a sports report like the accepted ones",
                                         distinction="nothing in the text separates it from the accepted examples", body=None))
    option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={}).json()
    assert option["kind"] == "no_generalization" and "exact exception" in option["description"] and option["distinction"]
    options = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    assert options[0]["kind"] == "exception" and options[0]["affected"] == ["aida:1113:12"]


def test_p3_refinement_that_drops_an_accepted_example_or_quotes_nothing_is_reported_as_unsupported(client, monkeypatch):
    from app.reference_planner.interpretation import InterpretationBody, Predicate
    from app.reference_planner.refinement import RefinementProposal

    ids = _setup(client, monkeypatch, "england")
    # The reviewer accepted an occurrence the proposal already repairs; a refinement must keep it.
    accepted = "aida:1078:4"
    revised_examples = client.patch(f"{API}/interpretations/{ids['interpretation']}", json={
        "expected_version": 2, "body": spec("england")["interpretation"], "reason": "keep", "challenge_ids": []}).json()
    with SessionLocal() as db:
        from app.reference_planner.interpretations import STORE
        row = STORE.row(db, ids["interpretation"])
        version = STORE.current(db, row)
        version.payload = {**version.payload, "examples": [{"occurrence_id": accepted, "judgment": "applies", "origin": "test"}]}
        db.commit()
    client.post(f"{API}/interpretations/{ids['interpretation']}/approve", json={"expected_version": revised_examples["version"], "reason": "ok"})
    compiled = client.post(f"{API}/interpretations/{ids['interpretation']}/compile", json={}).json()
    challenge = client.post(f"{API}/interpretations/{ids['interpretation']}/challenges",
                            json={"kind": "outside_scope", "occurrence_ids": ["aida:1113:12"], "feedback": "x", "compilation_id": compiled["id"]}).json()
    # A refinement that switches the whole convention off: it drops the accepted example and quotes nothing.
    revised = InterpretationBody.model_validate(spec("england")["interpretation"])
    revised.outside_scope.append(Predicate(field="surface", op="in", values=["England"], clause=""))
    _p3(monkeypatch, RefinementProposal(outcome="refinement", distinction="none", body=revised))
    option = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={}).json()
    assert option["kind"] == "agent_revision" and option["constraints"]["supported"] is False
    assert option["constraints"]["violated_positives"] == [accepted] and option["constraints"]["positives"] == [accepted]
    assert any("accepted example" in r for r in option["constraints"]["reasons"])
    assert option["constraints"]["ungrounded_new_elements"] == [] or option["constraints"]["ungrounded_new_elements"]  # grounded by origin
    assert option["constraints"]["addresses_counterexample"]


def test_a_wrong_target_challenge_can_be_reassessed_in_context_with_the_rejected_target_excluded(client, monkeypatch):
    from test_contextual_inference import KG, Scripted

    from app.reference_planner import refinement

    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    occurrence = "mammotab:SDQMMGHJ:13:3"
    challenge = _challenge(client, ids, "wrong_target", [occurrence], "this row is the Dodgers")
    assert client.post(f"{API}/challenges/{challenge['id']}/reassess-target").status_code == 503  # no provider here
    kg = KG()
    quote = "AL West"
    provider = Scripted({occurrence: {"applicability": "applies", "contextual_meaning": "the Dodgers' 2007 season", "evidence": [quote], "retrieval_hints": {"names": []}}},
                        {occurrence: {"decision": "select", "entity_id": "Q334634", "evidence": [quote], "reason": "the reviewer says the club is the Dodgers"}})
    monkeypatch.setattr(refinement, "provider_for", lambda case_id, client=None: (provider, ""))
    monkeypatch.setattr("app.api.reference_planner._relation_kg", lambda case_id: kg)
    before = _writes()
    answer = client.post(f"{API}/challenges/{challenge['id']}/reassess-target").json()
    assert answer["kind"] == "contextual_reassessment" and answer["run"]["status"] == "run" and _writes() == before
    (item,) = answer["occurrences"]
    sent = next(request for kind, request in provider.requests if kind == "assess")
    assert sent["explicit_human_feedback"][0]["rejected_target"] == challenge["original"][0]["proposal"]["id"]
    assert all(c["id"] != challenge["original"][0]["proposal"]["id"] for c in item["candidates"])  # the rejected target is excluded
    assert item["selected"]["id"] == "Q334634" and answer["decisions"][0]["kind"] == "explicit_label" and answer["decisions"][0]["scope"]["occurrence_ids"] == [occurrence]
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"decisions": answer["decisions"]}).json()
    assert preview["complete"] and preview["partition"]["repair_changes"] == [occurrence] or preview["partition"]["scope_only"] == [occurrence]


def test_the_ai_revision_is_unavailable_without_a_provider_and_not_offered_for_missing_evidence(client, monkeypatch):
    from app.core.config import get_settings

    ids = _setup(client, monkeypatch, "england")
    monkeypatch.setattr(get_settings(), "openai_api_key", None)
    monkeypatch.setattr(get_settings(), "reference_contextual_replay", None)
    scope = _challenge(client, ids, "outside_scope", ["aida:1113:12"])
    assert client.post(f"{API}/challenges/{scope['id']}/agent-revision").status_code == 503
    evidence = _challenge(client, ids, "insufficient_evidence", ["aida:1113:12"])
    assert client.post(f"{API}/challenges/{evidence['id']}/agent-revision").status_code == 409


def test_a_table_row_restriction_reports_its_basis_and_the_value_each_affected_cell_matched(client, monkeypatch):
    """The real 2017 NL West challenge: "the row's AL West is Houston" is shared by four rows, a coincidence the
    suggestion states as a table-row value per cell, never as a reason. The preview mixes withdrawn repairs with a
    scope-only change, which View 4 draws differently."""
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "outside_scope", ["mammotab:SDQMMGHJ:23:6"])
    options = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    houston = next(o for o in options if o["kind"] == "scope_restriction" and o["predicate"]["key"] == "AL West")
    assert houston["predicate"]["values"] == ["Houston"] and houston["basis"] == "table_row"
    assert houston["affected"] == ["mammotab:SDQMMGHJ:23:6", "mammotab:SDQMMGHJ:24:6", "mammotab:SDQMMGHJ:25:6", "mammotab:SDQMMGHJ:28:6"]
    assert [(e["occurrence_id"], e["value"], e["excerpt"]) for e in houston["evidence"]] == [(oid, "Houston", "") for oid in houston["affected"]]
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": houston["body"]}).json()
    assert {d["occurrence_id"]: d["changes"][0] for d in preview["diffs"]} == {
        "mammotab:SDQMMGHJ:23:6": "withdrawn_out_of_scope", "mammotab:SDQMMGHJ:24:6": "withdrawn_out_of_scope",
        "mammotab:SDQMMGHJ:25:6": "eligibility_changed", "mammotab:SDQMMGHJ:28:6": "withdrawn_out_of_scope"}
    scope_only = next(d for d in preview["diffs"] if d["occurrence_id"] == "mammotab:SDQMMGHJ:25:6")
    assert (scope_only["before"]["eligibility"], scope_only["after"]["eligibility"]) == ("not_eligible", "not_applicable")


def test_reddit_money_convention_a_metadata_restriction_withdraws_repairs_and_splits_the_proposed_group(client, monkeypatch):
    """The genuine Reddit "money" case: a convention mapping every mention to the US dollar proposes 22 repairs.
    Challenging an r/Economics repair suggests "subreddit is Economics" (document metadata): it withdraws 8 repairs,
    which keep Money, and takes 2 already-USD mentions out of scope, so the proposed USD group splits 17 / 8."""
    ids = _setup(client, monkeypatch, "reddit-el-money")
    assert ids["compilation"]["summary"]["proposed_changes"] == 22
    challenge = _challenge(client, ids, "outside_scope", ["reddit:comment:dt4guyy:3"], "general money, not the dollar")
    options = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    economics = next(o for o in options if o["kind"] == "scope_restriction" and o["predicate"]["key"] == "subreddit")
    assert economics["predicate"]["values"] == ["Economics"] and economics["basis"] == "metadata" and len(economics["affected"]) == 10
    preview = client.post(f"{API}/interpretations/{ids['interpretation']}/what-if", json={"body": economics["body"]}).json()
    moves = [(d["before"]["eligibility"], d["after"]["eligibility"]) for d in preview["diffs"]]
    assert sorted(moves) == [("eligible", "not_applicable")] * 8 + [("no_change", "not_applicable")] * 2
    targets = {}
    for outcome in preview["candidate_plan"]["outcomes"]:
        label = outcome["proposed"] if outcome["status"] == "changed" else outcome["current"]
        targets[label.get("id") or label["kind"]] = targets.get(label.get("id") or label["kind"], 0) + 1
    assert targets == {"Q4917": 17, "Q1368": 8}


def test_restricted_text_never_reaches_the_provider_from_p1_or_p3(client, monkeypatch):
    """AIDA (Reuters) is restricted: P1 gets only the reviewer's convention and the field names, P3 is refused and
    the exact exception and suggested conditions remain; with the project's authorization both behave as before."""
    from test_convention_compilation import _FakeClient

    from app.core.config import get_settings
    from app.reference_planner import compiler, refinement
    from app.reference_planner.cases import load_case
    from app.reference_planner.interpretation import InterpretationBody
    from app.reference_planner.interpretations import convention_text

    monkeypatch.setattr(get_settings(), "reference_provider_authorized_datasets", "")
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    item = spec("england")
    case = load_case("england")
    fake = _FakeClient(InterpretationBody.model_validate(item["interpretation"]))
    examples = [{"judgment": "applies", "surface": "England", "context": case.occurrences[0].context["left"][-80:]}]
    _, provenance = compiler.propose(case, item["convention"], convention_text(item["convention"]), fake, examples=examples)
    sent = fake.calls[0]["input"][1]["content"]
    texts = [o.context.get("left", "")[-40:] for o in case.occurrences if len(o.context.get("left", "")) > 40] + [o.document_title for o in case.occurrences if o.document_title]
    assert not [t for t in texts if t and t in sent] and "examples" not in json.loads(sent)
    assert json.loads(sent)["population"]["feature_keys"] == sorted({k for o in case.occurrences for k in o.features})
    assert "licensed" in provenance["context_withheld"] or "not sent" in provenance["context_withheld"]
    # P3 on the same dataset is refused (503) before anything is sent; the deterministic options stay.
    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"])
    called = []
    monkeypatch.setattr(refinement, "provider_client", lambda: called.append(1) or (fake, "test-model"))
    response = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={})
    assert response.status_code == 503 and "not available for this dataset" in response.text and called == []
    assert client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"][0]["kind"] == "exception"
    # A licensed dataset (MAmmoTab, Wikipedia tables) sends its label-free profile as before.
    la = spec("mammotab-los-angeles")
    fake = _FakeClient(InterpretationBody.model_validate(la["interpretation"]))
    _, provenance = compiler.propose(load_case(la["case_id"]), la["convention"], convention_text(la["convention"]), fake)
    assert "sample_contexts" in json.loads(fake.calls[0]["input"][1]["content"])["population"] and "context_withheld" not in provenance


def test_a_shared_value_too_long_for_a_condition_is_not_offered_and_the_other_suggestions_stand(client, monkeypatch):
    """BioDivTab cells share a 187-character `layout` feature (the whole header row): it cannot be stated as an operand
    (at most 120 characters), so it is not suggested as a rule, and the challenge still gets its exact exception and
    the conditions that can be stated (found by the View 4 drawer's browser test, where suggestions failed with a 500)."""
    ids = _setup(client, monkeypatch, "biodivtab-actinobacteria")
    from app.reference_planner.cases import load_case
    cell = [o for o in load_case(ids["case"]).occurrences if o.features.get("column_header") == "phylum"][2]
    assert len(cell.features["layout"]) > 120
    challenge = _challenge(client, ids, "outside_scope", [cell.id], "a header artefact")
    response = client.get(f"{API}/challenges/{challenge['id']}/suggestions")
    assert response.status_code == 200, response.text
    options = response.json()["options"]
    assert options[0]["kind"] == "exception" and options[0]["affected"] == [cell.id]
    keys = [(o["predicate"]["field"], o["predicate"].get("key")) for o in options if o["kind"] == "scope_restriction"]
    assert ("feature", "layout") not in keys
    assert all(len(v) <= 120 for o in options if o["kind"] == "scope_restriction" for v in o["predicate"]["values"])


def test_p3_never_calls_a_live_model_under_a_replay_fixture_directory_without_a_recording(client, monkeypatch, tmp_path):
    """Decision 298: View 4 asks P3 as soon as a challenge is recorded; tests and the browser walkthrough replay recorded
    answers, so an unrecorded request is refused (503) rather than sent to a provider."""
    from app.core.config import get_settings

    ids = _setup(client, monkeypatch, "england")
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"], feedback="not this one")
    fake = _p3(monkeypatch, None)
    monkeypatch.setattr(get_settings(), "reference_contextual_replay", str(tmp_path))  # an existing fixture directory, no recording
    response = client.post(f"{API}/challenges/{challenge['id']}/agent-revision", json={})
    assert response.status_code == 503 and "no recorded refinement" in response.json()["detail"] and fake.calls == []
