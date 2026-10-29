"""Audit persisted boundaries and independent execution APIs in the isolated audit database.

This harness reads no gold, calls no provider and does not bind legacy execution to a boundary.
Assertions document the missing integration instead of claiming it exists.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.db.models import (  # noqa: E402
    AnnotationCaseRecord,
    Base,
    CorpusAnnotationRun,
    Dataset,
)
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402

PROJECT = Path(__file__).resolve().parents[2]
OUTPUT = PROJECT / "docs/benchmarks/workflow-audit"


def snapshot():
    with SessionLocal() as db:
        return {
            table.name: sorted(repr(tuple(row)) for row in db.execute(select(table)).all())
            for table in Base.metadata.sorted_tables
        }


def checked(client, method, path, body=None, status=200):
    start = time.perf_counter()
    response = client.request(method, f"/api{path}", json=body)
    assert response.status_code == status, (path, response.status_code, response.text[:600])
    return response.json(), (time.perf_counter() - start) * 1000


def main():
    settings = get_settings()
    if not os.environ.get("DATABASE_URL", "").startswith(
        "sqlite:////private/tmp/visrevamp-workflow-audit-"
    ):
        raise ValueError("Requires the explicitly isolated workflow audit database")
    browser = json.loads((OUTPUT / "browser.json").read_text())
    assert len(browser["scenarios"]) == 4
    rows = []
    with TestClient(app) as client:
        # Reuse real read-only corpus artifacts; this is run metadata, not fabricated predictions.
        root = settings.mammotab_data_dir.resolve()
        with SessionLocal() as db:
            dataset = db.get(Dataset, "mammotab25-full")
            dataset.source = "mammotab25"
            dataset.metadata_json = {
                **dataset.metadata_json, "root": str(root), "status": "ready",
                "corpus_kind": "parquet_duckdb", "duckdb_path": str(root / "mammotab.duckdb"),
            }
            if db.get(CorpusAnnotationRun, "audit-existing-cached-predictions") is None:
                db.add(CorpusAnnotationRun(
                    id="audit-existing-cached-predictions", dataset_id=dataset.id,
                    provider="persisted-artifacts", requested_model="existing cached ranker",
                    prompt_version="persisted", reasoning_effort="persisted", status="completed",
                    prediction_path=str(root / "annotation_runs/mcr-b430012d-fe99-4c24-90ab-44fc9a38e623"),
                    configuration_snapshot={"audit_metadata_only": True, "provider_calls": False},
                ))
            db.commit()
        for scenario in browser["scenarios"]:
            boundary_id = scenario["saved_boundary_id"]
            saved, _ = checked(client, "GET", f"/repair-boundaries/{boundary_id}")
            version = saved["boundary_version"]
            correction = saved["proposed_correction"]
            request = {
                "region_id": scenario["region_id"], "seed_annotation_id": scenario["seed"],
                "boundary_id": boundary_id, "boundary_version": version,
                "repair_action": saved["natural_language_intent"], "proposed_correction": correction,
                "positive_example_ids": saved["positive_example_ids"],
                "counterexample_ids": saved["counterexample_ids"],
                "contextual_conditions": saved["contextual_conditions"],
            }
            base, _ = checked(client, "POST", "/boundary-proposals", request, status=201)
            before = snapshot()
            auth = {k: saved[k] for k in (
                "explicitly_included_ids", "explicitly_excluded_ids", "deferred_ids"
            )}
            query, _ = checked(client, "POST", "/boundary-teaching/next", {
                "proposal_id": base["id"], **auth,
            })
            candidate = query["recommendation"]
            preview_equal = {}
            if candidate:
                preview, _ = checked(client, "POST", "/boundary-teaching/preview", {
                    "proposal_id": base["id"], "case_id": candidate["case_id"],
                })
            else:
                preview = None
            assert snapshot() == before, "Read-only query/preview changed persistent state"
            if preview:
                for name, field in (("supporting", "positive_example_ids"), ("counterexample", "counterexample_ids")):
                    actual, _ = checked(client, "POST", "/boundary-proposals", {
                        **request, field: [*request[field], candidate["case_id"]],
                    }, status=201)
                    expected = preview[name]
                    assert actual["inference"]["counts"] == expected["counts"]
                    assert actual["inference"]["result_key"] == expected["result_key"]
                    base_states = {n["case_id"]: n["suggestion"] for n in base["inference"]["nodes"]}
                    changed = sorted(n["case_id"] for n in actual["inference"]["nodes"] if n["suggestion"] != base_states[n["case_id"]])
                    assert changed == sorted(expected["changed_case_ids"])
                    preview_equal[name] = True
            # The independent corpus API operates on its own prediction version, not saved scope.
            with SessionLocal() as db:
                record = db.get(AnnotationCaseRecord, scenario["seed"])
                table_id, row_index, column_index = record.table_identifier, record.row_index, record.column_index
                runtime_before = record.current_prediction
            target_id = scenario["seed"].removeprefix("mammotab25:")
            prediction_path = f"/datasets/mammotab25-full/corpus/tables/{table_id}/predictions?source=adfr_grasp_published"
            predictions, _ = checked(client, "GET", prediction_path)
            original = next(p for p in predictions if p["target_id"] == target_id)
            proposed = correction["proposed_entity"]
            independent_preview, preview_ms = checked(client, "POST", "/corpus-corrections/preview", {
                "dataset_id": "mammotab25-full", "table_id": table_id, "target_id": target_id,
                "row_index": row_index, "column_index": column_index,
                "prediction_version": original["annotation_version"],
                "previous_label": {"uri": original["effective_entity_uri"], "text": original["effective_entity_label"]},
                "proposed_label": {"uri": proposed.get("uri") or proposed["entity_id"], "text": proposed.get("label") or proposed["entity_id"]},
                "baseline_source": "adfr_grasp_published", "propagate": False,
            })
            independent_id = independent_preview["id"]
            stale_apply, _ = checked(client, "POST", f"/corpus-corrections/{independent_id}/apply", {"prediction_version": 999999}, status=409)
            applied, apply_ms = checked(client, "POST", f"/corpus-corrections/{independent_id}/apply", {"prediction_version": original["annotation_version"]})
            predictions, _ = checked(client, "GET", prediction_path)
            effective = next(p for p in predictions if p["target_id"] == target_id)
            assert effective["effective_entity_uri"] == scenario["intended_uri"]
            runtime_region, _ = checked(client, "GET", f"/risk-regions/{scenario['region_id']}")
            visible = next(c for c in runtime_region["cases"] if c["annotation_id"] == scenario["seed"])
            assert visible["current_predicted_entity"] == runtime_before
            still_saved, _ = checked(client, "GET", f"/repair-boundaries/{boundary_id}")
            assert still_saved["boundary_version"] == version
            assert still_saved["status"] == "draft"
            provenance, _ = checked(client, "GET", f"/repair-boundaries/{boundary_id}/provenance")
            assert all(p["boundary_version"] == version for p in provenance)
            assert not any(p["event_type"] in {"repair_applied", "executed"} for p in provenance)
            assert "boundary_version" not in applied["evidence"]
            undone, undo_ms = checked(client, "POST", f"/corpus-corrections/{independent_id}/undo")
            assert undone["parent_id"] == independent_id
            assert undone["evidence"]["undoes"] == independent_id
            predictions, _ = checked(client, "GET", prediction_path)
            restored = next(p for p in predictions if p["target_id"] == target_id)
            assert restored["effective_entity_uri"] == original["effective_entity_uri"]
            assert restored["review_status"] == original["review_status"]
            history, _ = checked(client, "GET", f"/datasets/mammotab25-full/corpus/tables/{table_id}/corrections")
            assert {independent_id, undone["id"]}.issubset({p["id"] for p in history})
            stale_body = {k: saved[k] for k in (
                "natural_language_intent", "proposed_correction", "positive_example_ids", "counterexample_ids",
                "explicitly_included_ids", "explicitly_excluded_ids", "deferred_ids", "explicitly_deferred_ids", "contextual_conditions",
            )}
            revised, _ = checked(client, "PATCH", f"/repair-boundaries/{boundary_id}", {
                **stale_body, "deferred_ids": [], "explicitly_deferred_ids": [],
                "expected_version": version, "reason": "Audit reset of defer, immutable revision and stale-client protection",
            })
            assert revised["boundary_version"] == version + 1
            checked(client, "PATCH", f"/repair-boundaries/{boundary_id}", {**stale_body, "expected_version": version}, status=409)
            checked(client, "POST", "/boundary-teaching/next", {"proposal_id": base["id"]}, status=409)
            checked(client, "POST", "/boundary-proposals", request, status=409)
            versions, _ = checked(client, "GET", f"/repair-boundaries/{boundary_id}/versions")
            original_snapshot = next(v for v in versions if v["boundary_version"] == version)
            assert original_snapshot["proposed_correction"] == saved["proposed_correction"]
            assert original_snapshot["membership"] == saved["membership"]
            refreshed, _ = checked(client, "POST", "/boundary-proposals", {
                **request, "boundary_version": revised["boundary_version"],
            }, status=201)
            assert refreshed["inference"]["result_key"] == base["inference"]["result_key"]
            rows.append({
                "name": scenario["name"], "n": scenario["n"], "preview_commit_equal": preview_equal,
                "saved_boundary_id": boundary_id, "audited_boundary_version": version,
                "base_inference_result_key": base["inference"]["result_key"],
                "query_and_preview_all_tables_unchanged": True, "stale_boundary_revision_rejected": True,
                "immutable_old_version_preserved": True, "new_boundary_version": revised["boundary_version"],
                "stale_teach_next_and_inference_rejected": True,
                "independent_execution": {"preview_ms": preview_ms, "apply_ms": apply_ms, "undo_ms": undo_ms,
                    "preview_id": independent_id, "undo_id": undone["id"], "stale_prediction_apply_rejected": stale_apply["detail"],
                    "effective_prediction_updated": True, "undo_prediction_restored": True, "history_preserved": True},
                "integration_gaps": {"apply_does_not_require_saved_boundary": True, "boundary_version_not_recorded_in_execution": True,
                    "boundary_view_keeps_old_prediction_after_apply": True, "boundary_status_and_provenance_do_not_record_execution": True},
            })
        # A completely taught local population must reach the neutral acquisition state.
        small = browser["scenarios"][0]
        saved, _ = checked(client, "GET", f"/repair-boundaries/{small['saved_boundary_id']}")
        all_taught, _ = checked(client, "POST", "/boundary-proposals", {
            "region_id": small["region_id"], "seed_annotation_id": small["seed"],
            "repair_action": saved["natural_language_intent"], "proposed_correction": saved["proposed_correction"],
            "positive_example_ids": small["region_case_ids"], "counterexample_ids": [], "contextual_conditions": [],
        }, status=201)
        neutral, _ = checked(client, "POST", "/boundary-teaching/next", {"proposal_id": all_taught["id"]})
        assert neutral["recommendation"] is None and not neutral["rankings"]
    report = {"method": "Real-source boundary contracts and independent corpus preview/apply/undo through TestClient in isolated SQLite; in-process HTTP timings exclude browser/network. All execution events undone. No gold/provider access. This verifies the existing APIs separately and explicitly demonstrates their missing saved-boundary integration.", "scenarios": rows, "exhausted_population_neutral": neutral["message"]}
    (OUTPUT / "contracts.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
