import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite:////private/tmp/visrevamp-pytest.db"
os.environ["APP_ENV"] = "test"
os.environ["PARQUET_DATA_DIR"] = "/private/tmp/visrevamp-pytest-parquet"
os.environ["ANNOTATION_ARTIFACT_DIR"] = "/private/tmp/visrevamp-pytest-annotation-runs"
os.environ["PROPAGATION_CONFIG"] = str(
    Path(__file__).parents[1] / "app/propagation/config/hybrid_evidence_v1.yaml"
)
# Contextual inference never reaches a live provider from a test: replay from a directory that holds no
# recordings, so provider_for() reports "no recorded answers" unless a test substitutes its own provider.
os.environ["REFERENCE_CONTEXTUAL_REPLAY"] = "/private/tmp/visrevamp-pytest-contextual-replay-none"

import pytest
from fastapi.testclient import TestClient

from app.db.models import Base
from app.db.session import engine
from app.main import app


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def demo(client):
    dataset = client.get("/api/datasets").json()[0]
    tables = client.get(f"/api/datasets/{dataset['id']}/tables").json()
    table = next(item for item in tables if "Triumph" in item["display_name"])
    detail = client.get(f"/api/tables/{table['id']}").json()
    annotations = client.get(f"/api/tables/{table['id']}/annotations").json()
    target = next(
        item
        for item in annotations
        if item["task_type"] == "CEA" and item["evidence"].get("raw_value") == "Triumph"
    )
    return {"table": detail, "annotations": annotations, "target": target}


@pytest.fixture()
def preview(client, demo):
    response = client.post(
        "/api/corrections/preview",
        json={
            "target_annotation_id": demo["target"]["id"],
            "proposed_label": {
                "uri": "http://www.wikidata.org/entity/Q6686",
                "text": "Triumph Motor Company",
                "kg_source": "Wikidata",
            },
            "table_version": demo["table"]["current_version"],
            "session_id": "participant-17",
            "modality": "candidate_picker",
        },
    )
    assert response.status_code == 200
    return response.json()
