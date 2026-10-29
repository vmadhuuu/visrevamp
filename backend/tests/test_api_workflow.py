def test_load_table_is_paginated(client, demo):
    response = client.get(f"/api/tables/{demo['table']['id']}/rows?offset=1&limit=2")
    assert response.status_code == 200
    assert len(response.json()["items"]) == 2
    assert response.json()["total"] == 240


def test_preview_has_all_three_categories(preview):
    assert set(preview["candidate_counts"]) == {"recommended", "review", "excluded"}
    assert all(
        preview["candidate_counts"][category] > 0 for category in preview["candidate_counts"]
    )


def test_decisions_apply_only_approved_and_undo_exactly(client, demo, preview):
    before = {a["id"]: a for a in demo["annotations"]}
    recommended = [c for c in preview["candidates"] if c["category"] == "recommended"]
    extra = next(c for c in recommended if c["target_annotation_id"] != demo["target"]["id"])
    assert (
        client.patch(
            f"/api/propagation-runs/{preview['id']}/candidates/{extra['id']}",
            json={"decision": "accept"},
        ).status_code
        == 200
    )
    review = next(c for c in preview["candidates"] if c["category"] == "review")
    client.patch(
        f"/api/propagation-runs/{preview['id']}/candidates/{review['id']}",
        json={"decision": "reject"},
    )
    excluded = next(c for c in preview["candidates"] if c["category"] == "excluded")
    client.patch(
        f"/api/propagation-runs/{preview['id']}/candidates/{excluded['id']}",
        json={"decision": "exception"},
    )
    applied = client.post(
        f"/api/propagation-runs/{preview['id']}/apply",
        json={"table_version": demo["table"]["current_version"]},
    )
    assert applied.status_code == 200
    assert len(applied.json()["changed"]) == 2
    after = client.get(f"/api/tables/{demo['table']['id']}/annotations").json()
    changed_ids = {a["id"] for a in after if a["label_uri"] != before[a["id"]]["label_uri"]}
    assert changed_ids == {demo["target"]["id"], extra["target_annotation_id"]}
    undone = client.post(f"/api/corrections/{preview['correction_id']}/undo")
    assert undone.status_code == 200
    restored = {
        a["id"]: a for a in client.get(f"/api/tables/{demo['table']['id']}/annotations").json()
    }
    for annotation_id in changed_ids:
        assert restored[annotation_id]["label_uri"] == before[annotation_id]["label_uri"]
        assert restored[annotation_id]["status"] == before[annotation_id]["status"]
        assert (
            restored[annotation_id]["annotation_version"]
            == before[annotation_id]["annotation_version"]
        )


def test_stale_table_version_rejected(client, demo):
    response = client.post(
        "/api/corrections/preview",
        json={
            "target_annotation_id": demo["target"]["id"],
            "proposed_label": {"uri": "x", "text": "x", "kg_source": "local"},
            "table_version": 999,
        },
    )
    assert response.status_code == 409
    assert "refresh" in response.json()["detail"].lower()


def test_provenance_records_modality_and_strategy(client, demo, preview):
    events = client.get(f"/api/tables/{demo['table']['id']}/provenance").json()
    event = next(e for e in events if e["propagation_id"] == preview["id"])
    assert event["input_modality"] == "candidate_picker"
    assert event["strategy_version"] == "1.0.0"


def test_repair_intent_is_parsed_but_requires_confirmation(client, demo):
    response = client.post(
        "/api/repair-intents/parse",
        json={
            "instruction": "Only where country is UK",
            "target_annotation_id": demo["target"]["id"],
        },
    )
    assert response.status_code == 200
    assert response.json()["requires_confirmation"] is True
    assert response.json()["scope"]["conditions"][0]["value"] == "UK"


def test_undo_refuses_to_overwrite_a_later_repair(client, demo, preview):
    first = client.post(
        f"/api/propagation-runs/{preview['id']}/apply",
        json={"table_version": demo["table"]["current_version"]},
    )
    assert first.status_code == 200
    later = client.post(
        "/api/corrections/preview",
        json={
            "target_annotation_id": demo["target"]["id"],
            "proposed_label": {
                "uri": "http://www.wikidata.org/entity/Q214839",
                "text": "The Triumph (newspaper)",
                "kg_source": "Wikidata",
            },
            "table_version": first.json()["table_version"],
        },
    )
    assert later.status_code == 200
    assert client.post(
        f"/api/propagation-runs/{later.json()['id']}/apply",
        json={"table_version": first.json()["table_version"]},
    ).status_code == 200
    before = client.get(f"/api/tables/{demo['table']['id']}/annotations").json()
    provenance = client.get(f"/api/tables/{demo['table']['id']}/provenance").json()
    refused = client.post(f"/api/corrections/{preview['correction_id']}/undo")
    assert refused.status_code == 409
    assert "later" in refused.json()["detail"].lower()
    assert client.get(f"/api/tables/{demo['table']['id']}/annotations").json() == before
    assert client.get(f"/api/tables/{demo['table']['id']}/provenance").json() == provenance
    # Undoing in reverse order remains valid and preserves both applied histories.
    assert client.post(f"/api/corrections/{later.json()['correction_id']}/undo").status_code == 200
    assert client.post(f"/api/corrections/{preview['correction_id']}/undo").status_code == 200


def test_undo_deactivates_only_exceptions_created_by_that_repair(client, demo, preview):
    from sqlalchemy import select

    from app.db.models import ExceptionRule
    from app.db.session import SessionLocal

    candidate = next(c for c in preview["candidates"] if c["category"] == "review")
    client.patch(
        f"/api/propagation-runs/{preview['id']}/candidates/{candidate['id']}",
        json={"decision": "exception"},
    )
    assert client.post(
        f"/api/propagation-runs/{preview['id']}/apply",
        json={"table_version": demo["table"]["current_version"]},
    ).status_code == 200
    with SessionLocal() as db:
        rules = list(db.scalars(select(ExceptionRule)).all())
        created_ids = {r.id for r in rules if r.created_by_correction_id == preview["correction_id"]}
        assert created_ids and all(r.active for r in rules)
        original_ids = {r.id for r in rules} - created_ids
    assert client.post(f"/api/corrections/{preview['correction_id']}/undo").status_code == 200
    with SessionLocal() as db:
        rules = list(db.scalars(select(ExceptionRule)).all())
        assert {r.id for r in rules} == created_ids | original_ids
        assert not any(r.active for r in rules if r.id in created_ids)
        assert all(r.active for r in rules if r.id in original_ids)
