import json
from pathlib import Path

from sqlalchemy import select

from app.annotations.grouping import group_cea_targets
from app.annotations.kg import CombinedKGCandidateSearch
from app.annotations.pipeline import (
    create_annotation_run,
    import_batch_lines,
    persist_task_result,
    prepare_run,
    run_sync,
)
from app.annotations.providers import StructuredProviderResult
from app.annotations.sampling import sample_cta_rows
from app.core.config import get_settings
from app.datasets.benchmarks import ingest_benchmark
from app.db.models import Annotation, AnnotationRun, AnnotationTask
from app.db.session import SessionLocal


def _mini_benchmark(tmp_path: Path) -> str:
    tables = tmp_path / "tables"
    ground_truth = tmp_path / "gt"
    tables.mkdir()
    ground_truth.mkdir()
    (tables / "places.csv").write_text(
        "name,country\nParis,France\nParis,France\nSpringfield,United States\n",
        encoding="utf-8",
    )
    (ground_truth / "cea.csv").write_text(
        "places,0,0,http://www.wikidata.org/entity/Q777777771\n"
        "places,1,0,http://www.wikidata.org/entity/Q777777771\n"
        "places,2,0,http://www.wikidata.org/entity/Q777777772\n",
        encoding="utf-8",
    )
    (ground_truth / "cta.csv").write_text(
        "places,0,http://www.wikidata.org/entity/Q515\n",
        encoding="utf-8",
    )
    manifest_path = tmp_path / "manifest.yaml"
    manifest_path.write_text("adapter: biodivtab\n", encoding="utf-8")
    manifest = {
        "adapter": "biodivtab",
        "name": "Mini BioDivTab",
        "version": f"pipeline-{tmp_path.name}",
        "table_sets": [
            {
                "split": "benchmark",
                "tables_path": str(tables),
                "cea_ground_truth": str(ground_truth / "cea.csv"),
                "cta_ground_truth": str(ground_truth / "cta.csv"),
                "row_index_base": 0,
            }
        ],
    }
    with SessionLocal() as db:
        result = ingest_benchmark(db, manifest_path, manifest)
    return result["dataset_id"]


class FakeCandidateSearch:
    def search(self, query, context):
        return [
            {
                "uri": "http://www.wikidata.org/entity/Q90",
                "kg_source": "wikidata",
                "label": "Paris",
                "description": "capital city of France",
                "aliases": [],
                "types": ["city"],
                "relevant_properties": {},
                "retrieval_score": 1.0,
                "retrieval_method": "test",
            }
        ]


class CountingProvider:
    source = "test"

    def __init__(self):
        self.calls = 0

    def search(self, query, limit):
        self.calls += 1
        return [
            {
                "uri": "http://www.wikidata.org/entity/Q90",
                "kg_source": "wikidata",
                "label": query,
                "description": "",
                "aliases": [],
                "types": [],
                "relevant_properties": {},
                "retrieval_score": 1.0,
                "retrieval_method": "test",
            }
        ]


class FakeResponsesClient:
    def execute(self, task_type, prompt_version, payload):
        task = type(
            "TaskView",
            (),
            {
                "id": payload.get("annotation_task_id"),
                "target_column_id": payload["target_column_id"],
            },
        )()
        parsed = _cta_result(task) if task_type == "CTA" else _cea_result(task)
        return StructuredProviderResult(
            parsed=parsed,
            raw_response={"model": "gpt-5.6-terra-test-snapshot"},
            returned_model_identifier="gpt-5.6-terra-test-snapshot",
            input_tokens=100,
            cached_input_tokens=10,
            output_tokens=20,
            latency_ms=5.0,
        )


def _cta_result(task: AnnotationTask):
    return {
        "task_type": "CTA",
        "target_column_id": task.target_column_id,
        "predicted_type": {
            "uri": "http://www.wikidata.org/entity/Q515",
            "label": "city",
            "kg_source": "wikidata",
        },
        "alternative_types": [],
        "model_score": 0.82,
        "uncertainty": "low",
        "evidence": [
            {
                "kind": "header",
                "reference": "name",
                "explanation": "The sampled values are place names.",
            }
        ],
        "conflicting_evidence": [],
        "requires_review": False,
        "rationale": "Values and header indicate cities.",
    }


