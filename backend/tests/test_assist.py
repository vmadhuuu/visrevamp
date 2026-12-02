"""The challenge assist step (decision 296): what the AI reads for the reviewer when they challenge a repair,
and how every answer is checked before it is shown. Real fixtures (MAmmoTab Los Angeles, AIDA England) and a
fake provider; nothing is stored."""

import json

from test_convention_compilation import spec
from test_refinement import _challenge, _setup, _writes

from app.reference_planner import assist as assist_module
from app.reference_planner.assist import ASSIST_SYSTEM, FixAnswer, FixBatch, PeerAnswer, PeerBatch
from app.reference_planner.cases import load_case
from app.reference_planner.contextual import condition_text
from app.reference_planner.interpretations import convention_text

API = "/api/reference-plans"
LA = "mammotab:SDQMMGHJ:13:3"


class _Router:
    """A provider that answers the challenged-occurrence task with `fix` and each peer batch with `peers(request)`;
    the calls run in parallel, so answers are chosen by the task, not by order."""

    def __init__(self, fix, peers):
        self.fix, self.peers, self.calls = fix, peers, []
        self.responses = self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        system, request = kwargs["input"][0]["content"], json.loads(kwargs["input"][1]["content"])
        answer = self.fix(request) if system == ASSIST_SYSTEM else self.peers(request)
        return type("Parsed", (), {"output_parsed": answer})()


def _provider(monkeypatch, router):
    from app.reference_planner import compiler

    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr(assist_module, "available", lambda: (True, "", "test-model"))
    monkeypatch.setattr(assist_module, "provider_client", lambda: (router, "test-model"))
    return router


def _quote(occurrence_id: str, case_id: str) -> str:
    occurrence = next(o for o in load_case(case_id).occurrences if o.id == occurrence_id)
    return condition_text(occurrence)[:24]


def test_a_wrong_entity_challenge_gets_the_entity_the_note_names_and_the_peers_with_the_same_problem_each_checked(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "wrong_target", [LA], "this row is the Dodgers, not a season")
    seen: dict[str, list[str]] = {}

    def peers(request):
        chunk = [p["occurrence_id"] for p in request["peers"]]
        seen.setdefault("peers", []).extend(chunk)
        answers = []
        for index, peer in enumerate(request["peers"]):
            listed = [c["id"] for c in peer.get("candidates", [])]
            if not seen.get("yes") and listed:  # one established peer: a quotation from its own source and a listed entity
                seen["yes"] = [peer["occurrence_id"]]
                answers.append(PeerAnswer(occurrence_id=peer["occurrence_id"], same_problem="yes", entity_id=listed[0],
                                          quote=_quote(peer["occurrence_id"], ids["case"]), reason="the row names the team"))
            elif index == 1 and not seen.get("made_up"):  # a "yes" quoting text that is not in its source is not established
                seen["made_up"] = [peer["occurrence_id"]]
                answers.append(PeerAnswer(occurrence_id=peer["occurrence_id"], same_problem="yes", entity_id=listed[0] if listed else None,
                                          quote="a sentence that is nowhere in this table", reason="made up"))
            else:
                answers.append(PeerAnswer(occurrence_id=peer["occurrence_id"], same_problem="no", entity_id=None, quote="", reason=""))
        return PeerBatch(peers=answers)

    def fix(request):
        (challenged,) = request["challenged"]
        assert challenged["rejected_entity"] and all(c["id"] != challenged.get("rejected") for c in challenged["candidates"])
        return FixBatch(fixes=[FixAnswer(occurrence_id=LA, entity_id="Q334634", reason="the note and the row name the Dodgers")], search_names=[],
                        note_support="supported", support_quote="not in the table at all", support_reason="the row names the team",
                        conflict_clause="", conflict_reason="")

    router = _provider(monkeypatch, _Router(fix, peers))
    before = _writes()
    result = client.post(f"{API}/challenges/{challenge['id']}/assist").json()
    assert _writes() == before  # read-only
    assert result["mode"] == "ai" and result["model"] == "test-model" and result["prompt_version"] == "challenge-assist-v1"
    assert result["fixes"] == [{"occurrence_id": LA, "entity": {"id": "Q334634", "title": "Los Angeles Dodgers"}, "reason": "the note and the row name the Dodgers"}]
    # A quotation that is not in the source is dropped; the status stands.
    assert result["support"] == {"status": "supported", "reason": "the row names the team", "quote": ""}
    assert result["conflict"] is None
    assert [s["occurrence_id"] for s in result["similar"]] == seen["yes"] and result["similar"][0]["quote"]
    assert result["unclear"] == 1 and result["checked"] == len(seen["peers"]) > 0
    # The model is never shown the rejected entity as a choice, a reference label, or another occurrence's id as its own.
    sent = [json.loads(call["input"][1]["content"]) for call in router.calls]
    challenged = sent[0]["challenged"][0] if "challenged" in sent[0] else next(s for s in sent if "challenged" in s)["challenged"][0]
    rejected = next(c for c in client.get(f"{API}/challenges/{challenge['id']}").json()["original"] if c["occurrence_id"] == LA)["proposal"]["id"]
    assert rejected not in [c["id"] for c in challenged["candidates"]]
    # Candidates are ids, labels and descriptions only: no roles, so no reference (benchmark) label is ever marked or sent.
    assert all(set(c) <= {"id", "label", "description"} for s in sent for item in s.get("challenged", []) + s.get("peers", []) for c in item.get("candidates", []))
    assert '"role"' not in json.dumps(sent)


