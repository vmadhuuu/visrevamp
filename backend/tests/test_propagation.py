from app.propagation.strategy import normalized_weighted_score


def test_same_value_same_column_similar_context_is_recommended(preview):
    recommended = [c for c in preview["candidates"] if c["category"] == "recommended"]
    assert len(recommended) >= 2
    assert any(
        e["type"] == "row_context"
        for candidate in recommended
        for e in candidate["supporting_evidence"]
    )


def test_same_surface_form_conflicting_context_not_blindly_propagated(preview):
    newspaper = next(
        c for c in preview["candidates"] if c["row_context"].get("kind") == "newspaper"
    )
    assert newspaper["category"] != "recommended"
    assert any(e["type"] == "row_context_conflict" for e in newspaper["conflicting_evidence"])


def test_active_exception_is_excluded(preview):
    misspelling = next(c for c in preview["candidates"] if c["raw_value"] == "Triumf")
    assert misspelling["category"] == "excluded"
    assert misspelling["hard_exclusion_reason"] == "active_user_exception"


def test_strong_type_incompatibility_is_review_or_excluded(preview):
    newspaper = next(
        c for c in preview["candidates"] if c["row_context"].get("kind") == "newspaper"
    )
    assert newspaper["category"] in {"review", "excluded"}
    assert newspaper["propagation_score"] < 0.78


def test_cea_correction_can_trigger_cta_review_without_change(preview):
    suggestion = [
        c for c in preview["candidates"] if c["representative_group_id"] == "column-type-review"
    ]
    # Both labels are organization-like in the default repair, so the engine correctly does not fabricate one.
    assert not suggestion


def test_cea_correction_trigger_cta_review_for_incompatible_type(client, demo):
    response = client.post(
        "/api/corrections/preview",
        json={
            "target_annotation_id": demo["target"]["id"],
            "proposed_label": {
                "uri": "http://www.wikidata.org/entity/Q214839",
                "text": "The Triumph (newspaper)",
                "kg_source": "Wikidata",
            },
            "table_version": demo["table"]["current_version"],
        },
    ).json()
    suggestion = next(
        c for c in response["candidates"] if c["representative_group_id"] == "column-type-review"
    )
    assert suggestion["category"] == "review"
    assert suggestion["user_decision"] == "reject"


def test_cta_correction_identifies_incompatible_ceas(client, demo):
    cta = next(
        a
        for a in demo["annotations"]
        if a["task_type"] == "CTA" and a["label_text"] == "organization"
    )
    response = client.post(
        "/api/corrections/preview",
        json={
            "target_annotation_id": cta["id"],
            "proposed_label": {
                "uri": "http://www.wikidata.org/entity/Q515",
                "text": "city",
                "kg_source": "Wikidata",
            },
            "table_version": demo["table"]["current_version"],
        },
    )
    assert response.status_code == 200
    candidates = response.json()["candidates"]
    assert any(
        e["type"] == "type_incompatibility" for c in candidates for e in c["conflicting_evidence"]
    )


def test_missing_evidence_is_not_supporting():
    score, contributions, missing = normalized_weighted_score(
        {"a": 1.0, "b": None}, {"a": 0.5, "b": 0.5}
    )
    assert score == 1.0
    assert "b" in missing
    assert "b" not in contributions


def test_weight_renormalization():
    score, contributions, _ = normalized_weighted_score(
        {"a": 0.5, "b": None, "c": 1.0}, {"a": 0.2, "b": 0.5, "c": 0.3}
    )
    assert score == 0.8
    assert contributions == {"a": 0.2, "c": 0.6}
