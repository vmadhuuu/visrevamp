from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

from app.db.models import CorpusAnnotationRun, Dataset
from app.visualization.projection import compute_rows_projection


def corpus_run_dict(run: CorpusAnnotationRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "dataset_id": run.dataset_id,
        "task_type": run.task_type,
        "provider": run.provider,
        "requested_model": run.requested_model,
        "returned_model_identifier": run.returned_model_identifier,
        "prompt_version": run.prompt_version,
        "reasoning_effort": run.reasoning_effort,
        "status": run.status,
        "total_targets": run.total_targets,
        "grouped_targets": run.grouped_targets,
        "total_requests": run.total_requests,
        "completed_targets": run.completed_targets,
        "failed_targets": run.failed_targets,
        "completed_requests": run.completed_requests,
        "failed_requests": run.failed_requests,
        "input_tokens": run.input_tokens,
        "cached_input_tokens": run.cached_input_tokens,
        "output_tokens": run.output_tokens,
        "actual_cost": run.actual_cost,
        "next_shard_index": run.next_shard_index,
        "configuration": run.configuration_snapshot,
        "created_at": run.created_at.isoformat(),
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "error_summary": run.error_summary,
    }


def _records(cursor: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


class CorpusStore:
    def __init__(self, dataset: Dataset):
        self.dataset = dataset
        self.metadata = dataset.metadata_json
        database_path = Path(self.metadata.get("duckdb_path", ""))
        if self.metadata.get("status") != "ready" or not database_path.exists():
            raise ValueError("Corpus ingestion is not complete")
        self.database_path = database_path

    def connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.database_path), read_only=True)

    def overview(self, run: CorpusAnnotationRun | None = None) -> dict[str, Any]:
        with self.connect() as connection:
            totals = _records(
                connection.execute(
                    """
                    SELECT count(*)::BIGINT AS table_count,
                           coalesce(sum(row_count), 0)::BIGINT AS row_count,
                           coalesce(sum(column_count), 0)::BIGINT AS column_count,
                           coalesce(sum(cea_target_count), 0)::BIGINT AS cea_target_count,
                           coalesce(sum(cta_target_count), 0)::BIGINT AS cta_target_count
                    FROM table_index
                    """
                )
            )[0]
            challenges = _records(
                connection.execute(
                    """
                    SELECT challenge, count(*)::BIGINT AS table_count
                    FROM table_index, unnest(challenge_tags) AS tags(challenge)
                    GROUP BY challenge ORDER BY table_count DESC, challenge
                    """
                )
            )
            annotation_counts = {
                "annotated_targets": 0,
                "resolved_targets": 0,
                "unique_predictions": 0,
                "propagated_predictions": 0,
                "unresolved_targets": 0,
                "candidate_ranker_targets": 0,
                "sol_targets": 0,
                "luna_targets": 0,
                "llm_targets": 0,
            }
            if run:
                prediction_paths = sorted(
                    (Path(run.prediction_path) / "predictions").glob("part-*.parquet")
                )
                if prediction_paths:
                    path_list = ",".join(
                        f"'{str(path.resolve()).replace(chr(39), chr(39) * 2)}'"
                        for path in prediction_paths
                    )
                    annotation_counts = _records(
                        connection.execute(
                            f"""
                            WITH latest AS (
                                SELECT * EXCLUDE (rn) FROM (
                                    SELECT *, row_number() OVER (
                                        PARTITION BY target_id ORDER BY predicted_at DESC,
                                        CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC
                                    ) rn
                                    FROM read_parquet([{path_list}], union_by_name=true)
                                ) WHERE rn = 1
                            )
                            SELECT count(*)::BIGINT AS annotated_targets,
                                   count(*) FILTER (WHERE status = 'predicted')::BIGINT AS resolved_targets,
                                   count(DISTINCT predicted_entity_uri)::BIGINT AS unique_predictions,
                                   count(*) FILTER (WHERE propagation_status LIKE 'propagated%')::BIGINT AS propagated_predictions,
                                   count(*) FILTER (WHERE status = 'unresolved')::BIGINT AS unresolved_targets,
                                   count(*) FILTER (WHERE annotation_source LIKE 'candidate_ranker%')::BIGINT AS candidate_ranker_targets,
                                   count(*) FILTER (WHERE annotation_source = 'sol')::BIGINT AS sol_targets,
                                   count(*) FILTER (WHERE annotation_source = 'luna')::BIGINT AS luna_targets,
                                   count(*) FILTER (WHERE annotation_source IN ('sol', 'luna'))::BIGINT AS llm_targets
                            FROM latest
                            """
                        )
                    )[0]
        benchmark_metadata = self.metadata.get("official_benchmark") or {}
        benchmark = None
        if benchmark_metadata:
            benchmark = {
                key: benchmark_metadata.get(key)
                for key in (
                    "version",
                    "source_url",
                    "archive_sha256",
                    "table_file_count",
                    "target_table_count",
                    "target_count",
                    "ground_truth_count",
                    "ground_truth_visible_to_model",
                )
            }
            grouping_path = (
                Path(self.metadata["root"])
                / "benchmark"
                / str(benchmark_metadata.get("version"))
                / "grouping-stats.json"
            )
            if grouping_path.exists():
                grouping = json.loads(grouping_path.read_text(encoding="utf-8"))
                benchmark["group_count"] = grouping["group_count"]
                benchmark["compression_ratio"] = grouping["compression_ratio"]
            if run:
                evaluation_path = (
                    Path(run.prediction_path) / "evaluation" / "official-benchmark.json"
                )
                if evaluation_path.exists():
                    benchmark["evaluation"] = json.loads(
                        evaluation_path.read_text(encoding="utf-8")
                    )
                offline_path = (
                    Path(run.prediction_path) / "evaluation" / "offline-v1" / "report.json"
                )
                if offline_path.exists():
                    benchmark["offline_evaluation"] = json.loads(
                        offline_path.read_text(encoding="utf-8")
                    )
            grasp_root = Path(self.metadata["root"]) / "external_baselines" / "adfr_grasp_published"
            grasp_manifest = grasp_root / "manifest.json"
            grasp_report = grasp_root / "evaluation" / "overview.json"
            if not grasp_report.exists():
                grasp_report = grasp_root / "evaluation" / "report.json"
            if grasp_manifest.exists() and grasp_report.exists():
                benchmark.setdefault("external_baselines", {})["adfr_grasp_published"] = {
                    "manifest": json.loads(grasp_manifest.read_text(encoding="utf-8")),
                    "evaluation": json.loads(grasp_report.read_text(encoding="utf-8")),
                }
        return {
            "dataset_id": self.dataset.id,
            "name": self.dataset.name,
            "version": self.dataset.version,
            "ingestion_status": self.metadata.get("status"),
            **totals,
            "challenge_distribution": challenges,
            "annotation_counts": annotation_counts,
            "official_benchmark": benchmark,
            "annotation_run": corpus_run_dict(run) if run else None,
        }

    def evaluation_drilldown(
        self,
        run: CorpusAnnotationRun,
        *,
        offset: int,
        limit: int,
        dimension: str | None,
        value: str | None,
        group_id: str | None,
        table_id: str | None,
        column_index: int | None,
        outcome: str | None,
        source: str = "luna_ranker",
    ) -> dict[str, Any]:
        """Page through evaluation-only records without exposing them as predictions."""
        is_grasp = source in {"adfr_grasp_published", "disagreement"}
        target_path = (
            Path(self.metadata["root"])
            / "external_baselines/adfr_grasp_published/evaluation/targets.parquet"
            if is_grasp
            else Path(run.prediction_path) / "evaluation" / "offline-v1" / "targets.parquet"
        )
        if not target_path.exists():
            raise ValueError("Offline evaluation has not been generated for this run")
        conditions: list[str] = []
        parameters: list[Any] = []
        dimensions = {
            "challenge": "list_contains(challenge_tags, ?)",
            "semantic_type": "inferred_semantic_type = ?",
            "provenance": (
                "coalesce(annotation_source, 'missing') || ':' || "
                "coalesce(propagation_status, 'missing') = ?"
            ),
        }
        if not is_grasp:
            dimensions.update(
                {
                    "confidence_decile": "confidence_decile = ?",
                }
            )
        if dimension or value:
            if not dimension or value is None or dimension not in dimensions:
                raise ValueError("Unsupported evaluation drill-down dimension")
            conditions.append(dimensions[dimension])
            parameters.append(int(value) if dimension == "confidence_decile" else value)
        if source == "disagreement":
            conditions.append("system_disagreement")
        if group_id:
            conditions.append("group_id = ?")
            parameters.append(group_id)
        if table_id:
            conditions.append("table_id = ?")
            parameters.append(table_id)
        if column_index is not None:
            conditions.append("column_index = ?")
            parameters.append(column_index)
        if outcome == "correct":
            conditions.append("correct")
        elif outcome == "disagreement":
            conditions.append("NOT coalesce(correct, false)")
        elif outcome == "unresolved":
            conditions.append("status = 'unresolved' OR predicted_entity_uri IS NULL")
        elif outcome == "failed":
            conditions.append("status = 'failed'")
        elif outcome not in {None, "all"}:
            raise ValueError("Unsupported evaluation outcome")
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        escaped = _sql_path(target_path)
        # Confidence bins are computed globally before filtering so deciles remain stable.
        evaluated_source = f"""
            WITH evaluated AS (
              SELECT *,
                inferred_semantic_type AS inferred_semantic_type_display,
                {"NULL::INTEGER" if is_grasp else "ntile(10) OVER (ORDER BY model_confidence NULLS FIRST, target_id)"}
                  AS confidence_decile
              FROM read_parquet('{escaped}')
            )
        """
        with self.connect() as connection:
            total = connection.execute(
                f"{evaluated_source} SELECT count(*) FROM evaluated {where}", parameters
            ).fetchone()[0]
            items = _records(
                connection.execute(
                    f"""
                    {evaluated_source}
                    SELECT target_id, table_id, row_index, column_index, column_name,
                           raw_value, status, predicted_entity_uri, predicted_entity_label,
                           official_label, label_state, correct, model_confidence,
                           confidence_decile, annotation_source, propagation_status,
                           group_id, group_size, is_representative, requires_review,
                           inferred_semantic_type_display AS inferred_semantic_type,
                           challenge_tags,
                           {"luna_predicted_entity_uri, luna_predicted_entity_label, luna_correct, system_disagreement, safe_to_propagate, safe_member_count, excluded_member_count, safety_reasons" if is_grasp else "NULL::VARCHAR AS luna_predicted_entity_uri, NULL::VARCHAR AS luna_predicted_entity_label, NULL::BOOLEAN AS luna_correct, NULL::BOOLEAN AS system_disagreement, NULL::BOOLEAN AS safe_to_propagate, NULL::BIGINT AS safe_member_count, NULL::BIGINT AS excluded_member_count, NULL::VARCHAR AS safety_reasons"}
                    FROM evaluated {where}
                    ORDER BY NOT coalesce(correct, false) DESC, model_confidence DESC NULLS LAST,
                             table_id, row_index, column_index
                    LIMIT ? OFFSET ?
                    """,
                    [*parameters, limit, offset],
                )
            )
        return {"items": items, "total": total, "offset": offset, "limit": limit}

    def list_tables(
        self,
        *,
        offset: int,
        limit: int,
        search: str | None,
        challenge: str | None,
        annotation_status: str | None,
        scope: str | None,
        run: CorpusAnnotationRun | None,
    ) -> dict[str, Any]:
        conditions: list[str] = []
        parameters: list[Any] = []
        if search:
            conditions.append("(lower(t.table_id) LIKE ? OR lower(t.display_name) LIKE ?)")
            term = f"%{search.casefold()}%"
            parameters.extend([term, term])
        if challenge:
            conditions.append("list_contains(t.challenge_tags, ?)")
            parameters.append(challenge)
        if scope == "official_benchmark":
            benchmark = self.metadata.get("official_benchmark") or {}
            benchmark_path = (
                Path(self.metadata["root"])
                / "benchmark"
                / str(benchmark.get("version"))
                / "tables.parquet"
            )
            if not benchmark_path.exists():
                raise ValueError("Official benchmark index is not ready")
            escaped_benchmark = str(benchmark_path.resolve()).replace("'", "''")
            conditions.append(
                f"t.table_id IN (SELECT table_id FROM read_parquet('{escaped_benchmark}'))"
            )

        prediction_glob: Path | None = None
        if run:
            candidate = Path(run.prediction_path) / "predictions" / "part-*.parquet"
            if list(candidate.parent.glob("part-*.parquet")):
                prediction_glob = candidate

        join = ""
        status_expression = "'pending'"
        prediction_select = (
            "0::BIGINT AS predicted_count, 0::BIGINT AS failed_count, 0::BIGINT AS unresolved_count"
        )
        if prediction_glob:
            escaped = str(prediction_glob.resolve()).replace("'", "''")
            join = f"""
                LEFT JOIN (
                    WITH latest AS (
                        SELECT * EXCLUDE (rn) FROM (
                            SELECT *, row_number() OVER (
                                PARTITION BY target_id ORDER BY predicted_at DESC,
                                CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC
                            ) rn
                            FROM read_parquet('{escaped}', union_by_name=true)
                        ) WHERE rn = 1
                    )
                    SELECT table_id,
                           count(*) FILTER (WHERE status = 'predicted')::BIGINT AS predicted_count,
                           count(*) FILTER (WHERE status = 'failed')::BIGINT AS failed_count,
                           count(*) FILTER (WHERE status = 'unresolved')::BIGINT AS unresolved_count
                    FROM latest GROUP BY table_id
                ) p USING (table_id)
            """
            status_expression = """
                CASE
                    WHEN coalesce(p.failed_count, 0) > 0 THEN 'failed'
                    WHEN coalesce(p.unresolved_count, 0) > 0 THEN 'needs_review'
                    WHEN coalesce(p.predicted_count, 0) >= t.cea_target_count THEN 'predicted'
                    WHEN coalesce(p.predicted_count, 0) > 0 THEN 'in_progress'
                    ELSE 'pending'
                END
            """
            prediction_select = (
                "coalesce(p.predicted_count, 0)::BIGINT AS predicted_count, "
                "coalesce(p.failed_count, 0)::BIGINT AS failed_count, "
                "coalesce(p.unresolved_count, 0)::BIGINT AS unresolved_count"
            )
        if annotation_status:
            conditions.append(f"({status_expression}) = ?")
            parameters.append(annotation_status)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        with self.connect() as connection:
            count = connection.execute(
                f"SELECT count(*) FROM table_index t {join} {where}", parameters
            ).fetchone()[0]
            records = _records(
                connection.execute(
                    f"""
                    SELECT t.table_id, t.display_name, t.caption, t.row_count,
                           t.column_count, t.cea_target_count, t.cta_target_count,
                           t.challenge_tags,
                           {prediction_select},
                           {status_expression} AS annotation_status
                    FROM table_index t
                    {join}
                    {where}
                    ORDER BY t.table_id
                    LIMIT ? OFFSET ?
                    """,
                    [*parameters, limit, offset],
                )
            )
        return {"items": records, "total": count, "offset": offset, "limit": limit}

    def table(self, table_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            tables = _records(
                connection.execute("SELECT * FROM table_index WHERE table_id = ?", [table_id])
            )
            if not tables:
                return None
            columns = _records(
                connection.execute(
                    """
                    WITH cea AS (
                        SELECT DISTINCT column_index FROM cea_targets WHERE table_id = ?
                    ), cta AS (
                        SELECT DISTINCT column_index FROM cta_targets WHERE table_id = ?
                    )
                    SELECT c.*, cea.column_index IS NOT NULL AS is_cea_target,
                           cta.column_index IS NOT NULL AS is_cta_target
                    FROM columns c
                    LEFT JOIN cea USING (column_index)
                    LEFT JOIN cta USING (column_index)
                    WHERE c.table_id = ? ORDER BY c.column_index
                    """,
                    [table_id, table_id, table_id],
                )
            )
        table = tables[0]
        table["challenge_metadata"] = json.loads(table["challenge_metadata"])
        table["columns"] = columns
        return table

    def rows(self, table_id: str, *, offset: int, limit: int) -> dict[str, Any]:
        with self.connect() as connection:
            total_row = connection.execute(
                "SELECT row_count FROM table_index WHERE table_id = ?", [table_id]
            ).fetchone()
            if not total_row:
                raise ValueError("Table not found")
            records = _records(
                connection.execute(
                    """
                    SELECT row_id, row_index, values FROM rows
                    WHERE table_id = ? ORDER BY row_index LIMIT ? OFFSET ?
                    """,
                    [table_id, limit, offset],
                )
            )
        return {"items": records, "total": total_row[0], "offset": offset, "limit": limit}

    def projection(self, table_id: str, *, max_rows: int) -> dict[str, Any]:
        """Build a bounded local row-context projection without materializing the corpus."""
        table = self.table(table_id)
        if not table:
            raise ValueError("Table not found")
        source_count = int(table["row_count"])
        with self.connect() as connection:
            records = _records(
                connection.execute(
                    """
                    SELECT row_id AS __row_id, values
                    FROM rows WHERE table_id = ?
                    ORDER BY CASE WHEN row_index < 250 THEN 0 ELSE 1 END,
                             CASE WHEN row_index < 250 THEN row_index ELSE hash(row_id) END
                    LIMIT ?
                    """,
                    [table_id, max_rows],
                )
            )
        columns = tuple(
            (column["source_name"], column["display_name"], column["primitive_type"])
            for column in table["columns"]
        )
        rows = []
        for record in records:
            values = record.pop("values")
            rows.append(
                {
                    "__row_id": record["__row_id"],
                    **{
                        column[0]: values[index] if index < len(values) else ""
                        for index, column in enumerate(columns)
                    },
                }
            )
        return compute_rows_projection(
            rows,
            columns,
            max_rows=max_rows,
            source_row_count=source_count,
        )

    def predictions(
        self,
        table_id: str,
        run: CorpusAnnotationRun | None,
        source: str = "luna_ranker",
    ) -> list[dict[str, Any]]:
        if not run:
            return []
        if source in {"adfr_grasp_published", "disagreement"}:
            grasp_path = (
                Path(self.metadata["root"])
                / "external_baselines"
                / "adfr_grasp_published"
                / "predictions.parquet"
            )
            if not grasp_path.exists():
                return []
            escaped_grasp = _sql_path(grasp_path)
            if source == "adfr_grasp_published":
                with self.connect() as connection:
                    return _records(
                        connection.execute(
                            f"""
                            SELECT *, 'adfr_grasp_published' AS baseline_source
                            FROM read_parquet('{escaped_grasp}')
                            WHERE table_id=? ORDER BY row_index,column_index,target_id
                            """,
                            [table_id],
                        )
                    )
        prediction_dir = Path(run.prediction_path) / "predictions"
        if not list(prediction_dir.glob("part-*.parquet")):
            return []
        glob = str((prediction_dir / "part-*.parquet").resolve()).replace("'", "''")
        with self.connect() as connection:
            if source == "disagreement":
                escaped_grasp = _sql_path(
                    Path(self.metadata["root"])
                    / "external_baselines"
                    / "adfr_grasp_published"
                    / "predictions.parquet"
                )
                return _records(
                    connection.execute(
                        f"""
                        WITH latest AS (
                            SELECT * EXCLUDE (rn) FROM (
                                SELECT *, row_number() OVER (
                                    PARTITION BY target_id ORDER BY predicted_at DESC,
                                    CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC
                                ) rn
                                FROM read_parquet('{glob}', union_by_name=true)
                            ) WHERE rn = 1
                        )
                        SELECT p.* REPLACE (
                            coalesce(list_extract(r.values,p.column_index+1),p.raw_value,'') AS raw_value
                        ), 'disagreement' AS baseline_source,
                            g.predicted_entity_uri AS comparison_entity_uri,
                            g.predicted_entity_label AS comparison_entity_label,
                            g.model_identifier AS comparison_model_identifier,
                            g.group_id AS comparison_group_id,
                            g.group_size AS comparison_group_size,
                            g.safe_to_propagate AS comparison_safe_to_propagate,
                            g.safe_member_count AS comparison_safe_member_count,
                            g.excluded_member_count AS comparison_excluded_member_count,
                            g.safety_reasons AS comparison_safety_reasons,
                            p.predicted_entity_uri IS DISTINCT FROM g.predicted_entity_uri AS annotator_disagreement
                        FROM latest p JOIN read_parquet('{escaped_grasp}') g USING(target_id)
                        LEFT JOIN rows r ON r.table_id=p.table_id AND r.row_index=p.row_index
                        WHERE p.table_id=? ORDER BY p.row_index,p.column_index,p.target_id
                        """,
                        [table_id],
                    )
                )
            return _records(
                connection.execute(
                    f"""
                    WITH latest AS (
                        SELECT * EXCLUDE (rn) FROM (
                            SELECT *, row_number() OVER (
                                PARTITION BY target_id ORDER BY predicted_at DESC,
                                CASE annotation_source WHEN 'luna' THEN 2 ELSE 1 END DESC
                            ) rn
                            FROM read_parquet('{glob}', union_by_name=true)
                        ) WHERE rn = 1
                    )
                    SELECT p.* REPLACE (
                        coalesce(list_extract(r.values, p.column_index + 1), p.raw_value, '') AS raw_value
                    ), 'luna_ranker' AS baseline_source
                    FROM latest p
                    LEFT JOIN rows r ON r.table_id = p.table_id AND r.row_index = p.row_index
                    WHERE p.table_id = ? ORDER BY p.row_index, p.column_index, p.target_id
                    """,
                    [table_id],
                )
            )

    def correction_impact(
        self,
        run: CorpusAnnotationRun,
        *,
        target_id: str,
        requested_group_id: str | None,
        propagate: bool,
        baseline_source: str = "luna_ranker",
    ) -> dict[str, Any]:
        if baseline_source == "adfr_grasp_published":
            source_path = (
                Path(self.metadata["root"])
                / "external_baselines/adfr_grasp_published/predictions.parquet"
            )
            if not source_path.exists():
                raise ValueError("Published GRASP predictions are unavailable")
            glob = _sql_path(source_path)
        else:
            prediction_dir = Path(run.prediction_path) / "predictions"
            if not list(prediction_dir.glob("part-*.parquet")):
                raise ValueError("No persisted prediction exists for this correction")
            glob = str((prediction_dir / "part-*.parquet").resolve()).replace("'", "''")
        with self.connect() as connection:
            selected = connection.execute(
                f"""
                SELECT group_id, group_size FROM read_parquet('{glob}', union_by_name=true)
                WHERE target_id = ? ORDER BY predicted_at DESC LIMIT 1
                """,
                [target_id],
            ).fetchone()
            if not selected:
                raise ValueError("Prediction target was not found in the active run")
            group_id = selected[0]
            if requested_group_id and requested_group_id != group_id:
                raise ValueError("Prediction group changed; refresh before previewing")
            if not propagate or not group_id:
                return {
                    "scope": "selected_target",
                    "group_id": group_id,
                    "targets": 1,
                    "tables": 1,
                    "propagated": 0,
                    "sample_targets": [target_id],
                }
            impact = connection.execute(
                f"""
                SELECT count(DISTINCT target_id)::BIGINT,
                       count(DISTINCT table_id)::BIGINT
                FROM read_parquet('{glob}', union_by_name=true)
                WHERE group_id = ?
                """,
                [group_id],
            ).fetchone()
            samples = connection.execute(
                f"""
                SELECT DISTINCT target_id FROM read_parquet('{glob}', union_by_name=true)
                WHERE group_id = ? ORDER BY target_id LIMIT 20
                """,
                [group_id],
            ).fetchall()
        targets = int(impact[0])
        return {
            "scope": "annotation_group",
            "group_id": group_id,
            "targets": targets,
            "tables": int(impact[1]),
            "propagated": max(0, targets - 1),
            "sample_targets": [item[0] for item in samples],
        }