def test_an_entity_outside_the_list_or_the_rejected_one_is_not_offered_and_a_clause_must_be_the_conventions_own(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "wrong_target", [LA], "the team")
    rejected = client.get(f"{API}/challenges/{challenge['id']}").json()["original"][0]["proposal"]["id"]
    words = convention_text(spec("mammotab-los-angeles")["convention"]).split()
    clause = " ".join(words[:4])

    def fix(entity, conflict):
        return lambda request: FixBatch(fixes=[FixAnswer(occurrence_id=LA, entity_id=entity, reason="")], search_names=[], note_support="unclear",
                                        support_quote="", support_reason="", conflict_clause=conflict, conflict_reason="it says otherwise")

    nobody = lambda request: PeerBatch(peers=[])  # noqa: E731
    for entity in (rejected, "Q999999999"):
        _provider(monkeypatch, _Router(fix(entity, "words that are not in the convention"), nobody))
        result = client.post(f"{API}/challenges/{challenge['id']}/assist").json()
        assert result["fixes"][0]["entity"] is None and result["conflict"] is None
    _provider(monkeypatch, _Router(fix("Q334634", f"“{clause}”"), nobody))
    assert client.post(f"{API}/challenges/{challenge['id']}/assist").json()["conflict"] == {"clause": clause, "reason": "it says otherwise"}


def test_without_a_provider_the_answer_is_deterministic_and_restricted_text_is_never_sent(client, monkeypatch):
    ids = _setup(client, monkeypatch, "england")  # AIDA (Reuters): its text may not be sent
    challenge = _challenge(client, ids, "outside_scope", ["aida:1113:12"], "a place after 'in' is the country")
    router = _provider(monkeypatch, _Router(lambda r: None, lambda r: None))
    result = client.post(f"{API}/challenges/{challenge['id']}/assist").json()
    assert router.calls == [] and result["mode"] == "rules" and "may not be sent" in result["why"]
    # As similar: the occurrences a shared-context condition also reaches, each saying what it shares.
    offered = client.get(f"{API}/challenges/{challenge['id']}/suggestions").json()["options"]
    in_scope = sum(1 for a in ids["compilation"]["assessments"] if a["applicability"]["status"] != "out_of_scope")
    reached = {oid for o in offered if o["kind"] == "scope_restriction" and len(o["affected"]) <= in_scope / 2 for oid in o["extra"]}
    assert {s["occurrence_id"] for s in result["similar"]} == reached and all(s["reason"].startswith("shares ") for s in result["similar"])


def test_missing_evidence_is_withheld_without_a_model_call(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "insufficient_evidence", [LA], "nothing says which")
    router = _provider(monkeypatch, _Router(lambda r: None, lambda r: None))
    result = client.post(f"{API}/challenges/{challenge['id']}/assist").json()
    assert router.calls == [] and result["mode"] == "rules" and result["similar"] == []


def test_when_no_listed_entity_fits_the_named_entity_is_searched_in_wikidata_and_chosen_from_verified_items_only(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "wrong_target", [LA], "the Angels' city, Anaheim")

    class SearchKG:
        searched: list[str] = []

        def search(self, query):
            self.searched.append(query)
            return [{"id": "Q49247", "label": "Anaheim", "description": "city in California"}]

    kg = SearchKG()
    monkeypatch.setattr("app.api.reference_planner._relation_kg", lambda case_id: kg)

    def fix(request):
        listed = [c["id"] for c in request["challenged"][0]["candidates"]]
        if "searched" not in request:  # nothing listed fits: a name to search
            return FixBatch(fixes=[FixAnswer(occurrence_id=LA, entity_id=None, reason="no candidate is Anaheim")], search_names=["Anaheim"],
                            note_support="unclear", support_quote="", support_reason="", conflict_clause="", conflict_reason="")
        assert "Q49247" in listed and request["searched"] == ["Anaheim"]
        return FixBatch(fixes=[FixAnswer(occurrence_id=LA, entity_id="Q49247", reason="the note names Anaheim")], search_names=[],
                        note_support="unclear", support_quote="", support_reason="", conflict_clause="", conflict_reason="")

    _provider(monkeypatch, _Router(fix, lambda request: PeerBatch(peers=[])))
    result = client.post(f"{API}/challenges/{challenge['id']}/assist").json()
    assert kg.searched == ["Anaheim"] and result["searched"] == ["Anaheim"]
    assert result["fixes"][0]["entity"] == {"id": "Q49247", "title": "Anaheim"}
    assert {"id": "Q49247", "title": "Anaheim", "role": "search", "description": "city in California"} in result["candidates"][LA]


def test_peers_off_reads_only_the_challenged_occurrence(client, monkeypatch):
    ids = _setup(client, monkeypatch, "mammotab-los-angeles")
    challenge = _challenge(client, ids, "wrong_target", [LA], "the team")
    fix = lambda request: FixBatch(fixes=[FixAnswer(occurrence_id=LA, entity_id="Q334634", reason="")], search_names=[], note_support="unclear",  # noqa: E731
                                   support_quote="", support_reason="", conflict_clause="", conflict_reason="")
    router = _provider(monkeypatch, _Router(fix, lambda request: PeerBatch(peers=[])))
    result = client.post(f"{API}/challenges/{challenge['id']}/assist", json={"peers": False}).json()
    assert len(router.calls) == 1 and result["checked"] == 0 and result["similar"] == []
    assert result["fixes"][0]["entity"]["id"] == "Q334634"
