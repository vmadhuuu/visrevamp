"""View 1's text context map: label-blind embedding text, a deterministic projection, and an API
that only reads the precomputed file (no model runs while rendering)."""

import inspect

import numpy as np

from app.api import reference_planner as api
from app.reference_planner import context_map
from app.reference_planner.cases import load_case
from app.reference_planner.context_map import (
    context_sentence,
    embedding_text,
    load_context_map,
    project,
    write_map,
)


def test_the_embedded_text_is_the_mention_and_its_sentence_only():
    left = "The match ended late. Coach praised "
    right = " for the win. Fans left happy."
    assert context_sentence(left, "Saban", right) == "Coach praised Saban for the win."
    assert embedding_text("Saban", left, right) == "Mention: Saban\nContext: Coach praised Saban for the win."
    # Label-blind by construction: placement reads no reference, prediction or outcome.
    for fn in (embedding_text, project):
        assert not {"references", "predictions", "label", "outcome", "panel"} & set(inspect.signature(fn).parameters)


def test_projection_is_deterministic_and_bounded():
    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(20, 8)).astype(np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    mentions = [{"id": f"m{i}", "document_id": f"d{i % 3}", "surface": "Alpha", "left": "x ", "right": " y"} for i in range(20)]
    first, again = project(mentions, vectors), project(mentions, vectors)
    assert first["ids"] == [m["id"] for m in mentions]
    assert np.array_equal(first["xs"], again["xs"]) and np.array_equal(first["ys"], again["ys"])
    assert 0 <= first["xs"].min() and first["xs"].max() <= 1


def test_the_api_serves_the_cached_map_and_says_when_it_is_missing(client, tmp_path, monkeypatch):
    monkeypatch.setattr(context_map, "CONTEXT_MAP_DIR", tmp_path)
    monkeypatch.setattr(api, "load_context_map", lambda dataset_id: load_context_map(dataset_id, tmp_path))
    missing = client.get("/api/reference-plans/datasets/msnbc/context-map").json()
    assert missing["available"] is False
    occurrence = load_case("msnbc-alabama").occurrences[0]
    write_map("msnbc", {"dataset_id": "msnbc", "corpus": {"xs": [0.5, 0.1], "ys": [0.5, 0.9]},
                        "review": {"ids": [occurrence.id], "xs": [0.5], "ys": [0.5]}}, tmp_path)
    served = client.get("/api/reference-plans/datasets/msnbc/context-map").json()
    assert served["available"] is True and served["corpus"]["xs"] == [0.5, 0.1]
    # Evidence is attached to the review mentions for drawing, at their cached positions.
    [point] = served["review"]
    assert point["id"] == occurrence.id and point["case_id"] == "msnbc-alabama" and (point["x"], point["y"]) == (0.5, 0.5)
    assert isinstance(point["disputed"], bool) and point["targets"] >= 1 and point["split"] is None
    assert client.get("/api/reference-plans/datasets/nope/context-map").status_code == 404
    load_context_map.cache_clear()


def test_case_summaries_carry_their_review_status(client):
    cases = client.get("/api/reference-plans/cases").json()
    assert all(isinstance(c["decision_count"], int) for c in cases)
