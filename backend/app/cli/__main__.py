from __future__ import annotations

import argparse
import json
import time
import tracemalloc
from pathlib import Path

from sqlalchemy import select

from app.annotations.mammotab import (
    corpus_status,
    create_corpus_run,
    prepare_corpus_shard,
    run_corpus_worker,
    submit_corpus_shard,
    sync_corpus_shard,
)
from app.annotations.mammotab_benchmark import (
    build_benchmark_groups,
    calibrate_benchmark,
    evaluate_official_benchmark,
    ingest_official_benchmark,
    prepare_benchmark_embeddings,
    prepare_benchmark_luna_shard,
    rank_benchmark_groups,
    refine_benchmark_decisions,
    run_curated_benchmark_worker,
    submit_benchmark_embeddings,
    sync_benchmark_embeddings,
)
from app.annotations.mammotab_hybrid import (
    approve_paid_execution,
    build_group_index,
    calibrate_hybrid,
)
from app.annotations.pipeline import (
    create_annotation_run,
    estimate_annotations,
    import_batch_results,
    prepare_run,
    retry_failed_tasks,
    run_dict,
    run_sync,
    submit_batch,
    sync_batch_status,
    write_batch_input,
)
from app.datasets.adapters import load_manifest
from app.datasets.benchmarks import ingest_benchmark
from app.datasets.fixtures import build_indexes, ingest_synthetic
from app.datasets.mammotab import ingest_mammotab
from app.db.models import (
    Annotation,
    AnnotationRun,
    CorpusAnnotationRun,
    Dataset,
    DependencyEdge,
    RiskRegion,
    SemanticTable,
)
from app.db.session import SessionLocal, init_db
from app.evaluation.grasp_agentic_repair_execution import (
    execute_agentic_repair_pilot,
)
from app.evaluation.grasp_agentic_repair_pilot import (
    AUDIT_VERSION as AGENTIC_REPAIR_PILOT_VERSION,
)
from app.evaluation.grasp_agentic_repair_pilot import prepare_agentic_repair_pilot
from app.evaluation.grasp_diagnostic_repair import (
    AUDIT_VERSION as DIAGNOSTIC_REPAIR_AUDIT_VERSION,
)
from app.evaluation.grasp_diagnostic_repair import run_diagnostic_repair_audit
from app.evaluation.grasp_hierarchical_compiler import (
    AUDIT_VERSION as HIERARCHICAL_COMPILER_AUDIT_VERSION,
)
from app.evaluation.grasp_hierarchical_compiler import (
    run_hierarchical_compiler_audit,
)
from app.evaluation.grasp_published import evaluate_grasp_published, import_grasp_published
from app.evaluation.grasp_risk_audit import (
    AUDIT_VERSION as GRASP_RISK_AUDIT_VERSION,
)
from app.evaluation.grasp_risk_audit import (
    run_grasp_risk_audit,
)
from app.evaluation.grasp_selective_evidence import (
    AUDIT_VERSION as SELECTIVE_EVIDENCE_AUDIT_VERSION,
)
from app.evaluation.grasp_selective_evidence import (
    run_selective_evidence_audit,
)
from app.evaluation.grasp_semantic_patch_audit import (
    AUDIT_VERSION as SEMANTIC_PATCH_AUDIT_VERSION,
)
from app.evaluation.grasp_semantic_patch_audit import (
    run_semantic_patch_audit,
)
from app.evaluation.mammotab_offline import evaluate_offline
from app.propagation.strategy import HybridEvidenceStrategy
from app.schemas import CorrectionPreviewRequest, Label


