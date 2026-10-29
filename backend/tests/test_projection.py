from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import umap

import app.real_data.global_semantic_map as global_semantic_map_module
from app.visualization.projection import (
    FEATURE_SOURCE,
    PROJECTION_VERSION,
    compute_rows_projection,
)


def test_table_projection_returns_versioned_umap_coordinates(client, demo):
    table_id = demo["table"]["id"]

    response = client.get(f"/api/tables/{table_id}/projection")

    assert response.status_code == 200
    projection = response.json()
    assert projection["projection_type"] == "umap"
    assert projection["layout_method"] == "umap"
    assert projection["projection_version"] == PROJECTION_VERSION
    assert projection["feature_source"] == FEATURE_SOURCE
    assert projection["metric"] == "cosine"
    assert projection["random_state"] == 42
    assert projection["row_count"] == 240
    assert projection["source_row_count"] == 240
    assert projection["truncated"] is False
    assert len(projection["points"]) == 240

    point = projection["points"][0]
    assert set(point) == {
        "row_id",
        "x",
        "y",
        "cluster_id",
        "nearest_neighbors",
        "is_representative",
        "representative_reason",
    }
    assert point["nearest_neighbors"]
    assert point["nearest_neighbors"][0]["row_id"] != point["row_id"]
    assert 0 <= point["nearest_neighbors"][0]["similarity"] <= 1
    assert any(item["cluster_id"] for item in projection["points"])
    assert any(item["is_representative"] for item in projection["points"])


def test_projection_rejects_unknown_table(client):
    response = client.get("/api/tables/missing/projection")

    assert response.status_code == 404


def test_numba_projection_is_serialized_with_global_semantic_map(monkeypatch):
    global_projection_started = Event()
    release_global_projection = Event()
    record_projection_started = Event()

    def blocked_global_projection(*_args):
        global_projection_started.set()
        assert release_global_projection.wait(timeout=2)
        return object()

    class FakeUmap:
        def __init__(self, **_kwargs):
            pass

        def fit_transform(self, features):
            record_projection_started.set()
            return np.zeros((features.shape[0], 2), dtype=np.float32)

    monkeypatch.setattr(
        global_semantic_map_module,
        "_global_semantic_map_unlocked",
        blocked_global_projection,
    )
    monkeypatch.setattr(umap, "UMAP", FakeUmap)

    rows = [{"__row_id": f"row-{index}", "value": f"context {index}"} for index in range(4)]
    columns = (("value", "Value", "string"),)

    with ThreadPoolExecutor(max_workers=2) as executor:
        global_future = executor.submit(
            global_semantic_map_module.global_semantic_map,
            None,
            "mammotab25",
            [],
        )
        assert global_projection_started.wait(timeout=2)
        record_future = executor.submit(compute_rows_projection, rows, columns)

        assert not record_projection_started.wait(timeout=0.1)
        release_global_projection.set()

        assert global_future.result(timeout=2) is not None
        assert record_future.result(timeout=2)["row_count"] == 4
        assert record_projection_started.is_set()