def _cea_result(task: AnnotationTask, uri="http://www.wikidata.org/entity/Q90"):
    return {
        "task_type": "CEA",
        "annotation_task_id": task.id,
        "selected_candidate": {
            "uri": uri,
            "label": "Paris",
            "kg_source": "wikidata",
        },
        "decision": "selected",
        "alternative_candidates": [],
        "model_score": 0.9,
        "uncertainty": "low",
        "evidence": [
            {
                "kind": "row_context",
                "reference": "country=France",
                "explanation": "The country disambiguates the entity.",
            }
        ],
        "conflicting_evidence": [],
        "requires_review": False,
        "rationale": "Candidate matches the row context.",
    }


def _batch_line(task: AnnotationTask, parsed: dict):
    return {
        "custom_id": task.batch_custom_id,
        "response": {
            "status_code": 200,
            "body": {
                "model": "gpt-5.6-terra-test-snapshot",
                "output": [
                    {
                        "type": "message",
                        "content": [{"type": "output_text", "text": json.dumps(parsed)}],
                    }
                ],
                "usage": {
                    "input_tokens": 100,
                    "input_tokens_details": {"cached_tokens": 10},
                    "output_tokens": 20,
                },
            },
        },
        "error": None,
    }


def test_cta_sampler_covers_common_rare_and_outlier_without_exceeding_limit():
    rows = [
        {"value": "common"},
        {"value": "common"},
        {"value": "common"},
        {"value": "rare"},
        {"value": "x" * 80},
        {"value": "middle"},
    ]
    sampled = sample_cta_rows(rows, "value", 4)
    values = {row["value"] for row in sampled}
    assert len(sampled) <= 4
    assert "common" in values
    assert "rare" in values
    assert "x" * 80 in values


def test_cea_grouping_respects_equivalent_and_conflicting_contexts():
    base = {
        "surface_form": "Triumph",
        "column_id": "company",
        "source_name": "name",
        "preliminary_cta": "organization",
    }
    grouped = group_cea_targets(
        [
            {**base, "cell_id": "1", "row": {"name": "Triumph", "city": "Coventry"}},
            {**base, "cell_id": "2", "row": {"name": " triumph ", "city": "COVENTRY"}},
            {**base, "cell_id": "3", "row": {"name": "Triumph", "city": "Georgia"}},
        ]
    )
    assert sorted(len(group["targets"]) for group in grouped) == [1, 2]


def test_kg_candidates_are_persistently_cached(client):
    provider = CountingProvider()
    with SessionLocal() as db:
        search = CombinedKGCandidateSearch(db, providers=[provider])
        search.throttle = 0
        first = search.search("Paris", {"country": "France"})
        second = search.search("Paris", {"country": "France"})
        search.close()
    assert first == second
    assert provider.calls == 1


def test_unprovided_uri_and_invalid_output_fail_only_the_task(client, tmp_path):
    _mini_benchmark(tmp_path)
    with SessionLocal() as db:
        run = create_annotation_run(db, "biodivtab", execution_mode="batch", force_new_run=True)
        prepare_run(db, run.id, candidate_search=FakeCandidateSearch())
        cea = db.scalar(
            select(AnnotationTask).where(
                AnnotationTask.annotation_run_id == run.id,
                AnnotationTask.task_type == "CEA",
            )
        )
        persist_task_result(
            db,
            cea,
            parsed_json=_cea_result(cea, "http://www.wikidata.org/entity/Q999999999"),
            raw_response={"test": "unprovided URI"},
            returned_model="test-model",
        )
        assert db.get(AnnotationTask, cea.id).status == "failed"
        assert db.scalar(select(Annotation).where(Annotation.annotation_task_id == cea.id)) is None

        cta = db.scalar(
            select(AnnotationTask).where(
                AnnotationTask.annotation_run_id == run.id,
                AnnotationTask.task_type == "CTA",
            )
        )
        persist_task_result(
            db,
            cta,
            parsed_json={"task_type": "CTA"},
            raw_response={"test": "invalid"},
            returned_model="test-model",
        )
        assert db.get(AnnotationTask, cta.id).status == "failed"