def ingest(manifest: str, table_limit: int | None, table_ids: set[str] | None = None) -> dict:
    manifest_path = Path(manifest)
    data = load_manifest(manifest_path)
    with SessionLocal() as db:
        if data["adapter"] == "synthetic":
            result = ingest_synthetic(db)
        elif data["adapter"] in {"biodivtab", "toughtables"}:
            result = ingest_benchmark(db, manifest_path, data, table_limit, table_ids=table_ids)
        elif data["adapter"] == "mammotab25":
            archive_path = (manifest_path.parent / data["archive_path"]).resolve()
            output_dir = (manifest_path.parent / data["output_dir"]).resolve()
            result = ingest_mammotab(
                db,
                archive_path,
                output_dir=output_dir,
                chunk_tables=table_limit or 1_000,
            )
        else:
            raise SystemExit(f"Unsupported dataset adapter: {data['adapter']}")
        result["table_limit"] = table_limit
        return result


def benchmark(dataset_name: str) -> dict:
    tracemalloc.start()
    started = time.perf_counter()
    with SessionLocal() as db:
        dataset = db.scalar(select(Dataset).where(Dataset.source == dataset_name))
        if not dataset:
            raise SystemExit(f"Dataset not found: {dataset_name}")
        table = db.scalar(
            select(SemanticTable).where(
                SemanticTable.dataset_id == dataset.id,
                SemanticTable.source_table_identifier == "ambiguous-triumph",
            )
        )
        target = db.scalar(
            select(Annotation).where(Annotation.table_id == table.id, Annotation.task_type == "CEA")
        )
        run = HybridEvidenceStrategy().preview(
            db,
            CorrectionPreviewRequest(
                target_annotation_id=target.id,
                proposed_label=Label(
                    uri="http://www.wikidata.org/entity/Q6686",
                    text="Triumph Motor Company",
                ),
                table_version=table.current_version,
                modality="benchmark",
            ),
        )
        _, peak = tracemalloc.get_traced_memory()
        return {
            "dataset": dataset_name,
            "table_id": table.id,
            "cells": table.row_count * table.column_count,
            "annotations": len(
                db.scalars(select(Annotation).where(Annotation.table_id == table.id)).all()
            ),
            "dependency_edges_examined": len(
                db.scalars(select(DependencyEdge).where(DependencyEdge.table_id == table.id)).all()
            ),
            "candidates_returned": sum(run.candidate_counts.values()),
            **run.latency_metrics,
            "command_total_ms": round((time.perf_counter() - started) * 1000, 3),
            "peak_memory_mb": round(peak / 1024 / 1024, 3),
        }


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    ing = sub.add_parser("ingest")
    ing.add_argument("--manifest", required=True)
    ing.add_argument("--table-limit", type=int)
    ing.add_argument("--table-id", action="append", dest="table_ids", help="Import only named benchmark table IDs")
    frozen = sub.add_parser("import-frozen-cea-predictions")
    frozen.add_argument("--dataset-id", required=True)
    frozen.add_argument("--artifact", type=Path, required=True)
    refresh = sub.add_parser("refresh-planner-regions", help="rebuild drifted reference-planner regions in place")
    refresh.add_argument("cases", nargs="*", help="case ids (default: every case)")
    refresh.add_argument("--force", action="store_true", help="rewrite undrifted regions too (source-container layout changes)")
    indexes = sub.add_parser("build-indexes")
    indexes.add_argument("--dataset", required=True)
    annotate = sub.add_parser("annotate")
    annotate.add_argument("--dataset", required=True)
    annotate.add_argument("--table-id")
    annotate.add_argument("--table-limit", type=int)
    annotate.add_argument("--model")
    annotate.add_argument("--execution-mode", choices=["sync", "batch"], default="sync")
    annotate.add_argument("--reasoning-effort", choices=["none", "low", "medium"])
    annotate.add_argument("--resume")
    annotate.add_argument("--retry-failed", action="store_true")
    annotate.add_argument("--force-new-run", action="store_true")
    annotate.add_argument("--confirm-submit", action="store_true")
    annotations = sub.add_parser("annotations")
    annotation_commands = annotations.add_subparsers(dest="annotation_command", required=True)

    def add_selection(command: argparse.ArgumentParser) -> None:
        command.add_argument("--dataset", required=True)
        command.add_argument("--table-id")
        command.add_argument("--table-limit", type=int)
        command.add_argument("--model")
        command.add_argument("--reasoning-effort", choices=["none", "low", "medium"])

    estimate = annotation_commands.add_parser("estimate")
    add_selection(estimate)
    estimate.add_argument("--execution-mode", choices=["sync", "batch"], default="batch")

    prepare = annotation_commands.add_parser("prepare-batch")
    add_selection(prepare)
    prepare.add_argument("--resume")
    prepare.add_argument("--retry-failed", action="store_true")
    prepare.add_argument("--force-new-run", action="store_true")

    submit = annotation_commands.add_parser("submit-batch")
    submit.add_argument("--run-id", required=True)
    submit.add_argument("--confirm-submit", action="store_true")

    status = annotation_commands.add_parser("status")
    status.add_argument("--run-id", required=True)
    status.add_argument("--local", action="store_true")

    import_results = annotation_commands.add_parser("import-results")
    import_results.add_argument("--run-id", required=True)
    import_results.add_argument("--results-file", type=Path)

    retry = annotation_commands.add_parser("retry-failed")
    retry.add_argument("--run-id", required=True)

    inspect = annotation_commands.add_parser("inspect-batch")
    inspect.add_argument("--run-id", required=True)

    run = annotation_commands.add_parser("run")
    add_selection(run)
    run.add_argument("--execution-mode", choices=["sync", "batch"], default="batch")
    run.add_argument("--resume")
    run.add_argument("--retry-failed", action="store_true")
    run.add_argument("--force-new-run", action="store_true")
    run.add_argument("--confirm-submit", action="store_true")
    mammotab = sub.add_parser("mammotab")
    mammotab_commands = mammotab.add_subparsers(dest="mammotab_command", required=True)
    mammotab_create = mammotab_commands.add_parser("create-run")
    mammotab_create.add_argument("--model")
    mammotab_create.add_argument(
        "--reasoning-effort", choices=["none", "low", "medium", "high", "xhigh", "max"]
    )
    mammotab_create.add_argument("--force-new-run", action="store_true")
    mammotab_groups = mammotab_commands.add_parser("build-groups")
    mammotab_groups.add_argument("--run-id", required=True)
    mammotab_benchmark_ingest = mammotab_commands.add_parser("ingest-benchmark")
    mammotab_benchmark_ingest.add_argument("--archive", type=Path)
    mammotab_commands.add_parser("build-benchmark-groups")
    mammotab_calibrate = mammotab_commands.add_parser("calibrate")
    mammotab_calibrate.add_argument("--run-id", required=True)
    mammotab_calibrate.add_argument("--sample-groups", type=int)
    mammotab_benchmark_calibrate = mammotab_commands.add_parser("calibrate-benchmark")
    mammotab_benchmark_calibrate.add_argument("--run-id", required=True)
    mammotab_benchmark_calibrate.add_argument("--sample-groups", type=int)
    mammotab_benchmark_evaluate = mammotab_commands.add_parser("evaluate-benchmark")
    mammotab_benchmark_evaluate.add_argument("--run-id", required=True)
    mammotab_offline_evaluate = mammotab_commands.add_parser("evaluate-offline")
    mammotab_offline_evaluate.add_argument("--run-id", required=True)
    mammotab_grasp_import = mammotab_commands.add_parser("import-grasp-published")
    mammotab_grasp_import.add_argument("--run-id", required=True)
    mammotab_grasp_evaluate = mammotab_commands.add_parser("evaluate-grasp-published")
    mammotab_grasp_evaluate.add_argument("--run-id", required=True)
    mammotab_grasp_risk = mammotab_commands.add_parser("audit-grasp-risk")
    mammotab_grasp_risk.add_argument("--run-id", required=True)
    mammotab_grasp_risk.add_argument("--output", type=Path)
    mammotab_selective_evidence = mammotab_commands.add_parser("audit-selective-evidence")
    mammotab_selective_evidence.add_argument("--run-id", required=True)
    mammotab_selective_evidence.add_argument("--phase1-root", type=Path)
    mammotab_selective_evidence.add_argument("--output", type=Path)
    mammotab_semantic_patch = mammotab_commands.add_parser("audit-semantic-patches")
    mammotab_semantic_patch.add_argument("--run-id", required=True)
    mammotab_semantic_patch.add_argument("--phase1-root", type=Path)
    mammotab_semantic_patch.add_argument("--output", type=Path)
    mammotab_hierarchical = mammotab_commands.add_parser("audit-hierarchical-compiler")
    mammotab_hierarchical.add_argument("--run-id", required=True)
    mammotab_hierarchical.add_argument("--phase1-root", type=Path)
    mammotab_hierarchical.add_argument("--phase2-root", type=Path)
    mammotab_hierarchical.add_argument("--phase25-root", type=Path)
    mammotab_hierarchical.add_argument("--output", type=Path)
    mammotab_diagnostic = mammotab_commands.add_parser("audit-diagnostic-repair")
    mammotab_diagnostic.add_argument("--run-id", required=True)
    mammotab_diagnostic.add_argument("--phase1-root", type=Path)
    mammotab_diagnostic.add_argument("--phase2-root", type=Path)
    mammotab_diagnostic.add_argument("--phase25-root", type=Path)
    mammotab_diagnostic.add_argument("--phase26-root", type=Path)
    mammotab_diagnostic.add_argument("--output", type=Path)
    mammotab_agentic = mammotab_commands.add_parser("prepare-agentic-repair-pilot")
    mammotab_agentic.add_argument("--run-id", required=True)
    mammotab_agentic.add_argument("--phase1-root", type=Path)
    mammotab_agentic.add_argument("--phase2-root", type=Path)
    mammotab_agentic.add_argument("--phase25-root", type=Path)
    mammotab_agentic.add_argument("--phase26-root", type=Path)
    mammotab_agentic.add_argument("--phase27-root", type=Path)
    mammotab_agentic.add_argument("--output", type=Path)
    mammotab_agentic_execute = mammotab_commands.add_parser("execute-agentic-repair-pilot")
    mammotab_agentic_execute.add_argument("--run-id", required=True)
    mammotab_agentic_execute.add_argument("--phase1-root", type=Path)
    mammotab_agentic_execute.add_argument("--phase2-root", type=Path)
    mammotab_agentic_execute.add_argument("--phase25-root", type=Path)
    mammotab_agentic_execute.add_argument("--phase26-root", type=Path)
    mammotab_agentic_execute.add_argument("--phase27-root", type=Path)
    mammotab_agentic_execute.add_argument("--pilot-root", type=Path)
    mammotab_agentic_execute.add_argument("--confirm-paid-execution", action="store_true")
    mammotab_benchmark_rank = mammotab_commands.add_parser("rank-benchmark")
    mammotab_benchmark_rank.add_argument("--run-id", required=True)
    mammotab_benchmark_rank.add_argument("--max-groups", type=int)
    mammotab_embedding_prepare = mammotab_commands.add_parser("prepare-benchmark-embeddings")
    mammotab_embedding_prepare.add_argument("--run-id", required=True)
    mammotab_embedding_submit = mammotab_commands.add_parser("submit-benchmark-embeddings")
    mammotab_embedding_submit.add_argument("--run-id", required=True)
    mammotab_embedding_submit.add_argument("--confirm-submit", action="store_true")
    mammotab_embedding_sync = mammotab_commands.add_parser("sync-benchmark-embeddings")
    mammotab_embedding_sync.add_argument("--run-id", required=True)
    mammotab_refine = mammotab_commands.add_parser("refine-benchmark")
    mammotab_refine.add_argument("--run-id", required=True)
    mammotab_luna_prepare = mammotab_commands.add_parser("prepare-benchmark-luna")
    mammotab_luna_prepare.add_argument("--run-id", required=True)
    mammotab_curated_worker = mammotab_commands.add_parser("run-curated")
    mammotab_curated_worker.add_argument("--run-id", required=True)
    mammotab_curated_worker.add_argument("--confirm-submit", action="store_true")
    mammotab_curated_worker.add_argument("--candidate-chunk", type=int, default=1_000)
    mammotab_curated_worker.add_argument("--poll-seconds", type=float, default=30.0)
    mammotab_approve = mammotab_commands.add_parser("approve-budget")
    mammotab_approve.add_argument("--run-id", required=True)
    mammotab_approve.add_argument("--approved-limit", required=True, type=float)
    mammotab_approve.add_argument("--approval-note", required=True)
    mammotab_approve.add_argument(
        "--scope",
        choices=["official_benchmark", "full_corpus"],
        default="full_corpus",
    )
    mammotab_prepare = mammotab_commands.add_parser("prepare-shard")
    mammotab_prepare.add_argument("--run-id", required=True)
    mammotab_prepare.add_argument("--max-requests", type=int)
    mammotab_prepare.add_argument("--max-bytes", type=int)
    mammotab_submit = mammotab_commands.add_parser("submit-shard")
    mammotab_submit.add_argument("--run-id", required=True)
    mammotab_submit.add_argument("--confirm-submit", action="store_true")
    mammotab_status = mammotab_commands.add_parser("status")
    mammotab_status.add_argument("--run-id", required=True)
    mammotab_sync = mammotab_commands.add_parser("sync-shard")
    mammotab_sync.add_argument("--run-id", required=True)
    mammotab_worker = mammotab_commands.add_parser("worker")
    mammotab_worker.add_argument("--run-id", required=True)
    mammotab_worker.add_argument("--confirm-submit", action="store_true")
    mammotab_worker.add_argument("--max-shards", type=int)
    sub.add_parser(
        "refresh-entity-labels",
        help="Fetch Wikidata names for linked entities that are stored only as IDs (one-time).",
    )
    sub.add_parser(
        "refresh-row-context",
        help="Widen stored real-data cases to the current neighbouring-row window (View 3).",
    )
    bench = sub.add_parser("benchmark-propagation")
    bench.add_argument("--dataset", default="synthetic")
    export = sub.add_parser("export-provenance")
    export.add_argument("--table-id", required=True)
    export.add_argument("--format", choices=["jsonl", "csv"], default="jsonl")
    args = parser.parse_args()
    init_db()
    if args.command == "ingest":
        print(json.dumps(ingest(args.manifest, args.table_limit, set(args.table_ids) if args.table_ids else None), indent=2))
    elif args.command == "import-frozen-cea-predictions":
        from app.datasets.frozen_predictions import import_frozen_cea_predictions

        with SessionLocal() as db:
            print(json.dumps(import_frozen_cea_predictions(db, args.dataset_id, args.artifact), indent=2))
    elif args.command == "refresh-entity-labels":
        import pyarrow.parquet as pq

        from app.db.models import AnnotationCaseRecord
        from app.real_data.discovery import MAMMO_PREDICTIONS
        from app.real_data.entity_labels import is_placeholder, qid_of, refresh_entity_labels

        qids = set()
        for row in pq.read_table(
            MAMMO_PREDICTIONS, columns=["predicted_entity_uri", "predicted_entity_label"]
        ).to_pylist():
            qid = qid_of({"uri": row["predicted_entity_uri"]})
            if qid and is_placeholder(row["predicted_entity_label"], qid):
                qids.add(qid)
        with SessionLocal() as db:
            for record in db.scalars(select(AnnotationCaseRecord)):
                current = record.current_prediction or {}
                qid = qid_of(current)
                if qid and is_placeholder(current.get("label"), qid):
                    qids.add(qid)
        # The reference planner's stored candidates and labels (ids only are sent; never source text).
        from app.reference_planner.cases import case_ids, load_case
        from app.reference_planner.display import bare_entity_ids

        for case_id in case_ids():
            qids |= bare_entity_ids(load_case(case_id).model_dump(mode="json"))
        print(json.dumps(refresh_entity_labels(qids), indent=2))
    elif args.command == "refresh-row-context":
        from app.real_data.discovery import refresh_row_context_windows

        with SessionLocal() as db:
            print(json.dumps(refresh_row_context_windows(db), indent=2))
    elif args.command == "build-indexes":
        with SessionLocal() as db:
            ds = db.scalar(select(Dataset).where(Dataset.source == args.dataset))
            if not ds:
                raise SystemExit(f"Dataset not found: {args.dataset}")
            print(json.dumps(build_indexes(db, ds.id), indent=2))
    elif args.command == "mammotab":
        with SessionLocal() as db:
            try:
                if args.mammotab_command == "create-run":
                    corpus_run = create_corpus_run(
                        db,
                        model=args.model,
                        reasoning_effort=args.reasoning_effort,
                        force_new_run=args.force_new_run,
                    )
                    result = corpus_status(db, corpus_run.id)
                elif args.mammotab_command == "build-groups":
                    result = build_group_index(db, args.run_id)
                elif args.mammotab_command == "ingest-benchmark":
                    result = ingest_official_benchmark(db, archive_path=args.archive)
                elif args.mammotab_command == "build-benchmark-groups":
                    result = build_benchmark_groups(db)
                elif args.mammotab_command == "calibrate":
                    result = calibrate_hybrid(db, args.run_id, sample_groups=args.sample_groups)
                elif args.mammotab_command == "calibrate-benchmark":
                    result = calibrate_benchmark(db, args.run_id, sample_groups=args.sample_groups)
                elif args.mammotab_command == "evaluate-benchmark":
                    result = evaluate_official_benchmark(db, args.run_id)
                elif args.mammotab_command == "evaluate-offline":
                    result = evaluate_offline(db, args.run_id)
                elif args.mammotab_command == "import-grasp-published":
                    result = import_grasp_published(db, args.run_id)
                elif args.mammotab_command == "evaluate-grasp-published":
                    result = evaluate_grasp_published(db, args.run_id)
                elif args.mammotab_command == "audit-grasp-risk":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = run_grasp_risk_audit(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.output or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                    )
                elif args.mammotab_command == "audit-selective-evidence":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = run_selective_evidence_audit(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.phase1_root or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                        args.output or data_root / "analysis" / SELECTIVE_EVIDENCE_AUDIT_VERSION,
                    )
                elif args.mammotab_command == "audit-semantic-patches":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = run_semantic_patch_audit(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.phase1_root or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                        args.output or data_root / "analysis" / SEMANTIC_PATCH_AUDIT_VERSION,
                    )
                elif args.mammotab_command == "audit-hierarchical-compiler":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = run_hierarchical_compiler_audit(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.phase1_root or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                        args.phase2_root
                        or data_root / "analysis" / SELECTIVE_EVIDENCE_AUDIT_VERSION,
                        args.phase25_root or data_root / "analysis" / SEMANTIC_PATCH_AUDIT_VERSION,
                        args.output or data_root / "analysis" / HIERARCHICAL_COMPILER_AUDIT_VERSION,
                    )
                elif args.mammotab_command == "audit-diagnostic-repair":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = run_diagnostic_repair_audit(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.phase1_root or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                        args.phase2_root
                        or data_root / "analysis" / SELECTIVE_EVIDENCE_AUDIT_VERSION,
                        args.phase25_root or data_root / "analysis" / SEMANTIC_PATCH_AUDIT_VERSION,
                        args.phase26_root
                        or data_root / "analysis" / HIERARCHICAL_COMPILER_AUDIT_VERSION,
                        args.output or data_root / "analysis" / DIAGNOSTIC_REPAIR_AUDIT_VERSION,
                    )
                elif args.mammotab_command == "prepare-agentic-repair-pilot":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = prepare_agentic_repair_pilot(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.phase1_root or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                        args.phase2_root
                        or data_root / "analysis" / SELECTIVE_EVIDENCE_AUDIT_VERSION,
                        args.phase25_root or data_root / "analysis" / SEMANTIC_PATCH_AUDIT_VERSION,
                        args.phase26_root
                        or data_root / "analysis" / HIERARCHICAL_COMPILER_AUDIT_VERSION,
                        args.phase27_root
                        or data_root / "analysis" / DIAGNOSTIC_REPAIR_AUDIT_VERSION,
                        args.output or data_root / "analysis" / AGENTIC_REPAIR_PILOT_VERSION,
                    )
                elif args.mammotab_command == "execute-agentic-repair-pilot":
                    corpus_run = db.get(CorpusAnnotationRun, args.run_id)
                    if not corpus_run:
                        raise ValueError("Corpus annotation run not found")
                    dataset = db.get(Dataset, corpus_run.dataset_id)
                    if not dataset:
                        raise ValueError("Dataset not found")
                    data_root = Path(dataset.metadata_json["root"])
                    result = execute_agentic_repair_pilot(
                        data_root,
                        Path(corpus_run.prediction_path),
                        args.phase1_root or data_root / "analysis" / GRASP_RISK_AUDIT_VERSION,
                        args.phase2_root
                        or data_root / "analysis" / SELECTIVE_EVIDENCE_AUDIT_VERSION,
                        args.phase25_root or data_root / "analysis" / SEMANTIC_PATCH_AUDIT_VERSION,
                        args.phase26_root
                        or data_root / "analysis" / HIERARCHICAL_COMPILER_AUDIT_VERSION,
                        args.phase27_root
                        or data_root / "analysis" / DIAGNOSTIC_REPAIR_AUDIT_VERSION,
                        args.pilot_root or data_root / "analysis" / AGENTIC_REPAIR_PILOT_VERSION,
                        confirm_paid_execution=args.confirm_paid_execution,
                    )
                elif args.mammotab_command == "rank-benchmark":
                    result = rank_benchmark_groups(db, args.run_id, max_groups=args.max_groups)
                elif args.mammotab_command == "prepare-benchmark-embeddings":
                    result = prepare_benchmark_embeddings(db, args.run_id)
                elif args.mammotab_command == "submit-benchmark-embeddings":
                    result = submit_benchmark_embeddings(
                        db, args.run_id, confirm_submit=args.confirm_submit
                    )
                elif args.mammotab_command == "sync-benchmark-embeddings":
                    result = sync_benchmark_embeddings(db, args.run_id)
                elif args.mammotab_command == "refine-benchmark":
                    result = refine_benchmark_decisions(db, args.run_id)
                elif args.mammotab_command == "prepare-benchmark-luna":
                    result = prepare_benchmark_luna_shard(db, args.run_id)
                elif args.mammotab_command == "run-curated":
                    result = run_curated_benchmark_worker(
                        db,
                        args.run_id,
                        confirm_submit=args.confirm_submit,
                        candidate_chunk=args.candidate_chunk,
                        poll_seconds=args.poll_seconds,
                        progress=lambda event: print(json.dumps(event, default=str), flush=True),
                    )
                elif args.mammotab_command == "approve-budget":
                    result = approve_paid_execution(
                        db,
                        args.run_id,
                        approved_limit_usd=args.approved_limit,
                        approval_note=args.approval_note,
                        execution_scope=args.scope,
                    )
                elif args.mammotab_command == "prepare-shard":
                    result = prepare_corpus_shard(
                        db,
                        args.run_id,
                        max_requests=args.max_requests,
                        max_bytes=args.max_bytes,
                    )
                elif args.mammotab_command == "submit-shard":
                    result = submit_corpus_shard(
                        db, args.run_id, confirm_submit=args.confirm_submit
                    )
                elif args.mammotab_command == "sync-shard":
                    result = sync_corpus_shard(db, args.run_id)
                elif args.mammotab_command == "worker":
                    result = run_corpus_worker(
                        db,
                        args.run_id,
                        confirm_submit=args.confirm_submit,
                        max_shards=args.max_shards,
                    )
                else:
                    result = corpus_status(db, args.run_id)
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
            print(json.dumps(result, indent=2))
    elif args.command in {"annotate", "annotations"}:
        with SessionLocal() as db:
            action = "run" if args.command == "annotate" else args.annotation_command
            try:
                if action == "estimate":
                    result = estimate_annotations(
                        db,
                        args.dataset,
                        model=args.model,
                        execution_mode=args.execution_mode,
                        table_id=args.table_id,
                        table_limit=args.table_limit,
                    )
                elif action == "submit-batch":
                    result = submit_batch(db, args.run_id, confirm_submit=args.confirm_submit)
                elif action == "status":
                    run = db.get(AnnotationRun, args.run_id)
                    if not run:
                        raise ValueError("Annotation run not found")
                    result = (
                        run_dict(run)
                        if args.local or not run.batch_id
                        else sync_batch_status(db, run.id)
                    )
                elif action == "import-results":
                    result = import_batch_results(db, args.run_id, results_path=args.results_file)
                elif action == "retry-failed":
                    result = retry_failed_tasks(db, args.run_id)
                elif action == "inspect-batch":
                    path = write_batch_input(db, args.run_id)
                    result = {
                        "run_id": args.run_id,
                        "batch_input": str(path.resolve()),
                    }
                else:
                    run = (
                        db.get(AnnotationRun, args.resume)
                        if getattr(args, "resume", None)
                        else create_annotation_run(
                            db,
                            args.dataset,
                            model=args.model,
                            execution_mode=(
                                "batch" if action == "prepare-batch" else args.execution_mode
                            ),
                            reasoning_effort=args.reasoning_effort,
                            table_id=args.table_id,
                            table_limit=args.table_limit,
                            force_new_run=args.force_new_run,
                        )
                    )
                    if not run:
                        raise ValueError("Resume run not found")
                    if getattr(args, "retry_failed", False):
                        retry_failed_tasks(db, run.id)
                    result = prepare_run(db, run.id)
                    if action == "run":
                        result = (
                            run_sync(db, run.id)
                            if run.execution_mode == "sync"
                            else submit_batch(
                                db,
                                run.id,
                                confirm_submit=args.confirm_submit,
                            )
                            if args.confirm_submit
                            else {
                                **result,
                                "next_step": (
                                    "Review the batch input, then rerun with "
                                    "--confirm-submit or use submit-batch."
                                ),
                            }
                        )
            except ValueError as exc:
                raise SystemExit(str(exc)) from exc
            print(json.dumps(result, indent=2))
    elif args.command == "refresh-planner-regions":
        from app.reference_planner.cases import case_ids, load_case
        from app.reference_planner.region_bridge import BridgeDriftError, refresh_region, region_id

        with SessionLocal() as db:
            for case_id in args.cases or case_ids():
                if db.get(RiskRegion, region_id(case_id)) is None:
                    continue  # never opened: it is created on first use
                try:
                    region = refresh_region(db, load_case(case_id), force=args.force)
                    print(case_id, "ok", region.metadata_json["case_digest"])
                except BridgeDriftError as exc:
                    db.rollback()
                    print(case_id, "refused:", exc)
    elif args.command == "benchmark-propagation":
        print(json.dumps(benchmark(args.dataset), indent=2))
    else:
        from app.api.routes import provenance

        with SessionLocal() as db:
            response = provenance(args.table_id, args.format, db)
            print(response.body.decode() if hasattr(response, "body") else json.dumps(response))


if __name__ == "__main__":
    main()
