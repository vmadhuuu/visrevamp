import json

import httpx

from app.real_data import entity_labels


def test_placeholder_labels_are_only_ids():
    assert entity_labels.is_placeholder("Wikidata Q743309", "Q743309")
    assert entity_labels.is_placeholder("Q743309", "Q743309")
    assert entity_labels.is_placeholder("", "Q743309")
    assert not entity_labels.is_placeholder("Los Angeles Angels", "Q743309")


def test_display_fills_placeholder_names_without_overwriting_named_links(tmp_path, monkeypatch):
    store = tmp_path / "labels.json"
    store.write_text(json.dumps({"Q743309": {"label": "Los Angeles Angels", "description": "baseball team"}}))
    monkeypatch.setattr(entity_labels, "STORE", store)
    entity_labels._store.cache_clear()
    bare = {"entity_id": "http://www.wikidata.org/entity/Q743309", "label": "Wikidata Q743309"}
    assert entity_labels.display_entity(bare) == {**bare, "label": "Los Angeles Angels", "description": "baseball team"}
    named = {"entity_id": "Q743309", "label": "LA Angels"}
    assert entity_labels.display_entity(named)["label"] == "LA Angels"
    assert entity_labels.display_entity({"entity_id": "Q1", "label": "Wikidata Q1"})["label"] == "Wikidata Q1"
    assert entity_labels.display_entity(None) is None


def test_refresh_fetches_only_missing_ids_and_merges(tmp_path, monkeypatch):
    store = tmp_path / "labels.json"
    store.write_text(json.dumps({"Q1": {"label": "universe", "description": ""}}))
    monkeypatch.setattr(entity_labels, "STORE", store)
    monkeypatch.setattr(entity_labels.time, "sleep", lambda _: None)
    entity_labels._store.cache_clear()
    requested = []

    def reply(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.params["ids"])
        return httpx.Response(200, json={"entities": {"Q743309": {"labels": {"en": {"value": "Los Angeles Angels"}}, "descriptions": {"en": {"value": "baseball team"}}}}})

    with httpx.Client(transport=httpx.MockTransport(reply)) as client:
        result = entity_labels.refresh_entity_labels({"Q1", "Q743309"}, client)
    assert requested == ["Q743309"]
    assert result == {"requested": 1, "stored": 1, "total": 2}
    assert json.loads(store.read_text())["Q743309"]["label"] == "Los Angeles Angels"


def test_source_verified_uri_overrides_conflicting_model_label(tmp_path, monkeypatch):
    verified = tmp_path / "verified.json"
    verified.write_text(json.dumps({"Q25326": {"label": "Mollusca", "description": "phylum of animals"}}))
    monkeypatch.setattr(entity_labels, "VERIFIED_STORE", verified)
    entity_labels._verified_store.cache_clear()
    prediction = {"uri": "http://www.wikidata.org/entity/Q25326", "label": "Actinobacteria"}
    displayed = entity_labels.display_entity(prediction)
    assert displayed == {**prediction, "label": "Mollusca", "description": "phylum of animals"}
    assert prediction["label"] == "Actinobacteria"
