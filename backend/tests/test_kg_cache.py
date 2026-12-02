"""Wikidata answers are cached per entity AND per property read.

The bug this guards against (Reddit "money", a live session): a draft preview of a reading that used
P2378 cached the US dollar's statements for the properties it asked; re-previewing the same convention
with P562 reused that entry as if complete and reported "United States dollar has no P562 statement",
so a correct reading proposed nothing until the backend restarted. A property that was never read is
unknown, not absent: it is fetched (live caches) or reported as a gap (pinned snapshots), never assumed.
"""

import copy
import json

from test_convention_compilation import API, spec

from app.db.models import ReferenceCompilation
from app.db.session import SessionLocal
from app.reference_planner import interpretations
from app.reference_planner.kg import ChainKG, RecordingKG, ReplayKG, merge_snapshot

USD, MONEY, CURRENCY, FED, US = "Q4917", "Q1368", "Q8142", "Q53536", "Q30"
# A Wikidata stand-in with the real statements that matter here (checked live on 2026-11-07).
ENTITIES = {
    USD: {"label": "United States dollar", "claims": {"P31": [CURRENCY], "P562": [FED], "P17": [US]}},
    MONEY: {"label": "money", "claims": {"P31": ["Q1643989"]}},
    CURRENCY: {"label": "currency", "claims": {"P31": ["Q24017414"]}},
    FED: {"label": "Federal Reserve System", "claims": {"P31": ["Q66344"]}},
    US: {"label": "United States", "claims": {"P31": ["Q6256"]}},
    "Q1747582": {"label": "Federal Reserve Note", "claims": {"P31": ["Q41207"], "P562": [FED]}},  # also issued by the Fed
    "Q4916": {"label": "euro", "claims": {"P31": [CURRENCY]}},  # another currency
}


class FakeWikidata:
    """Answers like Wikidata: only the requested properties' statements, and counts every read."""

    source = "Wikidata (test stand-in)"

    def __init__(self):
        self.fact_calls: list[tuple[tuple[str, ...], tuple[str, ...]]] = []
        self.select_calls = 0

    def select(self, instance_of, constraints):
        self.select_calls += 1
        hits = []
        for entity, record in ENTITIES.items():
            if instance_of and not set(instance_of) & set(record["claims"].get("P31", [])):
                continue
            if all(any(str(value) in record["claims"].get(p, []) for p in props) for props, _, value in constraints):
                hits.append(entity)
        return hits

    def facts(self, ids, properties):
        self.fact_calls.append((tuple(ids), tuple(properties)))
        return {i: {"label": ENTITIES[i]["label"], "description": "",
                    "claims": {p: v for p, v in ENTITIES[i]["claims"].items() if p in properties}} for i in ids if i in ENTITIES}


def _money(prop: str) -> dict:
    body = copy.deepcopy(spec("reddit-el-money")["interpretation"])
    body["target"]["constraints"][0]["properties"] = [prop]
    return body


# ---- the cache primitives ----------------------------------------------------------------------------

def test_a_property_never_read_is_fetched_and_merged_while_a_read_absence_is_kept():
    inner = FakeWikidata()
    kg = RecordingKG(inner)
    kg.facts([USD], ["P2378", "P31"])
    assert kg.entities[USD]["claims"] == {"P31": [CURRENCY]}  # read: USD has no P2378 statement
    kg.facts([USD], ["P562", "P31"])  # P562 was never read: fetched, not assumed absent
    assert len(inner.fact_calls) == 2 and kg.entities[USD]["claims"] == {"P31": [CURRENCY], "P562": [FED]}
    kg.facts([USD], ["P2378"])  # read before, with no statement: a confirmed absence, not refetched
    assert len(inner.fact_calls) == 2
    assert kg.snapshot()["fetched"][USD] == ["P2378", "P31", "P562"]


def test_a_pinned_snapshot_reports_an_unread_property_as_a_gap_and_legacy_snapshots_replay_as_pinned():
    recorded = {"selects": {}, "facts": {USD: {"label": "United States dollar", "claims": {"P31": [CURRENCY]}}}}
    strict = ReplayKG({**recorded, "fetched": {USD: ["P2378", "P31"]}})
    assert strict.facts([USD], ["P2378"]) == {USD: recorded["facts"][USD]}  # read: absence stands
    assert strict.facts([USD], ["P562"]) == {} and strict.unrecorded == {USD}  # never read: unknown, a gap
    legacy = ReplayKG(recorded)  # recorded before properties were tracked: replays exactly as pinned
    assert legacy.facts([USD], ["P562"]) == {USD: recorded["facts"][USD]} and legacy.unrecorded == set()


