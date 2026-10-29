from __future__ import annotations

import hashlib
import json
import random
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.datasets.corpus_store import corpus_run_dict
from app.db.models import CorpusAnnotationRun, CorpusCorrection, Dataset

BASELINE_VERSION = "mammotab25-luna-baseline-v1"
EVALUATION_VERSION = "mammotab25-offline-evaluation-v1"
SIMULATION_MAX_CORRECTIONS = 5_000


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def _records(cursor: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    columns = [description[0] for description in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def _prediction_paths(run: CorpusAnnotationRun) -> list[Path]:
    return sorted((Path(run.prediction_path) / "predictions").glob("part-*.parquet"))


def freeze_baseline(db: Session, run_id: str) -> dict[str, Any]:
    """Create an immutable, checksummed snapshot without copying any reference labels."""
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    dataset = db.get(Dataset, run.dataset_id)
    if not dataset:
        raise ValueError("Dataset not found")
    sources = _prediction_paths(run)
    if not sources:
        raise ValueError("No persisted predictions are available")
    root = Path(run.prediction_path) / "evaluation" / "baseline-v1"
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for artifact in manifest["artifacts"]:
            frozen = root / artifact["path"]
            if not frozen.exists() or _sha256(frozen) != artifact["sha256"]:
                raise ValueError(f"Frozen baseline artifact changed: {frozen}")
        return manifest

    frozen_predictions = root / "predictions"
    frozen_prompts = root / "prompts"
    frozen_predictions.mkdir(parents=True, exist_ok=True)
    frozen_prompts.mkdir(parents=True, exist_ok=True)
    artifacts: list[dict[str, Any]] = []
    for source in sources:
        target = frozen_predictions / source.name
        if target.exists() and _sha256(target) != _sha256(source):
            raise ValueError(f"Partial baseline differs from prediction source: {target}")
        if not target.exists():
            shutil.copy2(source, target)
        artifacts.append(
            {
                "kind": "prediction_part",
                "path": str(target.relative_to(root)),
                "sha256": _sha256(target),
                "bytes": target.stat().st_size,
                "source_path": str(source.resolve()),
                "source_sha256": _sha256(source),
            }
        )
    for source in sorted(Path(run.prediction_path).glob("*.txt")):
        target = frozen_prompts / source.name
        if target.exists() and _sha256(target) != _sha256(source):
            raise ValueError(f"Partial baseline differs from prompt source: {target}")
        if not target.exists():
            shutil.copy2(source, target)
        artifacts.append(
            {
                "kind": "prompt",
                "path": str(target.relative_to(root)),
                "sha256": _sha256(target),
                "bytes": target.stat().st_size,
                "source_path": str(source.resolve()),
            }
        )

    paths = ",".join(
        f"'{_sql_path(root / item['path'])}'"
        for item in artifacts
        if item["kind"] == "prediction_part"
    )
    with duckdb.connect() as connection:
        latest = connection.execute(
            f"""
            WITH latest AS (
              SELECT * EXCLUDE (rn) FROM (
                SELECT *, row_number() OVER (
                  PARTITION BY target_id ORDER BY predicted_at DESC,
                  CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC
                ) rn FROM read_parquet([{paths}], union_by_name=true)
              ) WHERE rn = 1
            )
            SELECT count(*) target_count,
                   count(*) FILTER (WHERE status = 'predicted') predicted_count,
                   count(*) FILTER (WHERE status = 'unresolved') unresolved_count,
                   count(*) FILTER (WHERE status = 'failed') failed_count,
                   sum(input_tokens)::BIGINT input_tokens,
                   sum(cached_input_tokens)::BIGINT cached_input_tokens,
                   sum(output_tokens)::BIGINT output_tokens,
                   sum(cost) AS total_cost,
                   sum(coalesce(embedding_tokens, 0))::BIGINT embedding_tokens,
                   sum(coalesce(embedding_cost, 0)) embedding_cost
            FROM latest
            """
        ).fetchone()
    corrections = list(
        db.scalars(
            select(CorpusCorrection)
            .where(CorpusCorrection.dataset_id == run.dataset_id)
            .order_by(CorpusCorrection.created_at)
        ).all()
    )
    frozen_corrections = [
        {
            "id": item.id,
            "target_id": item.target_id,
            "action": item.action,
            "status": item.status,
            "proposed_label": item.proposed_label,
            "evidence": item.evidence,
            "actor": item.actor,
            "created_at": item.created_at.isoformat(),
            "applied_at": item.applied_at.isoformat() if item.applied_at else None,
            "undone_at": item.undone_at.isoformat() if item.undone_at else None,
        }
        for item in corrections
    ]
    corrections_path = root / "corrections.json"
    _write_json(corrections_path, frozen_corrections)
    artifacts.append(
        {
            "kind": "correction_history",
            "path": "corrections.json",
            "sha256": _sha256(corrections_path),
            "bytes": corrections_path.stat().st_size,
        }
    )
    manifest = {
        "baseline_version": BASELINE_VERSION,
        "frozen_at": datetime.now(UTC).isoformat(),
        "run": corpus_run_dict(run),
        "dataset": {"id": dataset.id, "name": dataset.name, "version": dataset.version},
        "latest_prediction_accounting": {
            "targets": int(latest[0]),
            "predicted": int(latest[1]),
            "unresolved": int(latest[2]),
            "failed": int(latest[3]),
            "input_tokens": int(latest[4] or 0),
            "cached_input_tokens": int(latest[5] or 0),
            "output_tokens": int(latest[6] or 0),
            "prediction_cost": float(latest[7] or 0),
            "embedding_tokens": int(latest[8] or 0),
            "embedding_cost": float(latest[9] or 0),
            "run_actual_cost": float(run.actual_cost),
        },
        "artifacts": artifacts,
        "ground_truth_included": False,
        "isolation_statement": (
            "No official MammoTab labels are copied into this baseline. References are opened "
            "only by the offline evaluator after the prediction snapshot is sealed."
        ),
    }
    _write_json(manifest_path, manifest)
    return manifest


def _semantic_type_case() -> str:
    # This is explicitly a GT-free, coarse structural stratum rather than a Wikidata class.
    return """
    CASE
      WHEN regexp_matches(lower(coalesce(c.display_name, t.normalized_header, '')), '(year|date|time|day|month|season|age|number|rank|score|population|area|length|weight)')
        OR regexp_matches(trim(t.raw_value), '^[+-]?[0-9][0-9.,:/-]*$') THEN 'numeric_or_temporal'
      WHEN regexp_matches(lower(coalesce(c.display_name, '')), '(person|name|player|author|artist|director|winner|actor|member|founder|mayor|president)') THEN 'person'
      WHEN regexp_matches(lower(coalesce(c.display_name, '')), '(country|city|place|location|state|region|district|province|venue|birthplace)') THEN 'place'
      WHEN regexp_matches(lower(coalesce(c.display_name, '')), '(club|team|company|organization|organisation|university|school|publisher|label|party|agency)') THEN 'organization'
      WHEN regexp_matches(lower(coalesce(c.display_name, '')), '(film|movie|book|album|song|title|work|series|episode|novel|game)') THEN 'creative_work'
      WHEN regexp_matches(lower(coalesce(c.display_name, '')), '(species|genus|family|taxon|organism|plant|animal)') THEN 'biological_taxon'
      ELSE 'other_or_unknown'
    END
    """


def _build_scored_targets(
    run: CorpusAnnotationRun, dataset: Dataset, baseline: dict[str, Any]
) -> tuple[Path, Path]:
    baseline_root = Path(run.prediction_path) / "evaluation" / "baseline-v1"
    output_root = Path(run.prediction_path) / "evaluation" / "offline-v1"
    output_root.mkdir(parents=True, exist_ok=True)
    target_path = output_root / "targets.parquet"
    group_path = output_root / "groups.parquet"
    benchmark_version = (dataset.metadata_json.get("official_benchmark") or {}).get("version")
    benchmark_root = Path(dataset.metadata_json["root"]) / "benchmark" / str(benchmark_version)
    prediction_paths = [
        baseline_root / item["path"]
        for item in baseline["artifacts"]
        if item["kind"] == "prediction_part"
    ]
    paths = ",".join(f"'{_sql_path(path)}'" for path in prediction_paths)
    corpus_db = Path(dataset.metadata_json["duckdb_path"])
    with duckdb.connect() as connection:
        connection.execute(f"ATTACH '{_sql_path(corpus_db)}' AS corpus (READ_ONLY)")
        connection.execute(
            f"""
            COPY (
              WITH predictions AS (
                SELECT * EXCLUDE (rn) FROM (
                  SELECT *, row_number() OVER (
                    PARTITION BY target_id ORDER BY predicted_at DESC,
                    CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC
                  ) rn FROM read_parquet([{paths}], union_by_name=true)
                ) WHERE rn = 1
              ), scored AS (
                SELECT t.target_id, t.table_id, t.row_index, t.column_index,
                       t.raw_value, t.normalized_value, t.normalized_header,
                       t.row_context, t.schema_context,
                       c.display_name AS column_name, c.primitive_type,
                       i.challenge_tags,
                       g.official_label, g.accepted_uris, g.label_state,
                       p.* EXCLUDE (target_id, table_id, row_index, column_index, raw_value),
                       CASE WHEN g.label_state = 'NIL' THEN p.predicted_entity_uri = 'NIL'
                            ELSE list_contains(g.accepted_uris, p.predicted_entity_uri) END AS correct,
                       CASE WHEN p.predicted_entity_uri IS NULL THEN false ELSE true END AS submitted,
                       CASE WHEN p.status = 'predicted' THEN true ELSE false END AS resolved,
                       {_semantic_type_case()} AS inferred_semantic_type,
                       CASE p.uncertainty WHEN 'high' THEN 5 WHEN 'medium' THEN 2 ELSE 0 END
                         + CASE WHEN p.requires_review THEN 10 ELSE 0 END
                         + CASE WHEN p.status = 'failed' THEN 18 WHEN p.status = 'unresolved' THEN 14 ELSE 0 END
                         + least(coalesce(json_array_length(p.conflicting_evidence), 0), 3) * 3
                         + least(coalesce(json_array_length(p.alternatives), 0), 4)
                         + log2(coalesce(p.group_size, 1) + 1)
                         - coalesce(p.model_confidence, 0) AS impact_priority
                FROM read_parquet('{_sql_path(benchmark_root / "targets.parquet")}') t
                JOIN read_parquet('{_sql_path(benchmark_root / "ground_truth" / "cea.parquet")}') g USING (target_id)
                LEFT JOIN predictions p USING (target_id)
                LEFT JOIN corpus.columns c ON c.table_id=t.table_id AND c.column_index=t.column_index
                LEFT JOIN corpus.table_index i ON i.table_id=t.table_id
              ) SELECT * FROM scored
            ) TO '{_sql_path(target_path)}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
        connection.execute(
            f"""
            COPY (
              WITH labels AS (
                SELECT *, CASE WHEN label_state='NIL' THEN 'NIL'
                  ELSE array_to_string(list_sort(accepted_uris), '|') END AS truth_key
                FROM read_parquet('{_sql_path(target_path)}')
                WHERE group_id IS NOT NULL
              ), frequencies AS (
                SELECT group_id, truth_key, count(*) n FROM labels GROUP BY ALL
              ), stats AS (
                SELECT group_id, sum(n)::BIGINT members, max(n)::BIGINT majority_members,
                       count(*)::BIGINT distinct_truths
                FROM frequencies GROUP BY group_id
              )
              SELECT l.group_id, any_value(l.representative_target_id) representative_target_id,
                     max(l.group_size)::BIGINT declared_group_size, s.members,
                     s.majority_members::DOUBLE / nullif(s.members, 0) AS purity,
                     s.distinct_truths,
                     count(*) FILTER (WHERE l.is_representative)::BIGINT representative_rows,
                     count(*) FILTER (WHERE l.is_representative AND l.correct)::BIGINT representative_correct,
                     count(*) FILTER (WHERE l.propagation_status LIKE 'propagated%')::BIGINT propagated_members,
                     count(*) FILTER (WHERE l.propagation_status LIKE 'propagated%' AND l.correct)::BIGINT propagated_correct,
                     count(*) FILTER (WHERE NOT l.correct OR l.correct IS NULL)::BIGINT errors,
                     count(*) FILTER (WHERE l.status <> 'predicted')::BIGINT unresolved_or_failed,
                     min(l.normalized_value) normalized_value,
                     list(distinct l.table_id)[:20] sample_table_ids
              FROM labels l JOIN stats s USING (group_id)
              GROUP BY l.group_id, s.members, s.majority_members, s.distinct_truths
            ) TO '{_sql_path(group_path)}' (FORMAT PARQUET, COMPRESSION ZSTD)
            """
        )
    return target_path, group_path


def _metric_query(
    connection: duckdb.DuckDBPyConnection, target_path: Path, where: str = "true"
) -> dict[str, Any]:
    row = _records(
        connection.execute(
            f"""
            SELECT count(*)::BIGINT total,
              count(*) FILTER (WHERE submitted)::BIGINT submitted,
              count(*) FILTER (WHERE resolved)::BIGINT resolved,
              count(*) FILTER (WHERE correct)::BIGINT correct,
              count(*) FILTER (WHERE status='unresolved' OR predicted_entity_uri IS NULL)::BIGINT unresolved,
              count(*) FILTER (WHERE status='failed')::BIGINT failed
            FROM read_parquet('{_sql_path(target_path)}') WHERE {where}
            """
        )
    )[0]
    total, submitted, correct = row["total"], row["submitted"], row["correct"]
    precision = correct / submitted if submitted else 0.0
    recall = correct / total if total else 0.0
    row.update(
        precision=precision,
        recall=recall,
        f1=2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        accuracy=correct / total if total else 0.0,
        prediction_coverage=submitted / total if total else 0.0,
        resolved_rate=row["resolved"] / total if total else 0.0,
        unresolved_rate=row["unresolved"] / total if total else 0.0,
        failed_rate=row["failed"] / total if total else 0.0,
    )
    return row


def _slice_metrics(
    connection: duckdb.DuckDBPyConnection,
    target_path: Path,
    expression: str,
    alias: str,
    from_suffix: str = "",
) -> list[dict[str, Any]]:
    return _records(
        connection.execute(
            f"""
            SELECT {expression} AS {alias}, count(*)::BIGINT total,
              count(*) FILTER (WHERE submitted)::BIGINT submitted,
              count(*) FILTER (WHERE resolved)::BIGINT resolved,
              count(*) FILTER (WHERE correct)::BIGINT correct,
              count(*) FILTER (WHERE status='unresolved' OR predicted_entity_uri IS NULL)::BIGINT unresolved,
              count(*) FILTER (WHERE status='failed')::BIGINT failed,
              count(*) FILTER (WHERE submitted AND NOT correct)::BIGINT errors,
              avg(model_confidence) avg_confidence,
              count(*) FILTER (WHERE correct)::DOUBLE / count(*) AS accuracy,
              count(*) FILTER (WHERE correct)::DOUBLE / nullif(count(*) FILTER (WHERE submitted), 0) AS precision,
              count(*) FILTER (WHERE submitted)::DOUBLE / count(*) AS coverage
            FROM read_parquet('{_sql_path(target_path)}') {from_suffix}
            GROUP BY {alias} ORDER BY total DESC, {alias}
            """
        )
    )


def _compute_report(
    run: CorpusAnnotationRun, baseline: dict[str, Any], target_path: Path, group_path: Path
) -> dict[str, Any]:
    with duckdb.connect() as connection:
        overall = _metric_query(connection, target_path)
        nil = {
            "NIL": _metric_query(connection, target_path, "label_state='NIL'"),
            "non_NIL": _metric_query(connection, target_path, "label_state<>'NIL'"),
        }
        nil_errors = _records(
            connection.execute(f"""
          SELECT count(*) FILTER (WHERE label_state='NIL' AND predicted_entity_uri<>'NIL')::BIGINT false_non_nil,
                 count(*) FILTER (WHERE label_state<>'NIL' AND predicted_entity_uri='NIL')::BIGINT false_nil
          FROM read_parquet('{_sql_path(target_path)}')
        """)
        )[0]
        nil["error_counts"] = nil_errors
        challenges = _slice_metrics(
            connection,
            target_path,
            "challenge",
            "challenge",
            ", unnest(challenge_tags) AS challenge_tags_expanded(challenge)",
        )
        semantic = _slice_metrics(
            connection, target_path, "inferred_semantic_type", "semantic_type"
        )
        provenance = _slice_metrics(
            connection,
            target_path,
            "coalesce(annotation_source, 'missing') || ':' || coalesce(propagation_status, 'missing')",
            "provenance",
        )
        confidence = _records(
            connection.execute(f"""
          WITH binned AS (
            SELECT *, ntile(10) OVER (ORDER BY model_confidence NULLS FIRST, target_id) decile
            FROM read_parquet('{_sql_path(target_path)}')
          ) SELECT decile, count(*)::BIGINT total, min(model_confidence) min_confidence,
              max(model_confidence) max_confidence, avg(model_confidence) avg_confidence,
              count(*) FILTER (WHERE correct)::BIGINT correct,
              count(*) FILTER (WHERE correct)::DOUBLE/count(*) accuracy,
              avg(model_confidence) - count(*) FILTER (WHERE correct)::DOUBLE/count(*) calibration_gap,
              count(*) FILTER (WHERE NOT correct AND model_confidence >= .9)::BIGINT confidently_wrong
            FROM binned GROUP BY decile ORDER BY decile
        """)
        )
        group_summary = _records(
            connection.execute(f"""
          SELECT count(*)::BIGINT group_count, sum(members)::BIGINT grouped_targets,
            avg(purity) mean_group_purity,
            sum(purity*members)/sum(members) weighted_group_purity,
            count(*) FILTER (WHERE purity=1)::BIGINT pure_groups,
            count(*) FILTER (WHERE purity<1)::BIGINT impure_groups,
            sum(representative_correct)::DOUBLE/nullif(sum(representative_rows),0) representative_accuracy,
            sum(propagated_correct)::DOUBLE/nullif(sum(propagated_members),0) propagation_precision,
            sum(propagated_correct)::DOUBLE/nullif((SELECT count(*) FILTER (WHERE correct) FROM read_parquet('{_sql_path(target_path)}')),0) propagation_recall,
            sum(propagated_members)::DOUBLE/nullif((SELECT count(*) FROM read_parquet('{_sql_path(target_path)}')),0) propagation_coverage,
            sum(propagated_members)::BIGINT propagated_targets,
            sum(propagated_correct)::BIGINT propagated_correct
          FROM read_parquet('{_sql_path(group_path)}')
        """)
        )[0]
        repeated_errors = _records(
            connection.execute(f"""
          SELECT normalized_value, predicted_entity_label, predicted_entity_uri,
                 CASE WHEN label_state='NIL' THEN 'NIL' ELSE official_label END official_label,
                 count(*)::BIGINT occurrences, count(distinct table_id)::BIGINT table_count,
                 any_value(annotation_source) annotation_source,
                 any_value(propagation_status) propagation_status
          FROM read_parquet('{_sql_path(target_path)}')
          WHERE NOT correct OR correct IS NULL
          GROUP BY ALL HAVING count(*) > 1 ORDER BY occurrences DESC LIMIT 100
        """)
        )
        confidently_wrong = _records(
            connection.execute(f"""
          SELECT target_id, table_id, row_index, column_index, raw_value, column_name,
                 predicted_entity_label, predicted_entity_uri, official_label,
                 model_confidence, annotation_source, propagation_status, group_id, group_size
          FROM read_parquet('{_sql_path(target_path)}')
          WHERE NOT correct AND model_confidence >= .9
          ORDER BY model_confidence DESC, group_size DESC NULLS LAST LIMIT 100
        """)
        )
        ambiguous_groups = _records(
            connection.execute(f"""
          SELECT * FROM read_parquet('{_sql_path(group_path)}')
          WHERE distinct_truths > 1 OR unresolved_or_failed > 0
          ORDER BY errors DESC, members DESC LIMIT 100
        """)
        )
        propagation_counterexamples = _records(
            connection.execute(f"""
          SELECT * FROM read_parquet('{_sql_path(group_path)}')
          WHERE propagated_members > propagated_correct AND distinct_truths > 1
          ORDER BY (propagated_members-propagated_correct) DESC, members DESC LIMIT 100
        """)
        )
    return {
        "evaluation_version": EVALUATION_VERSION,
        "run_id": run.id,
        "evaluated_at": datetime.now(UTC).isoformat(),
        "baseline": {
            "version": baseline["baseline_version"],
            "frozen_at": baseline["frozen_at"],
            "manifest_path": str(
                (Path(run.prediction_path) / "evaluation/baseline-v1/manifest.json").resolve()
            ),
            "actual_cost": baseline["run"]["actual_cost"],
            "input_tokens": baseline["run"]["input_tokens"],
            "cached_input_tokens": baseline["run"]["cached_input_tokens"],
            "output_tokens": baseline["run"]["output_tokens"],
        },
        "ground_truth_policy": {
            "exposed_to_model": False,
            "used_for": "offline evaluation and simulated human oracle only",
            "excluded_from": ["predictions", "confidence", "grouping", "ranking", "propagation"],
        },
        "metric_definitions": {
            "accuracy": "exact correct labels divided by all official CEA targets",
            "precision": "exact correct labels divided by targets with a submitted entity or NIL",
            "recall": "exact correct labels divided by all official CEA targets",
            "unresolved_rate": "unresolved status or absent entity divided by all targets; failed rate is separate",
            "semantic_type": "GT-free coarse type inferred from column header/value shape; not an official Wikidata class",
            "group_purity": "share of members with the most common canonical official answer set, evaluation-only",
            "propagation_recall": "correct propagated predictions divided by all correct predictions",
        },
        "overall": overall,
        "nil_vs_non_nil": nil,
        "by_challenge": challenges,
        "by_semantic_type": semantic,
        "by_confidence_decile": confidence,
        "by_provenance": provenance,
        "group_metrics": group_summary,
        "error_analysis": {
            "repeated_patterns": repeated_errors,
            "confidently_wrong": confidently_wrong,
            "ambiguous_groups": ambiguous_groups,
            "propagation_counterexamples": propagation_counterexamples,
        },
    }


def _simulate(target_path: Path) -> dict[str, Any]:
    columns = (
        "target_id, coalesce(group_id, target_id), group_size, predicted_entity_uri, "
        "label_state, accepted_uris, official_label, model_confidence, impact_priority, correct"
    )
    with duckdb.connect() as connection:
        rows = connection.execute(
            f"SELECT {columns} FROM read_parquet('{_sql_path(target_path)}') ORDER BY target_id"
        ).fetchall()
    n = len(rows)
    target_ids = [row[0] for row in rows]
    groups = [row[1] for row in rows]
    group_size = [int(row[2] or 1) for row in rows]
    confidence = [float(row[7] or 0) for row in rows]
    impact_priority = [float(row[8] or 0) for row in rows]
    truth = ["NIL" if row[4] == "NIL" else (row[5][0] if row[5] else row[6]) for row in rows]
    accepted = [set(row[5] or []) if row[4] != "NIL" else {"NIL"} for row in rows]
    initial = [row[3] for row in rows]
    initial_correct = [bool(row[9]) for row in rows]
    members: dict[str, list[int]] = {}
    for index, group in enumerate(groups):
        members.setdefault(group, []).append(index)
    rng = random.Random(42)
    random_order = list(range(n))
    rng.shuffle(random_order)
    policies = {
        "random": random_order,
        "uncertainty_only": sorted(range(n), key=lambda i: (confidence[i], target_ids[i])),
        "largest_group_first": sorted(range(n), key=lambda i: (-group_size[i], target_ids[i])),
        "visrevamp_impact_aware": sorted(
            range(n), key=lambda i: (-impact_priority[i], target_ids[i])
        ),
    }
    initial_errors = n - sum(initial_correct)
    maximum = min(SIMULATION_MAX_CORRECTIONS, len(members))
    results: dict[str, Any] = {}
    for name, order in policies.items():
        labels = list(initial)
        correct = list(initial_correct)
        covered = [False] * n
        cursor = 0
        corrected = 0
        verified_cells = 0
        curve: list[dict[str, Any]] = []
        while corrected <= maximum:
            current_correct = sum(correct)
            remaining_errors = n - current_correct
            remaining_risk = sum(
                impact_priority[index]
                for index in range(n)
                if not covered[index] and not correct[index]
            )
            curve.append(
                {
                    "corrections": corrected,
                    "accuracy": current_correct / n,
                    "verified_coverage": sum(covered) / n,
                    "human_verified_cells": verified_cells,
                    "remaining_errors": remaining_errors,
                    "remaining_risk": remaining_risk,
                }
            )
            if corrected == maximum:
                break
            while cursor < n and covered[order[cursor]]:
                cursor += 1
            if cursor >= n:
                break
            selected = order[cursor]
            cursor += 1
            selected_truth = truth[selected]
            affected = members[groups[selected]]
            verified_cells += 1
            for index in affected:
                labels[index] = selected_truth
                correct[index] = selected_truth in accepted[index]
                covered[index] = True
            corrected += 1
        checkpoint_budgets = {0, 1, 5, 10, 25, 50, 100, 250, 500, 1000, 2000, maximum}
        checkpoints = [point for point in curve if point["corrections"] in checkpoint_budgets]
        auc_accuracy = sum(point["accuracy"] for point in curve) / len(curve)
        results[name] = {
            "curve": curve,
            "checkpoints": checkpoints,
            "auc_accuracy": auc_accuracy,
            "final": curve[-1],
        }
    winner = max(results, key=lambda policy: results[policy]["auc_accuracy"])
    return {
        "simulation_version": "preview-propagation-oracle-v1",
        "random_seed": 42,
        "maximum_corrections": maximum,
        "initial_targets": n,
        "initial_errors": initial_errors,
        "correction_unit": "one selected cell; preview propagation updates every member of its annotation group",
        "verified_coverage_definition": "targets directly verified or touched by an approved group propagation",
        "oracle_isolation": "Official labels choose only the simulated human response after ranking; rankings never read labels.",
        "policies": results,
        "winner_by_accuracy_auc": winner,
    }


def evaluate_offline(db: Session, run_id: str) -> dict[str, Any]:
    """Freeze and evaluate the completed run. This function performs no provider calls."""
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    dataset = db.get(Dataset, run.dataset_id)
    if not dataset:
        raise ValueError("Dataset not found")
    baseline = freeze_baseline(db, run_id)
    target_path, group_path = _build_scored_targets(run, dataset, baseline)
    report = _compute_report(run, baseline, target_path, group_path)
    simulation = _simulate(target_path)
    report["simulated_verification"] = {
        "simulation_version": simulation["simulation_version"],
        "maximum_corrections": simulation["maximum_corrections"],
        "initial_errors": simulation["initial_errors"],
        "winner_by_accuracy_auc": simulation["winner_by_accuracy_auc"],
        "policies": {
            name: {
                "checkpoints": value["checkpoints"],
                "auc_accuracy": value["auc_accuracy"],
                "final": value["final"],
            }
            for name, value in simulation["policies"].items()
        },
    }
    output_root = Path(run.prediction_path) / "evaluation" / "offline-v1"
    _write_json(output_root / "simulation.json", simulation)
    _write_json(output_root / "report.json", report)
    return report
