"""Annotation conventions: recorded human intent that never executes on its own.

A convention is text with a versioned ledger (draft -> authorized -> retracted, undo keeps history).
The planner never reads it: saving or authorizing one leaves every plan unchanged. It becomes
"referenced" only when an active saved decision cites it, and then the decision is what executes.
"""

import pytest
from sqlalchemy import func, select

from app.db.models import ReferenceConventionVersion, ReferenceDecisionVersion
from app.db.session import SessionLocal

API = "/api/reference-plans"
CONVENTION = {
    "statement": "“OSCE” names the organisation, never the summit or a mission.",
    "applies_when": "news text naming the OSCE",
    "granularity": "the organisation itself",
    "authority": "project annotation guideline §2",
    "exceptions": "a named mission links to the mission",
}
DECISION = {"kind": "select_reference", "reference": "cleanconll", "rationale": "CleanCoNLL governs OSCE",
            "scope": {"kind": "corpus", "surface": "OSCE", "justification": "one organisation; one policy"}}


def _plan(client, case_id="osce"):
    plan = client.get(f"{API}/cases/{case_id}/plan").json()
    return plan["counts"], plan["outcomes"]


def _versions():
    with SessionLocal() as db:
        return (db.scalar(select(func.count()).select_from(ReferenceDecisionVersion)),
                db.scalar(select(func.count()).select_from(ReferenceConventionVersion)))


def _summary(client, case_id):
    return next(item for item in client.get(f"{API}/cases").json() if item["id"] == case_id)


@pytest.mark.parametrize("case_id", ["osce", "mammotab-los-angeles"])
def test_a_saved_or_authorized_convention_changes_no_plan_in_either_medium(client, case_id):
    before = _plan(client, case_id)
    created = client.post(f"{API}/cases/{case_id}/conventions", json=CONVENTION)
    assert created.status_code == 201, created.text
    convention = created.json()
    assert (convention["status"], convention["state"], convention["version"]) == ("draft", "draft", 1)
    assert convention["implemented_by"] == []
    assert _plan(client, case_id) == before
    assert client.get(f"{API}/cases/{case_id}/decisions").json() == []
    assert _summary(client, case_id)["convention_states"] == {"draft": 1}

    authorized = client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "lead approved"})
    assert authorized.status_code == 200, authorized.text
    assert (authorized.json()["status"], authorized.json()["state"]) == ("authorized", "authorized")
    assert _plan(client, case_id) == before  # authorized text is still not referenced
    assert _summary(client, case_id)["convention_states"] == {"authorized": 1}


def test_only_a_citing_saved_decision_makes_a_convention_referenced(client):
    convention = client.post(f"{API}/cases/osce/conventions", json=CONVENTION).json()
    cid = convention["id"]
    # A draft cannot be cited: it was saved as text, never authorized.
    assert client.post(f"{API}/cases/osce/decisions", json={**DECISION, "convention_id": cid}).status_code == 409
    assert client.post(f"{API}/cases/osce/decisions", json={**DECISION, "convention_id": "conv_unknown"}).status_code == 404
    other = client.post(f"{API}/cases/wall-street/conventions", json=CONVENTION).json()
    client.post(f"{API}/conventions/{other['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    assert client.post(f"{API}/cases/osce/decisions", json={**DECISION, "convention_id": other["id"]}).status_code == 404

    client.post(f"{API}/conventions/{cid}/authorize", json={"expected_version": 1, "reason": "lead approved"})
    uncited = client.post(f"{API}/cases/osce/preview", json={"draft_decisions": [DECISION]}).json()
    cited = client.post(f"{API}/cases/osce/preview", json={"draft_decisions": [{**DECISION, "convention_id": cid}]}).json()
    assert cited["outcomes"] == uncited["outcomes"]  # the citation is provenance; the planner never reads it

    saved = client.post(f"{API}/cases/osce/decisions", json={**DECISION, "convention_id": cid})
    assert saved.status_code == 201, saved.text
    did = saved.json()["id"]
    assert saved.json()["convention_id"] == cid
    listed = client.get(f"{API}/cases/osce/conventions").json()[0]
    assert (listed["state"], listed["implemented_by"]) == ("referenced", [did])
    assert _summary(client, "osce")["convention_states"] == {"referenced": 1}

    # Retracting the decision leaves the convention authorized but not referenced.
    client.post(f"{API}/decisions/{did}/retract", json={"expected_version": 1, "reason": "withdrawn"})
    assert client.get(f"{API}/cases/osce/conventions").json()[0]["state"] == "authorized"


def test_convention_edits_are_versioned_conflict_checked_and_undoable(client):
    cid = client.post(f"{API}/cases/osce/conventions", json=CONVENTION).json()["id"]
    client.post(f"{API}/conventions/{cid}/authorize", json={"expected_version": 1, "reason": "approved"})
    revised = client.patch(f"{API}/conventions/{cid}", json={"expected_version": 2, "reason": "narrower",
                                                             "convention": {**CONVENTION, "applies_when": "headlines only"}})
    assert revised.status_code == 200, revised.text
    # An authorization covers the text that was authorized, not later edits.
    assert (revised.json()["version"], revised.json()["status"]) == (3, "draft")
    stale = client.patch(f"{API}/conventions/{cid}", json={"expected_version": 2, "reason": "stale", "convention": CONVENTION})
    assert stale.status_code == 409
    undone = client.post(f"{API}/conventions/{cid}/revert", json={"expected_version": 3, "reason": "undo"})
    assert (undone.json()["status"], undone.json()["applies_when"]) == ("authorized", CONVENTION["applies_when"])
    retracted = client.post(f"{API}/conventions/{cid}/retract", json={"expected_version": 4, "reason": "withdrawn"})
    assert retracted.json()["state"] == "retracted"
    assert client.post(f"{API}/conventions/{cid}/authorize", json={"expected_version": 5, "reason": "again"}).status_code == 409
    assert "convention_states" in _summary(client, "osce") and _summary(client, "osce")["convention_states"] == {}
    history = client.get(f"{API}/conventions/{cid}/versions").json()
    assert [v["action"] for v in history] == ["created", "authorized", "revised", "reverted", "retracted"]
    assert history[3]["convention"] == history[1]["convention"]  # undo restores; history keeps everything


def test_a_retracted_convention_leaves_its_saved_decisions_as_they_are(client):
    cid = client.post(f"{API}/cases/osce/conventions", json=CONVENTION).json()["id"]
    client.post(f"{API}/conventions/{cid}/authorize", json={"expected_version": 1, "reason": "approved"})
    client.post(f"{API}/cases/osce/decisions", json={**DECISION, "convention_id": cid})
    planned = _plan(client)
    client.post(f"{API}/conventions/{cid}/retract", json={"expected_version": 2, "reason": "withdrawn"})
    # The decision is what executes; withdrawing the text does not silently undo it.
    assert _plan(client) == planned
    assert client.get(f"{API}/cases/osce/decisions").json()[0]["status"] == "active"


def test_a_decision_without_a_convention_serialises_as_before(client):
    before = _versions()
    response = client.post(f"{API}/cases/osce/decisions", json=DECISION)
    assert "convention_id" not in response.json()
    assert _versions() == (before[0] + 1, before[1])  # writing a decision writes no convention