def test_sync_run_persists_validated_model_results(client, tmp_path):
    _mini_benchmark(tmp_path)
    with SessionLocal() as db:
        run = create_annotation_run(db, "biodivtab", execution_mode="sync", force_new_run=True)
        prepare_run(db, run.id, candidate_search=FakeCandidateSearch())
        result = run_sync(db, run.id, client=FakeResponsesClient())
        annotations = list(
            db.scalars(select(Annotation).where(Annotation.annotation_run_id == run.id)).all()
        )
        assert result["status"] == "completed"
        assert result["returned_model_identifier"] == "gpt-5.6-terra-test-snapshot"
        assert result["input_tokens"] > 0
        assert {annotation.task_type for annotation in annotations} == {"CEA", "CTA"}
        assert all(annotation.prompt_version for annotation in annotations)


def test_unordered_partial_batch_import_is_idempotent_and_ground_truth_isolated(client, tmp_path):
    _mini_benchmark(tmp_path)
    with SessionLocal() as db:
        run = create_annotation_run(db, "biodivtab", execution_mode="batch", force_new_run=True)
        prepare_run(db, run.id, candidate_search=FakeCandidateSearch())
        tasks = list(
            db.scalars(
                select(AnnotationTask)
                .where(AnnotationTask.annotation_run_id == run.id)
                .order_by(AnnotationTask.id)
            ).all()
        )
        assert "Q77777777" not in repr([task.input_payload for task in tasks])
        assert "accepted_uris" not in repr([task.input_payload for task in tasks])
        assert run.llm_requests_avoided == 1
        request_path = get_settings().annotation_artifact_dir / run.id / "requests.jsonl"
        requests = [
            json.loads(line) for line in request_path.read_text(encoding="utf-8").splitlines()
        ]
        assert len(requests) == len(tasks)
        assert len({request["custom_id"] for request in requests}) == len(tasks)
        assert {request["url"] for request in requests} == {"/v1/responses"}
        assert all(request["body"]["text"]["format"]["strict"] is True for request in requests)
        assert "Q77777777" not in repr(requests)

        first_cta = next(task for task in tasks if task.task_type == "CTA")
        first_cea = next(task for task in tasks if task.task_type == "CEA")
        partial_lines = [
            _batch_line(first_cea, _cea_result(first_cea)),
            _batch_line(first_cta, _cta_result(first_cta)),
        ]
        partial = import_batch_lines(db, run.id, reversed(partial_lines))
        assert partial["status"] == "partially_completed"
        assert partial["annotations_imported"] >= 2

        repeated = import_batch_lines(db, run.id, partial_lines)
        assert repeated["annotations_imported"] == 0
        assert (
            db.scalar(select(AnnotationRun).where(AnnotationRun.id == run.id)).completed_tasks == 2
        )


def test_annotation_run_endpoints_are_read_only_on_table_open(client, tmp_path):
    dataset_id = _mini_benchmark(tmp_path)
    tables = client.get(f"/api/datasets/{dataset_id}/tables").json()
    table_id = tables[0]["id"]
    with SessionLocal() as db:
        run = create_annotation_run(
            db,
            "biodivtab",
            execution_mode="batch",
            table_id=table_id,
            force_new_run=True,
        )
    assert client.get(f"/api/tables/{table_id}/rows").status_code == 200
    response = client.get(f"/api/tables/{table_id}/annotation-runs")
    assert response.status_code == 200
    assert response.json()[0]["id"] == run.id
    with SessionLocal() as db:
        assert db.get(AnnotationRun, run.id).status == "created"
        assert (
            db.scalar(select(AnnotationTask).where(AnnotationTask.annotation_run_id == run.id))
            is None
        )