def test_a_chained_live_kg_answers_what_the_snapshot_did_not_read():
    recorded = {"selects": {}, "facts": {USD: {"label": "United States dollar", "claims": {"P31": [CURRENCY]}}}}
    inner = FakeWikidata()
    chained = ChainKG(ReplayKG({**recorded, "fetched": {USD: ["P31"]}}), inner)
    assert chained.facts([USD], ["P31"]) == {USD: recorded["facts"][USD]} and inner.fact_calls == []
    assert chained.facts([USD], ["P562"])[USD]["claims"] == {"P562": [FED]} and inner.fact_calls == [((USD,), ("P562",))]
    # A legacy snapshot chained to a live KG trusts only the statements it holds.
    inner = FakeWikidata()
    legacy = ChainKG(ReplayKG(recorded), inner)
    legacy.facts([USD], ["P31"])
    assert inner.fact_calls == []
    legacy.facts([USD], ["P562"])
    assert inner.fact_calls == [((USD,), ("P562",))]


def test_merging_snapshots_unions_statements_and_read_properties_per_entity():
    cache = {"source": "s", "selects": {}, "facts": {}, "fetched": {}}
    merge_snapshot(cache, {"selects": {"a": [USD]}, "facts": {USD: {"label": "USD", "claims": {"P31": [CURRENCY]}}}, "fetched": {USD: ["P2378", "P31"]}})
    merge_snapshot(cache, {"selects": {"b": []}, "facts": {USD: {"label": "USD", "claims": {"P562": [FED]}}}, "fetched": {USD: ["P562"]}})
    assert cache["facts"][USD]["claims"] == {"P31": [CURRENCY], "P562": [FED]}
    assert cache["fetched"][USD] == ["P2378", "P31", "P562"] and set(cache["selects"]) == {"a", "b"}


# ---- the reported sequence, end to end through the API ------------------------------------------------

def test_reddit_money_previewing_p2378_then_p562_in_one_session_proposes_the_us_dollar(client, monkeypatch):
    """The exact live sequence, without restarting: the AI's P2378 reading proposes nothing (no currency
    has P2378 = Federal Reserve), then the P562 reading proposes the 22 repairs Wikidata supports."""
    wikidata = FakeWikidata()
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: wikidata)
    monkeypatch.setattr(interpretations, "_PREVIEW_KG", {})
    convention = spec("reddit-el-money")["convention"]
    first = client.post(f"{API}/cases/reddit-el-money/convention-drafts/preview", json={"convention": convention, "body": _money("P2378"), "examples": []}).json()
    assert first["summary"]["eligibility"] == {"not_eligible": 25}
    assert {a["eligibility"]["reasons"][0] for a in first["assessments"]} == {"no target established: no entity in the knowledge graph satisfies the target rule"}
    second = client.post(f"{API}/cases/reddit-el-money/convention-drafts/preview", json={"convention": convention, "body": _money("P562"), "examples": []}).json()
    assert second["summary"]["eligibility"] == {"eligible": 22, "no_change": 3}
    assert any(USD in ids and "P562" in props for ids, props in wikidata.fact_calls)  # read, not assumed absent
    cached = interpretations._PREVIEW_KG["reddit-el-money"]
    assert {"P2378", "P562"} <= set(cached["fetched"][USD]) and cached["facts"][USD]["claims"]["P562"] == [FED]


