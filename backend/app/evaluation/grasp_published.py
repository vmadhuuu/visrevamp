from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy.orm import Session

from app.db.models import CorpusAnnotationRun, Dataset
from app.evaluation.mammotab_offline import (
    _semantic_type_case,
    _sha256,
    _sql_path,
    _write_json,
)

SOURCE_ID = "adfr_grasp_published"
MODEL_ID = "Qwen/Qwen3-Next-80B-A3B-Instruct"
SOURCE_FILENAME = "target_mammotab_2025.qwen3-next-80B-A3B-semtab2025.csv"
SOURCE_URL = (
    "https://ad-publications.cs.uni-freiburg.de/grasp/semtab-2025/mammotab-cea/" + SOURCE_FILENAME
)
PUBLISHED_AT = "2025-10-11T19:09:00+00:00"
CONTEXT_THRESHOLD = 0.65
SAFE_CONTEXT_THRESHOLD = 0.75
GENERIC = {"x", "q1", "q2", "q3", "q4", "na", "n/a", "nil", "-", "–", "—", "?"}


def _write_parquet(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp.parquet")
    pq.write_table(pa.Table.from_pylist(rows), temporary, compression="zstd")
    temporary.replace(path)


def _stable_id(prefix: str, values: list[str]) -> str:
    return f"{prefix}-{hashlib.sha256(chr(31).join(sorted(values)).encode()).hexdigest()[:24]}"


def _latest_luna_glob(run: CorpusAnnotationRun) -> str:
    return _sql_path(Path(run.prediction_path) / "predictions" / "part-*.parquet")


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[\w]+", value.casefold(), flags=re.UNICODE))


def _jaccard(left: set[str], right: set[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def _context_similarity(left: dict[str, Any], right: dict[str, Any]) -> float:
    row_similarity = _jaccard(left["context_tokens"], right["context_tokens"])
    table_similarity = float(left["table_id"] == right["table_id"])
    column_similarity = float(left["column_index"] == right["column_index"])
    return 0.70 * row_similarity + 0.20 * table_similarity + 0.10 * column_similarity


def _independent_groups(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        row["context_tokens"] = _tokens(str(row.get("row_context") or ""))
        buckets[
            (
                str(row.get("normalized_value") or ""),
                str(row.get("normalized_header") or ""),
                str(row.get("schema_context") or ""),
            )
        ].append(row)
    groups: list[list[dict[str, Any]]] = []
    for key in sorted(buckets):
        clusters: list[list[dict[str, Any]]] = []
        for row in sorted(buckets[key], key=lambda item: item["target_id"]):
            destination = next(
                (
                    cluster
                    for cluster in clusters
                    if min(_context_similarity(row, member) for member in cluster)
                    >= CONTEXT_THRESHOLD
                ),
                None,
            )
            if destination is None:
                clusters.append([row])
            else:
                destination.append(row)
        groups.extend(clusters)
    output: list[dict[str, Any]] = []
    blocked_counts: Counter[str] = Counter()
    safe_group_count = 0
    for members in groups:
        group_id = _stable_id("m25ag", [row["target_id"] for row in members])
        similarities = {
            row["target_id"]: (
                sum(_context_similarity(row, other) for other in members if other is not row)
                / max(len(members) - 1, 1)
            )
            for row in members
        }
        representative = max(
            members,
            key=lambda row: (similarities[row["target_id"]], row["target_id"]),
        )
        pairwise = [
            _context_similarity(left, right)
            for index, left in enumerate(members)
            for right in members[index + 1 :]
        ]
        homogeneity = sum(pairwise) / len(pairwise) if pairwise else 1.0
        prediction_counts = Counter(row["predicted_entity_uri"] for row in members)
        prediction_agreement = prediction_counts.most_common(1)[0][1] / len(members)
        raw = str(representative.get("raw_value") or "").strip()
        normalized = raw.casefold()
        compact = re.sub(r"[^\w]+", "", normalized, flags=re.UNICODE)
        reasons = []
        if raw and not compact:
            reasons.append("punctuation-only mention")
        if normalized in GENERIC:
            reasons.append("generic token")
        if len(compact) <= 2:
            reasons.append("very short mention")
        if re.fullmatch(r"[+-]?[0-9][0-9._:/-]*", raw):
            reasons.append("numeric identifier")
        if homogeneity < SAFE_CONTEXT_THRESHOLD:
            reasons.append("high context dispersion")
        if prediction_agreement < 0.80:
            reasons.append("independent prediction disagreement")
        for reason in reasons:
            blocked_counts[reason] += 1
        safe = len(members) > 1 and not reasons
        safe_group_count += int(safe)
        safe_members = members if safe else [representative]
        for row in members:
            output.append(
                {
                    "target_id": row["target_id"],
                    "group_id": group_id,
                    "group_size": len(members),
                    "representative_target_id": representative["target_id"],
                    "is_representative": row is representative,
                    "context_similarity": similarities[row["target_id"]],
                    "context_homogeneity": homogeneity,
                    "prediction_agreement": prediction_agreement,
                    "safe_to_propagate": safe and row in safe_members,
                    "safe_member_count": len(safe_members),
                    "excluded_member_count": len(members) - len(safe_members),
                    "safety_reasons": json.dumps(reasons),
                }
            )
    return output, {
        "group_count": len(groups),
        "grouped_targets": sum(len(group) for group in groups if len(group) > 1),
        "multi_member_groups": sum(len(group) > 1 for group in groups),
        "safe_groups": safe_group_count,
        "blocked_reason_counts": dict(blocked_counts),
        "grouping_inputs": [
            "normalized mention",
            "normalized column header",
            "schema context",
            "neighboring row values",
            "table and column coordinates",
            "independent GRASP prediction distribution",
        ],
        "luna_group_ids_used": False,
    }


def _validate_source(source_path: Path, target_path: Path) -> dict[str, Any]:
    source = (
        f"read_csv('{_sql_path(source_path)}', header=false, columns={{"
        "'table_id':'VARCHAR','challenge_row_index':'BIGINT',"
        "'column_index':'INTEGER','prediction':'VARCHAR'})"
    )
    with duckdb.connect() as connection:
        row = connection.execute(
            f"""
            SELECT count(*) AS source_count,
                   count(DISTINCT (table_id, challenge_row_index, column_index)) coordinates,
                   count(*) FILTER (WHERE prediction IS NULL) null_predictions
            FROM {source}
            """
        ).fetchone()
        extra = connection.execute(
            f"""SELECT count(*) FROM {source} s ANTI JOIN read_parquet('{_sql_path(target_path)}') t
                USING (table_id, challenge_row_index, column_index)"""
        ).fetchone()[0]
        missing = connection.execute(
            f"""SELECT count(*) FROM read_parquet('{_sql_path(target_path)}') t ANTI JOIN {source} s
                USING (table_id, challenge_row_index, column_index)"""
        ).fetchone()[0]
    result = {
        "source_rows": int(row[0]),
        "unique_coordinates": int(row[1]),
        "null_predictions": int(row[2]),
        "extra_coordinates": int(extra),
        "missing_coordinates": int(missing),
    }
    if result != {
        "source_rows": 84_907,
        "unique_coordinates": 84_907,
        "null_predictions": 0,
        "extra_coordinates": 0,
        "missing_coordinates": 0,
    }:
        raise ValueError(f"Published GRASP coordinate validation failed: {result}")
    return result


def import_grasp_published(db: Session, run_id: str) -> dict[str, Any]:
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    dataset = db.get(Dataset, run.dataset_id)
    if not dataset:
        raise ValueError("Dataset not found")
    root = Path(dataset.metadata_json["root"]) / "external_baselines" / SOURCE_ID
    source_root = root / "source"
    source_path = source_root / SOURCE_FILENAME
    target_root = (
        Path(dataset.metadata_json["root"])
        / "benchmark"
        / str(dataset.metadata_json["official_benchmark"]["version"])
    )
    target_path = target_root / "targets.parquet"
    manifest_path = root / "manifest.json"
    prediction_path = root / "predictions.parquet"
    group_path = root / "groups.parquet"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for artifact in manifest["artifacts"]:
            path = root / artifact["path"]
            if not path.exists() or _sha256(path) != artifact["sha256"]:
                raise ValueError(f"Immutable GRASP baseline artifact changed: {path}")
        return manifest
    if not source_path.exists():
        raise ValueError(f"Published prediction CSV is not downloaded: {source_path}")
    validation = _validate_source(source_path, target_path)
    config_paths = sorted(source_root.glob("*.config.json"))
    if not config_paths:
        raise ValueError("Published GRASP configuration metadata is missing")
    configs = [json.loads(path.read_text(encoding="utf-8")) for path in config_paths]
    if any(config != configs[0] for config in configs[1:]):
        raise ValueError("Published chunk configurations differ; import requires diagnosis")
    source = (
        f"read_csv('{_sql_path(source_path)}', header=false, columns={{"
        "'table_id':'VARCHAR','challenge_row_index':'BIGINT',"
        "'column_index':'INTEGER','prediction':'VARCHAR'})"
    )
    with duckdb.connect() as connection:
        cursor = connection.execute(
            f"""
            WITH luna AS (
              SELECT * EXCLUDE (rn) FROM (
                SELECT target_id, predicted_entity_uri, predicted_entity_label,
                  row_number() OVER (PARTITION BY target_id ORDER BY predicted_at DESC,
                    CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC) rn
                FROM read_parquet('{_latest_luna_glob(run)}', union_by_name=true)
              ) WHERE rn=1
            ), mapped AS (
              SELECT t.*, s.prediction AS published_identifier,
                CASE WHEN s.prediction='NIL' THEN 'NIL'
                     ELSE 'http://www.wikidata.org/entity/' || s.prediction END AS predicted_entity_uri
              FROM read_parquet('{_sql_path(target_path)}') t JOIN {source} s
              USING (table_id, challenge_row_index, column_index)
            )
            SELECT m.*, coalesce(
                CASE WHEN l.predicted_entity_uri=m.predicted_entity_uri THEN l.predicted_entity_label END,
                CASE WHEN m.published_identifier='NIL' THEN 'NIL'
                     ELSE 'Wikidata ' || m.published_identifier END
              ) predicted_entity_label
            FROM mapped m LEFT JOIN luna l USING(target_id)
            ORDER BY m.target_id
            """
        )
        names = [item[0] for item in cursor.description]
        mapped = [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    groups, group_stats = _independent_groups(mapped)
    group_by_target = {item["target_id"]: item for item in groups}
    prompt_hash = hashlib.sha256(
        (SOURCE_URL + _sha256(source_path) + _sha256(config_paths[0])).encode()
    ).hexdigest()
    predictions = []
    for row in mapped:
        group = group_by_target[row["target_id"]]
        predictions.append(
            {
                "target_id": row["target_id"],
                "table_id": row["table_id"],
                "row_index": row["row_index"],
                "column_index": row["column_index"],
                "raw_value": row["raw_value"],
                "status": "predicted",
                "predicted_entity_uri": row["predicted_entity_uri"],
                "predicted_entity_label": row["predicted_entity_label"],
                "kg_source": "wikidata",
                "model_confidence": None,
                "uncertainty": None,
                "explanation": "Imported unchanged from the published AD Freiburg GRASP SemTab 2025 output.",
                "evidence": json.dumps(
                    [{"kind": "external_published_output", "reference": SOURCE_URL}]
                ),
                "conflicting_evidence": "[]",
                "alternatives": "[]",
                "requires_review": False,
                "model_identifier": MODEL_ID,
                "prompt_version": "adfr_grasp_semtab2025_published",
                "prompt_hash": prompt_hash,
                "predicted_at": datetime.fromisoformat(PUBLISHED_AT),
                "input_tokens": 0,
                "cached_input_tokens": 0,
                "output_tokens": 0,
                "cost": 0.0,
                "response_id": None,
                "shard_id": None,
                "error": None,
                "annotation_source": SOURCE_ID,
                "candidate_list": "[]",
                "group_id": group["group_id"],
                "group_size": group["group_size"],
                "representative_target_id": group["representative_target_id"],
                "is_representative": group["is_representative"],
                "propagation_status": "direct_external",
                "propagation_confidence": None,
                "expected_blast_radius": group["safe_member_count"],
                "verification_status": "unreviewed",
                "decision_cache_key": None,
                "embedding_model": None,
                "embedding_tokens": 0,
                "embedding_cost": 0.0,
                "published_identifier": row["published_identifier"],
                "external_source_url": SOURCE_URL,
                "context_homogeneity": group["context_homogeneity"],
                "prediction_agreement": group["prediction_agreement"],
                "safe_to_propagate": group["safe_to_propagate"],
                "safe_member_count": group["safe_member_count"],
                "excluded_member_count": group["excluded_member_count"],
                "safety_reasons": group["safety_reasons"],
            }
        )
    _write_parquet(prediction_path, predictions)
    _write_parquet(group_path, groups)
    artifacts = []
    for path, kind in [
        (source_path, "published_prediction_csv"),
        *[(path, "published_configuration") for path in config_paths],
        (prediction_path, "mapped_predictions"),
        (group_path, "visrevamp_independent_groups"),
    ]:
        artifacts.append(
            {
                "kind": kind,
                "path": str(path.relative_to(root)),
                "sha256": _sha256(path),
                "bytes": path.stat().st_size,
            }
        )
    manifest = {
        "source_id": SOURCE_ID,
        "baseline_version": "adfr-grasp-published-v1",
        "frozen_at": datetime.now(UTC).isoformat(),
        "provenance": "Externally published SOTA output from AD Freiburg GRASP; imported unchanged.",
        "repository_url": "https://github.com/ad-freiburg/grasp",
        "source_url": SOURCE_URL,
        "model_identifier": MODEL_ID,
        "configuration": configs[0],
        "coordinate_validation": validation,
        "grouping": group_stats,
        "confidence_available": False,
        "uncertainty_available": False,
        "luna_baseline_modified": False,
        "llm_api_calls": 0,
        "artifacts": artifacts,
    }
    _write_json(manifest_path, manifest)
    return manifest


def _metric(row: tuple[int, int, int, int, int]) -> dict[str, Any]:
    total, submitted, correct, nil_total, nil_correct = map(int, row)
    precision = correct / submitted if submitted else 0.0
    recall = correct / total if total else 0.0
    return {
        "total": total,
        "submitted": submitted,
        "correct": correct,
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "accuracy": correct / total if total else 0.0,
        "coverage": submitted / total if total else 0.0,
        "unresolved_rate": (total - submitted) / total if total else 0.0,
        "nil_total": nil_total,
        "nil_correct": nil_correct,
    }


def _aggregate_metric(
    connection: duckdb.DuckDBPyConnection, path: Path, where: str
) -> dict[str, Any]:
    return _metric(
        connection.execute(
            f"""
            SELECT count(*), count(predicted_entity_uri), count(*) FILTER (WHERE correct),
                   count(*) FILTER (WHERE label_state='NIL'),
                   count(*) FILTER (WHERE label_state='NIL' AND correct)
            FROM read_parquet('{_sql_path(path)}') WHERE {where}
            """
        ).fetchone()
    )


def _simulation_rows(path: Path) -> list[dict[str, Any]]:
    with duckdb.connect() as connection:
        cursor = connection.execute(
            f"""
            SELECT target_id, table_id, group_id, group_size, representative_target_id,
                   is_representative, predicted_entity_uri, label_state, accepted_uris,
                   official_label, correct, context_homogeneity, prediction_agreement,
                   safe_to_propagate, safe_member_count, excluded_member_count,
                   safety_reasons, luna_predicted_entity_uri, system_disagreement,
                   raw_value, normalized_value
            FROM read_parquet('{_sql_path(path)}') ORDER BY target_id
            """
        )
        names = [item[0] for item in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _oracle_truth(row: dict[str, Any]) -> str:
    if row["label_state"] == "NIL":
        return "NIL"
    accepted = row["accepted_uris"] or []
    return str(accepted[0] if accepted else row["official_label"])


def _accepts_oracle(row: dict[str, Any], entity: str) -> bool:
    return (
        entity == "NIL"
        if row["label_state"] == "NIL"
        else entity in set(row["accepted_uris"] or [])
    )


def _grasp_risk(row: dict[str, Any]) -> float:
    # A transparent, GT-free review-risk heuristic; not a confidence or calibrated probability.
    risk = 0.20 + 0.65 * float(row["system_disagreement"])
    risk += 0.10 * float(row["predicted_entity_uri"] == "NIL")
    risk += 0.05 * float(str(row["normalized_value"] or "") in GENERIC)
    return risk


def _simulation_cases(rows: list[dict[str, Any]], safe: bool) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["group_id"]].append(row)
    cases = []
    for _group_id, members in sorted(grouped.items()):
        representative = next(
            (row for row in members if row["target_id"] == row["representative_target_id"]),
            members[0],
        )
        can_propagate = len(members) > 1 and bool(representative["safe_to_propagate"])
        case_members = [members] if not safe or can_propagate else [[row] for row in members]
        for selected_members in case_members:
            selected_rep = (
                representative if representative in selected_members else selected_members[0]
            )
            homogeneity = float(selected_rep["context_homogeneity"] or 0)
            agreement = float(selected_rep["prediction_agreement"] or 0)
            estimated_errors = sum(_grasp_risk(row) for row in selected_members)
            transfer = homogeneity * agreement if len(selected_members) > 1 else 1.0
            utility = estimated_errors * transfer / (1.0 + (1.0 - homogeneity))
            cases.append(
                {
                    "case_id": _stable_id("m25gc", [row["target_id"] for row in selected_members]),
                    "representative": selected_rep,
                    "members": selected_members,
                    "utility": utility,
                    "safety_reasons": json.loads(selected_rep["safety_reasons"] or "[]"),
                    "safe_members": len(selected_members),
                    "excluded_members": len(members) - len(selected_members),
                    "why_prioritized": (
                        f"Estimated review risk {estimated_errors:.2f} × transfer proxy {transfer:.2f}; "
                        f"{sum(row['system_disagreement'] for row in selected_members)} annotator disagreements."
                    ),
                }
            )
    return cases


def _simulate(
    rows: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    policy: str,
    budget: int = 5_000,
) -> dict[str, Any]:
    if policy == "random":
        ordered = list(cases)
        random.Random(42).shuffle(ordered)
    elif policy in {"largest_group_first", "original_visrevamp"}:
        ordered = sorted(cases, key=lambda case: (-len(case["members"]), case["case_id"]))
    elif policy == "disagreement_first":
        ordered = sorted(
            cases,
            key=lambda case: (
                -sum(row["system_disagreement"] for row in case["members"]),
                -len(case["members"]),
                case["case_id"],
            ),
        )
    else:
        ordered = sorted(cases, key=lambda case: (-case["utility"], case["case_id"]))
    total = len(rows)
    correct_count = sum(bool(row["correct"]) for row in rows)
    remaining_risk = sum(_grasp_risk(row) for row in rows if not row["correct"])
    covered = 0
    propagated = 0
    propagated_correct = 0
    harmful_decisions = 0
    harmful_members = 0
    curve = [
        {
            "corrections": 0,
            "accuracy": correct_count / total,
            "verified_coverage": 0.0,
            "remaining_errors": total - correct_count,
            "remaining_risk": remaining_risk,
        }
    ]
    for correction_index, case in enumerate(ordered[: min(budget, len(ordered))], start=1):
        entity = _oracle_truth(case["representative"])
        before = sum(bool(row["correct"]) for row in case["members"])
        after = sum(_accepts_oracle(row, entity) for row in case["members"])
        harmful = sum(
            bool(row["correct"]) and not _accepts_oracle(row, entity) for row in case["members"]
        )
        harmful_decisions += int(harmful > 0)
        harmful_members += harmful
        correct_count += after - before
        covered += len(case["members"])
        remaining_risk -= sum(_grasp_risk(row) for row in case["members"] if not row["correct"])
        if len(case["members"]) > 1:
            propagated += len(case["members"]) - 1
            propagated_correct += sum(
                _accepts_oracle(row, entity)
                for row in case["members"]
                if row is not case["representative"]
            )
        curve.append(
            {
                "corrections": correction_index,
                "accuracy": correct_count / total,
                "verified_coverage": covered / total,
                "remaining_errors": total - correct_count,
                "remaining_risk": max(0.0, remaining_risk),
            }
        )
    checkpoints = {0, 1, 5, 10, 25, 50, 100, 250, 500, 1000, 2000, min(budget, len(ordered))}
    return {
        "curve": curve,
        "checkpoints": [point for point in curve if point["corrections"] in checkpoints],
        "auc_accuracy": sum(point["accuracy"] for point in curve) / len(curve),
        "final": curve[-1],
        "propagated_members": propagated,
        "propagated_correct": propagated_correct,
        "propagation_precision": propagated_correct / propagated if propagated else 0.0,
        "propagation_coverage": propagated / total,
        "harmful_propagations": harmful_decisions,
        "harmful_members": harmful_members,
    }


def evaluate_grasp_published(db: Session, run_id: str) -> dict[str, Any]:
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    dataset = db.get(Dataset, run.dataset_id)
    if not dataset:
        raise ValueError("Dataset not found")
    manifest = import_grasp_published(db, run_id)
    root = Path(dataset.metadata_json["root"]) / "external_baselines" / SOURCE_ID
    report_path = root / "evaluation" / "report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        _write_overview(report_path.parent / "overview.json", report)
        return report
    evaluation_root = root / "evaluation"
    evaluation_root.mkdir(parents=True, exist_ok=True)
    target_path = evaluation_root / "targets.parquet"
    predictions = root / "predictions.parquet"
    benchmark_root = (
        Path(dataset.metadata_json["root"])
        / "benchmark"
        / str(dataset.metadata_json["official_benchmark"]["version"])
    )
    corpus_db = Path(dataset.metadata_json["duckdb_path"])
    with duckdb.connect() as connection:
        connection.execute(f"ATTACH '{_sql_path(corpus_db)}' AS corpus (READ_ONLY)")
        connection.execute(
            f"""
            COPY (
              WITH luna AS (
                SELECT * EXCLUDE(rn) FROM (
                  SELECT *,row_number() OVER(PARTITION BY target_id ORDER BY predicted_at DESC,
                    CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC) rn
                  FROM read_parquet('{_latest_luna_glob(run)}',union_by_name=true)
                ) WHERE rn=1
              )
              SELECT p.*, t.normalized_value, t.normalized_header, t.row_context,
                t.schema_context, g.official_label, g.accepted_uris, g.label_state,
                i.challenge_tags, c.display_name column_name,
                {_semantic_type_case()} AS inferred_semantic_type,
                CASE WHEN g.label_state='NIL' THEN p.predicted_entity_uri='NIL'
                     ELSE list_contains(g.accepted_uris,p.predicted_entity_uri) END correct,
                l.predicted_entity_uri luna_predicted_entity_uri,
                l.predicted_entity_label luna_predicted_entity_label,
                l.status luna_status, l.annotation_source luna_annotation_source,
                l.propagation_status luna_propagation_status,
                CASE WHEN g.label_state='NIL' THEN l.predicted_entity_uri='NIL'
                     ELSE list_contains(g.accepted_uris,l.predicted_entity_uri) END luna_correct,
                p.predicted_entity_uri IS DISTINCT FROM l.predicted_entity_uri system_disagreement
              FROM read_parquet('{_sql_path(predictions)}') p
              JOIN read_parquet('{_sql_path(benchmark_root / "targets.parquet")}') t USING(target_id)
              JOIN read_parquet('{_sql_path(benchmark_root / "ground_truth/cea.parquet")}') g USING(target_id)
              LEFT JOIN luna l USING(target_id)
              LEFT JOIN corpus.table_index i ON i.table_id=p.table_id
              LEFT JOIN corpus.columns c ON c.table_id=p.table_id AND c.column_index=p.column_index
            ) TO '{_sql_path(target_path)}' (FORMAT PARQUET,COMPRESSION ZSTD)
            """
        )
        overall = _aggregate_metric(connection, target_path, "true")
        corpus_counts_row = connection.execute(
            f"""
            SELECT count(*) total_targets,count(predicted_entity_uri) annotated_targets,
              count(DISTINCT predicted_entity_uri) unique_predictions,
              count(*) FILTER(WHERE propagation_status LIKE 'propagated%') propagated_predictions,
              count(*) FILTER(WHERE predicted_entity_uri IS NULL OR status='unresolved') unresolved_targets,
              coalesce(sum(cost),0)::DOUBLE actual_api_expenditure
            FROM read_parquet('{_sql_path(target_path)}')
            """
        )
        corpus_count_names = [item[0] for item in corpus_counts_row.description]
        corpus_counts = dict(zip(corpus_count_names, corpus_counts_row.fetchone(), strict=True))
        nil = _aggregate_metric(connection, target_path, "label_state='NIL'")
        non_nil = _aggregate_metric(connection, target_path, "label_state<>'NIL'")
        semantic_cursor = connection.execute(
            f"""
            SELECT inferred_semantic_type semantic_type,count(*) total,
              count(*) submitted,count(*) FILTER(WHERE correct) correct,
              count(*) FILTER(WHERE correct)::DOUBLE/count(*) accuracy,
              count(*) FILTER(WHERE correct)::DOUBLE/count(*) AS "precision",
              count(*) FILTER(WHERE correct)::DOUBLE/count(*) recall,
              count(*) FILTER(WHERE correct)::DOUBLE/count(*) f1,
              1.0::DOUBLE coverage,0.0::DOUBLE unresolved_rate
            FROM read_parquet('{_sql_path(target_path)}') GROUP BY ALL ORDER BY total DESC
            """
        )
        semantic_names = [item[0] for item in semantic_cursor.description]
        semantic_metrics = [
            dict(zip(semantic_names, row, strict=True)) for row in semantic_cursor.fetchall()
        ]
        challenges_cursor = connection.execute(
            f"""
            SELECT challenge,count(*) total,count(*) FILTER(WHERE correct) correct,
              count(*) FILTER(WHERE correct)::DOUBLE/count(*) accuracy
            FROM read_parquet('{_sql_path(target_path)}'),unnest(challenge_tags) tags(challenge)
            GROUP BY challenge ORDER BY total DESC
            """
        )
        challenge_names = [item[0] for item in challenges_cursor.description]
        challenge_metrics = [
            dict(zip(challenge_names, row, strict=True)) for row in challenges_cursor.fetchall()
        ]
        group_metrics = connection.execute(
            f"""
            WITH base AS (
              SELECT *,CASE WHEN label_state='NIL' THEN 'NIL'
                ELSE array_to_string(list_sort(accepted_uris),'|') END truth_key
              FROM read_parquet('{_sql_path(target_path)}')
            ),freq AS (SELECT group_id,truth_key,count(*) n FROM base GROUP BY ALL),
            purity AS (SELECT group_id,max(n)::DOUBLE/sum(n) purity FROM freq GROUP BY group_id),
            representatives AS (
              SELECT group_id,CASE WHEN label_state='NIL' THEN 'NIL' ELSE list_extract(accepted_uris,1) END rep_truth,
                     correct rep_correct
              FROM base WHERE is_representative
            ),transfers AS (
              SELECT b.*,r.rep_truth,r.rep_correct,
                CASE WHEN b.label_state='NIL' THEN r.rep_truth='NIL'
                     ELSE list_contains(b.accepted_uris,r.rep_truth) END transfer_correct
              FROM base b JOIN representatives r USING(group_id)
            )
            SELECT count(DISTINCT t.group_id),avg(p.purity),
              count(*) FILTER(WHERE t.is_representative AND t.correct)::DOUBLE/
                nullif(count(*) FILTER(WHERE t.is_representative),0),
              count(*) FILTER(WHERE t.group_size>1 AND NOT t.is_representative) propagated,
              count(*) FILTER(WHERE t.group_size>1 AND NOT t.is_representative AND t.transfer_correct) propagated_correct,
              count(*) FILTER(WHERE t.group_size>1 AND NOT t.is_representative AND t.correct AND NOT t.transfer_correct) harmful_members,
              count(*) FILTER(WHERE t.safe_to_propagate AND NOT t.is_representative) safe_propagated,
              count(*) FILTER(WHERE t.safe_to_propagate AND NOT t.is_representative AND t.transfer_correct) safe_correct,
              count(*) FILTER(WHERE t.safe_to_propagate AND NOT t.is_representative AND t.correct AND NOT t.transfer_correct) safe_harmful
            FROM transfers t JOIN purity p USING(group_id)
            """
        ).fetchone()
        comparison_cursor = connection.execute(
            f"""
            SELECT count(*) total,
              count(*) FILTER(WHERE correct AND luna_correct) both_correct,
              count(*) FILTER(WHERE correct AND NOT coalesce(luna_correct,false)) grasp_only_correct,
              count(*) FILTER(WHERE NOT correct AND coalesce(luna_correct,false)) luna_only_correct,
              count(*) FILTER(WHERE NOT correct AND NOT coalesce(luna_correct,false)) both_wrong,
              count(*) FILTER(WHERE system_disagreement) disagreements,
              count(*) FILTER(WHERE system_disagreement AND (NOT correct OR NOT coalesce(luna_correct,false))) disagreement_errors,
              count(*) FILTER(WHERE NOT system_disagreement AND (NOT correct OR NOT coalesce(luna_correct,false))) agreement_errors,
              count(*) FILTER(WHERE NOT correct AND NOT coalesce(luna_correct,false) AND NOT system_disagreement) shared_same_wrong
            FROM read_parquet('{_sql_path(target_path)}')
            """
        )
        comparison_names = [item[0] for item in comparison_cursor.description]
        comparison = dict(zip(comparison_names, comparison_cursor.fetchone(), strict=True))
        repeated_cursor = connection.execute(
            f"""
            SELECT normalized_value,predicted_entity_uri,luna_predicted_entity_uri,official_label,
                   count(*) occurrences,count(DISTINCT table_id) table_count
            FROM read_parquet('{_sql_path(target_path)}')
            WHERE NOT correct OR NOT coalesce(luna_correct,false)
            GROUP BY ALL HAVING count(*)>1 ORDER BY occurrences DESC LIMIT 100
            """
        )
        repeated_names = [item[0] for item in repeated_cursor.description]
        repeated = [
            dict(zip(repeated_names, row, strict=True)) for row in repeated_cursor.fetchall()
        ]

    simulation_rows = _simulation_rows(target_path)
    original_cases = _simulation_cases(simulation_rows, safe=False)
    safe_cases = _simulation_cases(simulation_rows, safe=True)
    simulations = {
        "random": _simulate(simulation_rows, original_cases, "random"),
        "uncertainty_only": {
            "available": False,
            "reason": "The published CSV contains no confidence or uncertainty values.",
        },
        "largest_group_first": _simulate(simulation_rows, original_cases, "largest_group_first"),
        "original_visrevamp": _simulate(simulation_rows, original_cases, "original_visrevamp"),
        "revised_safe_impact": _simulate(simulation_rows, safe_cases, "revised_safe_impact"),
        "annotator_disagreement_first": _simulate(
            simulation_rows, original_cases, "disagreement_first"
        ),
    }
    propagated, propagated_correct = int(group_metrics[3]), int(group_metrics[4])
    safe_propagated, safe_correct = int(group_metrics[6]), int(group_metrics[7])
    report = {
        "source_id": SOURCE_ID,
        "baseline_version": manifest["baseline_version"],
        "evaluated_at": datetime.now(UTC).isoformat(),
        "coordinate_validation": manifest["coordinate_validation"],
        "published_score_reproduced": abs(overall["f1"] - 0.758) <= 0.005,
        "overall": overall,
        "corpus_counts": corpus_counts,
        "nil_vs_non_nil": {"NIL": nil, "non_NIL": non_nil},
        "by_challenge": challenge_metrics,
        "by_semantic_type": semantic_metrics,
        "by_provenance": [
            {
                "provenance": "adfr_grasp_published:direct_external",
                **overall,
                "confidence_available": False,
            }
        ],
        "confidence": {
            "available": False,
            "reason": "No confidence or uncertainty field exists in the published final CSV.",
        },
        "group_metrics": {
            "group_count": int(group_metrics[0]),
            "mean_group_purity": float(group_metrics[1]),
            "representative_accuracy": float(group_metrics[2]),
            "ungated_propagation_precision": (
                propagated_correct / propagated if propagated else 0.0
            ),
            "ungated_propagation_coverage": propagated / overall["total"],
            "ungated_harmful_members": int(group_metrics[5]),
            "safe_propagation_precision": safe_correct / safe_propagated
            if safe_propagated
            else 0.0,
            "safe_propagation_coverage": safe_propagated / overall["total"],
            "safe_harmful_members": int(group_metrics[8]),
            "groups_are_visrevamp_post_import": True,
            "luna_groups_used": False,
        },
        "comparison_with_luna": comparison,
        "repeated_error_patterns": repeated,
        "simulated_verification": {
            "budget": 5_000,
            "ground_truth_runtime_use": False,
            "oracle_use": "Only after a policy selects a case, as the simulated human answer.",
            "policies": simulations,
        },
    }
    _write_json(evaluation_root / "simulation.json", report["simulated_verification"])
    _write_json(report_path, report)
    _write_overview(report_path.parent / "overview.json", report)
    return report


def _write_overview(path: Path, report: dict[str, Any]) -> None:
    """Persist the UI summary without the 5,001-point curves kept in the frozen report."""
    compact = deepcopy(report)
    for policy in compact.get("simulated_verification", {}).get("policies", {}).values():
        policy.pop("curve", None)
    _write_json(path, compact)
