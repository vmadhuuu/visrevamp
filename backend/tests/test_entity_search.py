"""View 3's explicit "Search Wikidata": a target no linker offered. Recorded answers (tests/fixtures/kg/
search.json, by scripts/record_entity_search.py); the live path is tested with a mocked transport."""

from pathlib import Path

import httpx

from app.core.config import get_settings
from app.reference_planner.kg import search_entities

API = "/api/reference-plans"
KG = Path(__file__).parent / "fixtures" / "kg"


def test_search_replays_recorded_wikidata_answers_and_says_when_a_query_was_not_recorded(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "reference_kg_replay", str(KG))
    found = client.get(f"{API}/entity-search", params={"q": "First presidency of  Donald Trump"}).json()
    assert found["results"] == [{"id": "Q27809653", "label": "first presidency of Donald Trump", "description": found["results"][0]["description"]}]
    assert found["source"].startswith("recorded Wikidata")
    assert client.get(f"{API}/entity-search", params={"q": "never recorded"}).status_code == 503
    assert client.get(f"{API}/entity-search", params={"q": "x"}).status_code == 422


def test_live_search_reads_wbsearchentities_and_keeps_items_only(monkeypatch):
    monkeypatch.setattr(get_settings(), "reference_kg_replay", None)
    seen = {}

    def answer(request: httpx.Request) -> httpx.Response:
        seen.update(dict(request.url.params))
        return httpx.Response(200, json={"search": [{"id": "Q1", "label": "universe", "description": "totality"}, {"id": "P31", "label": "instance of"}]})

    result = search_entities("universe", client=httpx.Client(transport=httpx.MockTransport(answer)))
    assert seen["action"] == "wbsearchentities" and seen["type"] == "item" and seen["search"] == "universe"
    assert result == {"source": "Wikidata (live)", "results": [{"id": "Q1", "label": "universe", "description": "totality"}]}