def test_a_revised_reading_needing_a_new_property_recompiles_from_live_answers_and_a_pinned_what_if_reports_the_gap(client, monkeypatch):
    """Refinement recompilation: the new compilation fetches the property its pinned predecessor never read
    and records it in its own snapshot; the predecessor's snapshot is never altered. A what-if pinned to
    the old compilation cannot answer the new property and says so instead of guessing."""
    wikidata = FakeWikidata()
    monkeypatch.setattr("app.api.reference_planner.compile_kg", lambda case_id: wikidata)
    convention = client.post(f"{API}/cases/reddit-el-money/conventions", json=spec("reddit-el-money")["convention"]).json()
    client.post(f"{API}/conventions/{convention['id']}/authorize", json={"expected_version": 1, "reason": "ok"})
    interpretation = client.post(f"{API}/conventions/{convention['id']}/interpretations", json=_money("P562")).json()
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 1, "reason": "ok"})
    first = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).json()
    assert first["summary"]["proposed_changes"] == 22
    def snapshot_of(compilation_id: str) -> str:
        with SessionLocal() as db:
            return json.dumps(db.get(ReferenceCompilation, compilation_id).kg_snapshot, sort_keys=True)
    pinned = snapshot_of(first["id"])
    assert USD in json.loads(pinned)["fetched"] and "P17" not in json.loads(pinned)["fetched"][USD]

    revised = _money("P562")
    revised["target"]["constraints"].append({"properties": ["P17"], "compare": "entity", "clause": "the United States dollar",
                                            "value": {"source": "literal", "entity": {"id": US, "label": "United States"}}})
    gap = client.post(f"{API}/interpretations/{interpretation['id']}/what-if", json={"body": revised, "compilation_id": first["id"]}).json()
    assert gap["complete"] is False and "knowledge-graph answers" in gap["reason"]  # unknown, not "no P17"

    client.patch(f"{API}/interpretations/{interpretation['id']}", json={"expected_version": 2, "body": revised, "reason": "add the country"})
    client.post(f"{API}/interpretations/{interpretation['id']}/approve", json={"expected_version": 3, "reason": "ok"})
    calls = len(wikidata.fact_calls)
    second = client.post(f"{API}/interpretations/{interpretation['id']}/compile", json={}).json()
    assert second["summary"]["proposed_changes"] == 22  # P17 was fetched for the new compilation, not assumed absent
    assert any(USD in ids and "P17" in props for ids, props in wikidata.fact_calls[calls:])
    assert snapshot_of(first["id"]) == pinned  # the earlier compilation's evidence is never altered
    assert "P17" in json.loads(snapshot_of(second["id"]))["fetched"][USD]  # the new one records what it read


# ---- the compiler's relation check (the error that started it) --------------------------------------

class _CheckedWikidata(FakeWikidata):
    """The stand-in, plus Wikidata's property metadata, as the relation check reads it."""

    client = object()  # marks a KG the relation check can ask (a live one); never used directly here


def _relation_stubs(monkeypatch):
    from app.reference_planner import compiler
    info = {"P2378": {"label": "issued by", "datatype": "wikibase-item", "subject_types": ["Q853614", "Q43812"]},
            "P562": {"label": "central bank/issuer", "datatype": "wikibase-item", "subject_types": [CURRENCY]}}
    monkeypatch.setattr(compiler, "property_info", lambda kg, pids: {p: info[p] for p in pids if p in info})
    monkeypatch.setattr(compiler, "connecting_properties", lambda kg, types, value: [{"id": "P562", "label": "central bank/issuer", "count": 1}]
                        if CURRENCY in types and value == FED else [])
    monkeypatch.setattr(compiler, "available", lambda: (True, "", "test-model"))
    return compiler


def _propose(compiler, client, kg):
    from app.reference_planner.cases import load_case
    from app.reference_planner.interpretations import convention_text
    item = spec("reddit-el-money")
    return compiler.propose(load_case(item["case_id"]), item["convention"], convention_text(item["convention"]), client, kg=kg)


def test_the_compiler_replaces_a_relation_wikidata_does_not_have_with_one_it_does(monkeypatch):
    """The AI maps "the currency the Federal Reserve issues" to P2378 (issued by), which no currency has. The
    check finds that, retrieves the property that does link currencies to the Federal Reserve (P562) and
    asks once more; the answer is verified before it is returned."""
    from test_convention_compilation import _FakeClient

    from app.reference_planner.interpretation import InterpretationBody
    compiler = _relation_stubs(monkeypatch)
    client = _FakeClient(InterpretationBody.model_validate(_money("P2378")), InterpretationBody.model_validate(_money("P562")))
    body, provenance = _propose(compiler, client, _CheckedWikidata())
    assert body.target.constraints[0].properties == ["P562"]
    assert provenance["relations_checked"] is True and provenance["unsupported"] == []
    assert provenance["relations_retried"] == ["target.constraints[0]"]
    feedback = client.calls[1]["input"][-1]["content"]
    assert "no currency (Q8142) has P2378 = Federal Reserve System (Q53536)" in feedback and "P562 (central bank/issuer)" in feedback


def test_a_relation_still_unsupported_after_the_retry_is_reported_not_passed_off_as_confident(monkeypatch):
    from test_convention_compilation import _FakeClient

    from app.reference_planner.interpretation import InterpretationBody
    compiler = _relation_stubs(monkeypatch)
    wrong = InterpretationBody.model_validate(_money("P2378"))
    body, provenance = _propose(compiler, _FakeClient(wrong, wrong), _CheckedWikidata())
    assert provenance["relations_checked"] is True
    (issue,) = provenance["unsupported"]
    assert issue["message"] == "No currency in Wikidata is linked to Federal Reserve System by “issued by”."
    assert issue["element"] == "target.constraints[0]" and "P562" in issue["detail"]


def test_without_a_live_kg_the_relation_check_claims_nothing(monkeypatch):
    from test_convention_compilation import _FakeClient

    from app.reference_planner.interpretation import InterpretationBody
    compiler = _relation_stubs(monkeypatch)
    client = _FakeClient(InterpretationBody.model_validate(_money("P2378")))
    _, provenance = _propose(compiler, client, ReplayKG({"selects": {}, "facts": {}}))
    assert provenance == {**provenance, "relations_checked": False, "unsupported": []} and len(client.calls) == 1


def test_a_target_that_matches_several_entities_is_narrowed_once_with_the_real_matches_or_reported_ambiguous(monkeypatch):
    """The live revision dropped the target's type: "issuer = Federal Reserve" alone matches the US dollar and
    the Federal Reserve Note, so every occurrence would abstain. The check lists the matches and their types,
    asks once, and reports the ambiguity if it remains."""
    from test_convention_compilation import _FakeClient

    from app.reference_planner.interpretation import InterpretationBody
    compiler = _relation_stubs(monkeypatch)
    untyped = _money("P562")
    untyped["target"]["instance_of"] = []
    client = _FakeClient(InterpretationBody.model_validate(untyped), InterpretationBody.model_validate(_money("P562")))
    body, provenance = _propose(compiler, client, _CheckedWikidata())
    assert [t.id for t in body.target.instance_of] == [CURRENCY] and provenance["relations_retried"] == ["target"] and provenance["unsupported"] == []
    assert "Federal Reserve Note (Q1747582" in client.calls[1]["input"][-1]["content"]
    still = InterpretationBody.model_validate(untyped)
    _, provenance = _propose(compiler, _FakeClient(still, still), _CheckedWikidata())
    assert provenance["unsupported"][0]["message"] == "It matches 2 Wikidata entities (United States dollar, Federal Reserve Note), so none is chosen."


def test_a_field_mapped_class_that_singles_out_no_entity_is_flagged(monkeypatch):
    """Seen live (4 of 5 readings of "…except in r/Economics, where money is the general concept"): the AI
    mapped each subreddit to a class (politics → P31 = currency), which matches every currency, so all 25
    occurrences abstained silently. Every mapped value is simulated; none singles one entity out."""
    from test_convention_compilation import _FakeClient

    from app.reference_planner.interpretation import InterpretationBody
    compiler = _relation_stubs(monkeypatch)
    mapped = _money("P562")
    mapped["target"]["instance_of"] = []
    mapped["target"]["constraints"] = [{"properties": ["P31"], "compare": "entity", "clause": "the United States dollar", "value": {
        "source": "field", "field": "feature", "key": "subreddit", "parse": "entity",
        "map": [{"when": "politics", "entity": {"id": CURRENCY, "label": "currency"}}, {"when": "news", "entity": {"id": CURRENCY, "label": "currency"}}]}}]
    still = InterpretationBody.model_validate(mapped)
    _, provenance = _propose(compiler, _FakeClient(still, still), _CheckedWikidata())
    assert provenance["unsupported"][0]["message"] == "For no value of subreddit does it single out one Wikidata entity, so none is chosen."
    assert "subreddit “politics” → 2 entities" in provenance["unsupported"][0]["detail"]
