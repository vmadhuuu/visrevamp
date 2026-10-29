from __future__ import annotations

import difflib
import hashlib
import json
import math
import os
import re
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from sqlalchemy.orm import Session

from app.annotations.grouping import normalize_surface
from app.annotations.kg import CombinedKGCandidateSearch, WikidataCandidateProvider
from app.annotations.mammotab import (
    _batch_body,
    _cost,
    _prompt_text,
)
from app.core.config import get_settings
from app.datasets.corpus_store import corpus_run_dict
from app.db.models import CorpusAnnotationRun, Dataset

GROUPING_VERSION = "mammotab_context_v2"
RANKER_PROMPT_VERSION = "mammotab_wikidata_ranker_v1"

GROUP_SCHEMA = pa.schema(
    [
        ("group_id", pa.string()),
        ("normalized_value", pa.string()),
        ("normalized_header", pa.string()),
        ("caption", pa.string()),
        ("schema_context", pa.string()),
        ("context_signature", pa.string()),
        ("representative_target_id", pa.string()),
        ("representative_table_id", pa.string()),
        ("representative_row_index", pa.int64()),
        ("representative_column_index", pa.int32()),
        ("group_size", pa.int64()),
    ]
)

MEMBERSHIP_SCHEMA = pa.schema(
    [
        ("table_id", pa.string()),
        ("row_index", pa.int64()),
        ("column_index", pa.int32()),
        ("group_id", pa.string()),
    ]
)

DECISION_SCHEMA = pa.schema(
    [
        ("group_id", pa.string()),
        ("status", pa.string()),
        ("predicted_entity_uri", pa.string()),
        ("predicted_entity_label", pa.string()),
        ("kg_source", pa.string()),
        ("confidence", pa.float64()),
        ("uncertainty", pa.string()),
        ("annotation_source", pa.string()),
        ("candidate_list", pa.string()),
        ("alternatives", pa.string()),
        ("explanation", pa.string()),
        ("evidence", pa.string()),
        ("conflicting_evidence", pa.string()),
        ("requires_review", pa.bool_()),
        ("representative_target_id", pa.string()),
        ("group_size", pa.int64()),
        ("model_identifier", pa.string()),
        ("prompt_version", pa.string()),
        ("prompt_hash", pa.string()),
        ("decision_cache_key", pa.string()),
        ("embedding_model", pa.string()),
        ("embedding_tokens", pa.int64()),
        ("embedding_cost", pa.float64()),
        ("input_tokens", pa.int64()),
        ("cached_input_tokens", pa.int64()),
        ("output_tokens", pa.int64()),
        ("cost", pa.float64()),
        ("response_id", pa.string()),
        ("predicted_at", pa.timestamp("us", tz="UTC")),
        ("verification_status", pa.string()),
        ("error", pa.string()),
    ]
)


def _now() -> datetime:
    return datetime.now(UTC)


def _json_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
    os.replace(temporary, path)


def _sql_path(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def _hybrid_root(run: CorpusAnnotationRun) -> Path:
    root = Path(run.prediction_path) / "hybrid"
    for child in ("candidates", "decisions", "embeddings", "calibration"):
        (root / child).mkdir(parents=True, exist_ok=True)
    return root


def _group_sql(select_clause: str) -> str:
    normalized_value = "regexp_replace(lower(trim(coalesce(list_extract(r.values, t.column_index + 1), ''))), '\\s+', ' ', 'g')"
    normalized_header = (
        "regexp_replace(lower(trim(coalesce(c.display_name, ''))), '\\s+', ' ', 'g')"
    )
    return f"""
        WITH table_context AS (
            SELECT c.table_id,
                   regexp_replace(lower(trim(coalesce(ti.caption, ''))), '\\s+', ' ', 'g') AS caption,
                   string_agg(
                       regexp_replace(lower(trim(coalesce(c.display_name, ''))), '\\s+', ' ', 'g'),
                       ' | ' ORDER BY c.column_index
                   ) AS schema_context
            FROM columns c JOIN table_index ti USING (table_id)
            GROUP BY c.table_id, ti.caption
        ), prepared AS (
            SELECT t.target_id, t.table_id, t.row_index, t.column_index,
                   {normalized_value} AS normalized_value,
                   {normalized_header} AS normalized_header,
                   tc.caption, tc.schema_context
            FROM cea_targets t
            JOIN rows r ON r.table_id = t.table_id AND r.row_index = t.row_index
            JOIN columns c ON c.table_id = t.table_id AND c.column_index = t.column_index
            JOIN table_context tc ON tc.table_id = t.table_id
        ), keyed AS (
            SELECT *, concat_ws(chr(31), normalized_value, normalized_header, caption, schema_context) AS grouping_payload
            FROM prepared
        ), base AS (
            SELECT * EXCLUDE (grouping_payload),
                   printf('%016x%016x',
                       hash(grouping_payload), hash(grouping_payload || chr(30) || 'mammotab_context_v2')
                   ) AS group_id,
                   printf('%016x%016x',
                       hash(concat_ws(chr(31), caption, schema_context)),
                       hash(concat_ws(chr(31), caption, schema_context) || chr(30) || 'context_v2')
                   ) AS context_signature
            FROM keyed
        )
        {select_clause}
    """


def build_group_index(db: Session, run_id: str) -> dict[str, Any]:
    """Materialize stable exact-context groups and target membership as Parquet."""
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    dataset = db.get(Dataset, run.dataset_id)
    if not dataset or dataset.metadata_json.get("status") != "ready":
        raise ValueError("The full MammoTab corpus must be ready before grouping")
    root = _hybrid_root(run)
    groups_path = root / "groups.parquet"
    memberships_path = root / "memberships.parquet"
    representatives_path = root / "group-representatives.parquet"
    stats_path = root / "grouping-stats.json"
    if groups_path.exists() and memberships_path.exists() and stats_path.exists():
        return json.loads(stats_path.read_text(encoding="utf-8")) | {"resumed": True}

    started = time.monotonic()
    connection = duckdb.connect(dataset.metadata_json["duckdb_path"], read_only=True)
    connection.execute("PRAGMA threads=4")
    connection.execute("SET preserve_insertion_order=false")
    try:
        if not memberships_path.exists():
            temporary = memberships_path.with_suffix(".parquet.tmp")
            membership_query = _group_sql(
                """
                SELECT table_id::VARCHAR AS table_id,
                       row_index::BIGINT AS row_index, column_index::INTEGER AS column_index,
                       group_id::VARCHAR AS group_id
                FROM base
                """
            )
            connection.execute(
                f"COPY ({membership_query}) TO '{_sql_path(temporary)}' "
                "(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 500000)"
            )
            os.replace(temporary, memberships_path)
        if not groups_path.exists():
            if not representatives_path.exists():
                temporary_representatives = representatives_path.with_suffix(".parquet.tmp")
                connection.execute("PRAGMA threads=2")
                connection.execute(
                    f"""
                    COPY (
                        SELECT group_id,
                               arg_min(table_id, concat_ws(chr(31), table_id, row_index, column_index))::VARCHAR AS representative_table_id,
                               arg_min(row_index, concat_ws(chr(31), table_id, row_index, column_index))::BIGINT AS representative_row_index,
                               arg_min(column_index, concat_ws(chr(31), table_id, row_index, column_index))::INTEGER AS representative_column_index,
                               count(*)::BIGINT AS group_size
                        FROM read_parquet('{_sql_path(memberships_path)}') GROUP BY group_id
                    ) TO '{_sql_path(temporary_representatives)}'
                    (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 250000)
                    """
                )
                os.replace(temporary_representatives, representatives_path)
            temporary = groups_path.with_suffix(".parquet.tmp")
            group_query = f"""
                WITH table_context AS (
                    SELECT c.table_id,
                           regexp_replace(lower(trim(coalesce(ti.caption, ''))), '\\s+', ' ', 'g') AS caption,
                           string_agg(
                               regexp_replace(lower(trim(coalesce(c.display_name, ''))), '\\s+', ' ', 'g'),
                               ' | ' ORDER BY c.column_index
                           ) AS schema_context
                    FROM columns c JOIN table_index ti USING (table_id)
                    GROUP BY c.table_id, ti.caption
                )
                SELECT rep.group_id,
                       regexp_replace(lower(trim(coalesce(list_extract(r.values, rep.representative_column_index + 1), ''))), '\\s+', ' ', 'g') AS normalized_value,
                       regexp_replace(lower(trim(coalesce(c.display_name, ''))), '\\s+', ' ', 'g') AS normalized_header,
                       tc.caption, tc.schema_context,
                       sha256(concat_ws(chr(31), tc.caption, tc.schema_context)) AS context_signature,
                       'm25-' || substr(sha1(
                           concat_ws(':', 'CEA', rep.representative_table_id,
                                     rep.representative_row_index, rep.representative_column_index)
                       ), 1, 24) AS representative_target_id,
                       rep.representative_table_id,
                       rep.representative_row_index, rep.representative_column_index,
                       rep.group_size
                FROM read_parquet('{_sql_path(representatives_path)}') rep
                JOIN rows r ON r.table_id = rep.representative_table_id
                           AND r.row_index = rep.representative_row_index
                JOIN columns c ON c.table_id = rep.representative_table_id
                              AND c.column_index = rep.representative_column_index
                JOIN table_context tc ON tc.table_id = rep.representative_table_id
            """
            connection.execute(
                f"COPY ({group_query}) TO '{_sql_path(temporary)}' "
                "(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 250000)"
            )
            os.replace(temporary, groups_path)
        stats = connection.execute(
            f"""
            SELECT count(*)::BIGINT AS group_count,
                   sum(group_size)::BIGINT AS target_count,
                   sum(CASE WHEN group_size > 1 THEN group_size ELSE 0 END)::BIGINT AS propagated_target_count,
                   sum(CASE WHEN group_size = 1 THEN 1 ELSE 0 END)::BIGINT AS singleton_target_count,
                   max(group_size)::BIGINT AS largest_group,
                   avg(group_size)::DOUBLE AS average_group_size
            FROM read_parquet('{_sql_path(groups_path)}')
            """
        ).fetchone()
    finally:
        connection.close()
    result = {
        "run_id": run.id,
        "grouping_version": GROUPING_VERSION,
        "groups_path": str(groups_path),
        "memberships_path": str(memberships_path),
        "group_count": int(stats[0]),
        "target_count": int(stats[1]),
        "propagated_target_count": int(stats[2]),
        "singleton_target_count": int(stats[3]),
        "largest_group": int(stats[4]),
        "average_group_size": float(stats[5]),
        "runtime_seconds": round(time.monotonic() - started, 2),
        "reference_annotations_used": False,
        "resumed": False,
    }
    _json_write(stats_path, result)
    run.grouped_targets = result["group_count"]
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "hybrid_strategy": True,
        "grouping_version": GROUPING_VERSION,
        "grouping": result,
        "ground_truth_sent_to_model": False,
    }
    run.status = "grouped"
    db.add(run)
    db.commit()
    return result


def _tokens(value: str, model: str) -> int:
    try:
        import tiktoken

        try:
            encoding = tiktoken.encoding_for_model(model)
        except KeyError:
            encoding = tiktoken.get_encoding("o200k_base")
        return len(encoding.encode(value))
    except ImportError as exc:  # pragma: no cover - dependency gate
        raise ValueError("tiktoken is required for measured token preflight") from exc


def _lexical_score(surface: str, candidate: dict[str, Any]) -> tuple[float, dict[str, float]]:
    normalized = normalize_surface(surface)
    names = [candidate.get("label", ""), *(candidate.get("aliases") or [])]
    normalized_names = [normalize_surface(item) for item in names if item]
    exact = 1.0 if normalized and normalized in normalized_names else 0.0
    sequence = max(
        (difflib.SequenceMatcher(None, normalized, name).ratio() for name in normalized_names),
        default=0.0,
    )
    surface_tokens = set(re.findall(r"[\w]+", normalized))
    token_jaccard = max(
        (
            len(surface_tokens & set(re.findall(r"[\w]+", name)))
            / max(1, len(surface_tokens | set(re.findall(r"[\w]+", name))))
            for name in normalized_names
        ),
        default=0.0,
    )
    retrieval = float(candidate.get("retrieval_score", 0.0) or 0.0)
    score = min(1.0, 0.44 * exact + 0.28 * sequence + 0.18 * token_jaccard + 0.10 * retrieval)
    return score, {
        "exact_label_or_alias": exact,
        "sequence_similarity": round(sequence, 6),
        "token_jaccard": round(token_jaccard, 6),
        "retrieval_score": round(retrieval, 6),
    }


def rank_candidates(group: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    ranked: list[dict[str, Any]] = []
    for candidate in candidates:
        score, signals = _lexical_score(group["normalized_value"], candidate)
        ranked.append({**candidate, "ranker_score": score, "ranker_signals": signals})
    ranked.sort(key=lambda item: (-item["ranker_score"], item.get("uri", "")))
    top = ranked[0] if ranked else None
    second = ranked[1]["ranker_score"] if len(ranked) > 1 else 0.0
    margin = (top["ranker_score"] - second) if top else 0.0
    normalized = group["normalized_value"]
    nil_like = not normalized or bool(
        re.fullmatch(
            r"(?:n/?a|none|null|unknown|not available|not contested|cancelled|[-–—?]+)",
            normalized,
            re.I,
        )
    )
    numeric_like = bool(re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?(?:%|st|nd|rd|th)?", normalized))
    clear = bool(
        top
        and (
            (top["ranker_signals"]["exact_label_or_alias"] == 1.0 and margin >= 0.16)
            or (top["ranker_score"] >= 0.91 and margin >= 0.20)
        )
    )
    if nil_like or (numeric_like and not ranked):
        return {
            "decision": "direct_nil",
            "selected": None,
            "confidence": 0.93 if nil_like else 0.72,
            "margin": margin,
            "ranked": ranked,
            "requires_sol": False,
            "reason": "The normalized value is a NIL/placeholder form."
            if nil_like
            else "No entity candidate was retrieved for a numeric literal.",
        }
    if clear:
        confidence = min(0.98, 0.58 + 0.28 * top["ranker_score"] + 0.14 * margin)
        return {
            "decision": "candidate_ranker",
            "selected": top,
            "confidence": confidence,
            "margin": margin,
            "ranked": ranked,
            "requires_sol": False,
            "reason": "The leading Wikidata label/alias match has a clear lexical margin.",
        }
    return {
        "decision": "ambiguous",
        "selected": top,
        "confidence": min(0.69, float(top["ranker_score"]) if top else 0.0),
        "margin": margin,
        "ranked": ranked,
        "requires_sol": True,
        "reason": "Candidate evidence is missing, conflicting, or lacks a safe ranking margin.",
    }


def _sample_groups(
    connection: duckdb.DuckDBPyConnection, groups_path: Path, count: int
) -> list[dict[str, Any]]:
    query = f"""
        WITH sampled_groups AS (
            SELECT * FROM read_parquet('{_sql_path(groups_path)}')
            USING SAMPLE reservoir(100000 ROWS) REPEATABLE (20260804)
        ), population AS (
            SELECT g.*, ti.row_count, ti.challenge_tags,
                   CASE WHEN ti.row_count < 10 THEN 'small'
                        WHEN ti.row_count < 100 THEN 'medium'
                        ELSE 'large' END AS table_size_band,
                   CASE WHEN g.group_size = 1 THEN 'singleton'
                        WHEN g.group_size < 10 THEN 'small_group'
                        ELSE 'large_group' END AS group_size_band,
                   CASE WHEN regexp_matches(g.normalized_value, '^[-+]?\\d+(?:[.,]\\d+)?(?:%|st|nd|rd|th)?$')
                        THEN 'numeric_or_nil'
                        WHEN length(g.normalized_value) <= 3 THEN 'short'
                        ELSE 'text' END AS ambiguity_band
            FROM sampled_groups g
            JOIN table_index ti ON ti.table_id = g.representative_table_id
        ), sampled AS (
            SELECT *, row_number() OVER (
                PARTITION BY table_size_band, group_size_band, ambiguity_band
                ORDER BY hash(group_id)
            ) AS stratum_rank
            FROM population
        )
        SELECT * EXCLUDE (stratum_rank) FROM sampled
        WHERE stratum_rank <= greatest(2, ceil({int(count)} / 27.0))
        ORDER BY hash(group_id) LIMIT {int(count)}
    """
    cursor = connection.execute(query)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _candidate_projection(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "uri": candidate.get("uri", ""),
        "label": candidate.get("label", ""),
        "description": candidate.get("description", ""),
        "aliases": (candidate.get("aliases") or [])[:8],
        "types": (candidate.get("types") or [])[:8],
        "kg_source": candidate.get("kg_source", "wikidata"),
        "retrieval_score": candidate.get("retrieval_score", 0.0),
        "retrieval_method": candidate.get("retrieval_method", "unknown"),
        "ranker_score": candidate.get("ranker_score", 0.0),
        "ranker_signals": candidate.get("ranker_signals", {}),
        "semantic_similarity": candidate.get("semantic_similarity"),
    }


def _ranker_decision(group: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    selected = result["selected"]
    candidates = [_candidate_projection(item) for item in result["ranked"]]
    status = "predicted" if result["decision"] != "ambiguous" else "unresolved"
    source = "candidate_ranker" if selected else "candidate_ranker_nil"
    cache_payload = {
        "group_id": group["group_id"],
        "ranker": get_settings().mammotab_ranker_version,
        "candidates": candidates,
    }
    return {
        "group_id": group["group_id"],
        "status": status,
        "predicted_entity_uri": selected.get("uri") if selected else "NIL",
        "predicted_entity_label": selected.get("label") if selected else "No valid candidate",
        "kg_source": selected.get("kg_source", "wikidata") if selected else "system",
        "confidence": float(result["confidence"]),
        "uncertainty": "low" if result["confidence"] >= 0.82 else "high",
        "annotation_source": source,
        "candidate_list": json.dumps(candidates, separators=(",", ":")),
        "alternatives": json.dumps(candidates[1:4], separators=(",", ":")),
        "explanation": result["reason"],
        "evidence": json.dumps(
            [{"type": "ranker_margin", "value": round(result["margin"], 6)}],
            separators=(",", ":"),
        ),
        "conflicting_evidence": "[]"
        if not result["requires_sol"]
        else json.dumps(
            [{"type": "ambiguous_candidate_ranking", "value": round(result["margin"], 6)}],
            separators=(",", ":"),
        ),
        "requires_review": bool(result["requires_sol"]),
        "representative_target_id": group["representative_target_id"],
        "group_size": int(group["group_size"]),
        "model_identifier": get_settings().mammotab_ranker_version,
        "prompt_version": RANKER_PROMPT_VERSION,
        "prompt_hash": hashlib.sha256(RANKER_PROMPT_VERSION.encode()).hexdigest(),
        "decision_cache_key": hashlib.sha256(
            json.dumps(cache_payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "embedding_model": get_settings().mammotab_embedding_model,
        "embedding_tokens": 0,
        "embedding_cost": 0.0,
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "cost": 0.0,
        "response_id": None,
        "predicted_at": _now(),
        "verification_status": "unreviewed",
        "error": None,
    }


def _write_prediction_join(
    connection: duckdb.DuckDBPyConnection,
    memberships_path: Path,
    decision_path: Path,
) -> tuple[Path, int]:
    output_path = decision_path.parent / "predictions.parquet"
    temporary = output_path.with_suffix(".parquet.tmp")
    membership_columns = {
        row[0]
        for row in connection.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{_sql_path(memberships_path)}')"
        ).fetchall()
    }
    computed_representative = (
        "('m25-' || substr(sha1(concat_ws(':', 'CEA', m.table_id, m.row_index, "
        "m.column_index)), 1, 24)) = d.representative_target_id"
    )
    is_representative = (
        "m.is_representative"
        if "is_representative" in membership_columns
        else computed_representative
    )
    propagation_status = (
        "m.propagation_status"
        if "propagation_status" in membership_columns
        else f"CASE WHEN {computed_representative} THEN 'representative' "
        "ELSE 'propagated_exact_context' END"
    )
    propagation_confidence = (
        "m.context_similarity"
        if "context_similarity" in membership_columns
        else f"CASE WHEN {computed_representative} THEN 1.0 ELSE d.confidence END"
    )
    query = f"""
        SELECT 'm25-' || substr(sha1(
                   concat_ws(':', 'CEA', m.table_id, m.row_index, m.column_index)
               ), 1, 24) AS target_id,
               m.table_id, m.row_index, m.column_index,
               ''::VARCHAR AS raw_value,
               d.status, d.predicted_entity_uri, d.predicted_entity_label, d.kg_source,
               d.confidence AS model_confidence, d.uncertainty, d.explanation,
               d.evidence, d.conflicting_evidence, d.alternatives, d.requires_review,
               d.model_identifier, d.prompt_version, d.prompt_hash, d.predicted_at,
               d.input_tokens, d.cached_input_tokens, d.output_tokens,
               d.cost + d.embedding_cost AS cost, d.response_id,
               NULL::VARCHAR AS shard_id, d.error, d.annotation_source,
               d.candidate_list, d.group_id, d.group_size, d.representative_target_id,
               {is_representative} AS is_representative,
               {propagation_status} AS propagation_status,
               {propagation_confidence} AS propagation_confidence,
               d.group_size AS expected_blast_radius, d.verification_status,
               d.decision_cache_key, d.embedding_model, d.embedding_tokens,
               d.embedding_cost
        FROM read_parquet('{_sql_path(memberships_path)}') m
        JOIN read_parquet('{_sql_path(decision_path)}') d USING (group_id)
    """
    connection.execute(
        f"COPY ({query}) TO '{_sql_path(temporary)}' "
        "(FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 250000)"
    )
    os.replace(temporary, output_path)
    count = int(
        connection.execute(
            f"SELECT count(*) FROM read_parquet('{_sql_path(output_path)}')"
        ).fetchone()[0]
    )
    return output_path, count


def calibrate_hybrid(
    db: Session,
    run_id: str,
    *,
    sample_groups: int | None = None,
    candidate_search: Any | None = None,
) -> dict[str, Any]:
    """Retrieve real candidates and rank a stratified sample without paid model calls."""
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    grouping = build_group_index(db, run.id)
    root = _hybrid_root(run)
    report_path = root / "calibration" / "report.json"
    decisions_path = root / "calibration" / "decisions.parquet"
    predictions_path = Path(run.prediction_path) / "predictions" / "part-calibration.parquet"
    summary_path = Path(run.prediction_path) / "summaries" / "part-calibration.parquet"
    if report_path.exists() and decisions_path.exists():
        return json.loads(report_path.read_text(encoding="utf-8")) | {"resumed": True}

    dataset = db.get(Dataset, run.dataset_id)
    connection = duckdb.connect(dataset.metadata_json["duckdb_path"], read_only=True)
    count = sample_groups or settings.mammotab_calibration_groups
    sample = _sample_groups(connection, Path(grouping["groups_path"]), count)
    own_search = candidate_search is None
    if own_search:
        search = CombinedKGCandidateSearch(db, providers=[])
        search.providers = [WikidataCandidateProvider(search.client)]
    else:
        search = candidate_search
    started = time.monotonic()
    decisions: list[dict[str, Any]] = []
    candidate_counts: list[int] = []
    sol_groups: list[dict[str, Any]] = []
    input_tokens_measured = output_envelope_tokens = 0
    embedding_tokens_measured = 0
    strata: Counter[str] = Counter()
    try:
        for group in sample:
            key = "/".join(
                [group["table_size_band"], group["group_size_band"], group["ambiguity_band"]]
            )
            strata[key] += 1
            candidates = search.search(
                group["normalized_value"], {}, limit=settings.mammotab_candidate_limit
            )
            candidates = [item for item in candidates if item.get("kg_source") == "wikidata"]
            result = rank_candidates(group, candidates)
            decisions.append(_ranker_decision(group, result))
            candidate_counts.append(len(candidates))
            embedding_text = " | ".join(
                [
                    group["normalized_value"],
                    group["normalized_header"],
                    group["caption"],
                    group["schema_context"],
                ]
            )
            embedding_tokens_measured += _tokens(embedding_text, settings.mammotab_embedding_model)
            for candidate in candidates:
                embedding_tokens_measured += _tokens(
                    " | ".join(
                        [
                            candidate.get("label", ""),
                            candidate.get("description", ""),
                            *(candidate.get("aliases") or [])[:8],
                        ]
                    ),
                    settings.mammotab_embedding_model,
                )
            if result["requires_sol"]:
                sol_groups.append(
                    {
                        "group_id": group["group_id"],
                        "column_header": group["normalized_header"],
                        "caption": group["caption"],
                        "surface_form": group["normalized_value"],
                        "row_context": {"table_schema": group["schema_context"]},
                        "candidates": [_candidate_projection(item) for item in result["ranked"]],
                    }
                )
        for start in range(0, len(sol_groups), settings.mammotab_groups_per_request):
            request_groups = sol_groups[start : start + settings.mammotab_groups_per_request]
            payload = {
                "task_type": "CEA",
                "table_id": "stratified-calibration",
                "groups": request_groups,
            }
            body = _batch_body(run, payload)
            input_tokens_measured += _tokens(
                _prompt_text() + json.dumps(body, sort_keys=True, separators=(",", ":")),
                run.requested_model,
            )
            output_envelope = {
                "predictions": [
                    {
                        "group_id": item["group_id"],
                        "selected_candidate": None,
                        "model_confidence": 0.0,
                        "uncertainty": "high",
                        "explanation": "Candidate and table-context evidence adjudication.",
                        "evidence": [],
                        "conflicting_evidence": [],
                        "alternative_candidates": [],
                        "requires_review": True,
                    }
                    for item in request_groups
                ]
            }
            output_envelope_tokens += _tokens(
                json.dumps(output_envelope, separators=(",", ":")), run.requested_model
            )
    finally:
        if own_search:
            search.close()

    pq.write_table(
        pa.Table.from_pylist(decisions, schema=DECISION_SCHEMA),
        decisions_path,
        compression="zstd",
        compression_level=7,
    )
    predictions_path.parent.mkdir(parents=True, exist_ok=True)
    joined_predictions_path, prediction_count = _write_prediction_join(
        connection, Path(grouping["memberships_path"]), decisions_path
    )
    os.replace(joined_predictions_path, predictions_path)
    summary_cursor = connection.execute(
        f"""
        SELECT table_id,
               count(*) FILTER (WHERE status = 'predicted')::BIGINT AS predicted_count,
               count(*) FILTER (WHERE status NOT IN ('predicted', 'unresolved'))::BIGINT AS failed_count,
               count(*) FILTER (WHERE status = 'unresolved')::BIGINT AS unresolved_count
        FROM read_parquet('{_sql_path(predictions_path)}') GROUP BY table_id
        """
    )
    summary_names = [item[0] for item in summary_cursor.description]
    summary_rows = [dict(zip(summary_names, row, strict=True)) for row in summary_cursor.fetchall()]
    pq.write_table(pa.Table.from_pylist(summary_rows), summary_path, compression="zstd")
    connection.close()

    direct = sum(item["status"] == "predicted" for item in decisions)
    ambiguous = len(decisions) - direct
    sample_targets = sum(int(item["group_size"]) for item in decisions)
    projected_ambiguous_groups = math.ceil(
        grouping["group_count"] * ambiguous / max(1, len(decisions))
    )
    projected_embedding_tokens = math.ceil(
        embedding_tokens_measured * grouping["group_count"] / max(1, len(decisions))
    )
    sol_input_per_group = input_tokens_measured / max(1, len(sol_groups))
    sol_output_per_group = output_envelope_tokens / max(1, len(sol_groups))
    operational_cap = min(
        settings.mammotab_target_spend_max_usd,
        settings.mammotab_hard_api_cap_usd - settings.mammotab_budget_safety_margin_usd,
    )
    embedding_batch_cost = (
        projected_embedding_tokens * settings.mammotab_embedding_price_per_million * 0.5 / 1_000_000
    )
    available_sol_budget = max(0.0, operational_cap - embedding_batch_cost)
    sol_per_group_cost = _cost(
        run.requested_model,
        math.ceil(sol_input_per_group),
        0,
        math.ceil(sol_output_per_group),
    )
    budgeted_sol_groups = min(
        projected_ambiguous_groups,
        math.floor(available_sol_budget / max(sol_per_group_cost, 0.000001)),
    )
    projected_sol_input = math.ceil(budgeted_sol_groups * sol_input_per_group)
    projected_sol_output = math.ceil(budgeted_sol_groups * sol_output_per_group)
    projected_sol_cost = _cost(run.requested_model, projected_sol_input, 0, projected_sol_output)
    subtotal = embedding_batch_cost + projected_sol_cost
    report = {
        "run_id": run.id,
        "model": run.requested_model,
        "embedding_model": settings.mammotab_embedding_model,
        "calibration": {
            "tables_represented": len({item["representative_table_id"] for item in sample}),
            "cea_targets_represented": sample_targets,
            "unique_annotation_groups": len(sample),
            "strata": dict(sorted(strata.items())),
            "resolved_without_sol": direct,
            "resolved_without_sol_percent": round(100 * direct / max(1, len(decisions)), 2),
            "ambiguous_groups": ambiguous,
            "candidate_count_mean": round(sum(candidate_counts) / max(1, len(candidate_counts)), 3),
            "measured_embedding_tokens": embedding_tokens_measured,
            "measured_sol_input_tokens": input_tokens_measured,
            "measured_sol_output_envelope_tokens": output_envelope_tokens,
            "output_measurement_basis": "tokenized structured-output envelope; not a fabricated prediction",
            "runtime_seconds": round(time.monotonic() - started, 2),
        },
        "projection": {
            "complete_corpus_targets": grouping["target_count"],
            "unique_annotation_groups": grouping["group_count"],
            "projected_ambiguous_groups": projected_ambiguous_groups,
            "budgeted_sol_groups": budgeted_sol_groups,
            "projected_sol_requests": math.ceil(
                budgeted_sol_groups / settings.mammotab_groups_per_request
            ),
            "projected_embedding_input_tokens": projected_embedding_tokens,
            "projected_sol_input_tokens": projected_sol_input,
            "projected_sol_output_tokens": projected_sol_output,
            "projected_embedding_batch_cost": round(embedding_batch_cost, 2),
            "projected_sol_batch_cost": round(projected_sol_cost, 2),
            "projected_batch_api_cost": round(subtotal, 2),
            "estimated_cost_with_safety_margin": round(
                subtotal + settings.mammotab_budget_safety_margin_usd, 2
            ),
            "hard_cap": settings.mammotab_hard_api_cap_usd,
            "operational_submission_cap": operational_cap,
            "safety_margin": settings.mammotab_budget_safety_margin_usd,
            "expected_corpus_prediction_percent": 100.0,
            "expected_direct_target_percent": round(
                100 * grouping["group_count"] / max(1, grouping["target_count"]), 2
            ),
            "expected_propagated_target_percent": round(
                100
                * (grouping["target_count"] - grouping["group_count"])
                / max(1, grouping["target_count"]),
                2,
            ),
        },
        "paid_calls_submitted": False,
        "reference_annotations_used": False,
        "approval_required": True,
        "resumed": False,
    }
    _json_write(report_path, report)
    run.status = "awaiting_cost_approval"
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "calibration_report": report,
        "hard_api_cap_usd": settings.mammotab_hard_api_cap_usd,
        "operational_submission_cap_usd": operational_cap,
        "budget_safety_margin_usd": settings.mammotab_budget_safety_margin_usd,
        "paid_execution_approved": False,
    }
    run.completed_targets = prediction_count
    db.add(run)
    db.commit()
    return report


def approve_paid_execution(
    db: Session,
    run_id: str,
    *,
    approved_limit_usd: float,
    approval_note: str,
    execution_scope: str = "full_corpus",
) -> dict[str, Any]:
    settings = get_settings()
    run = db.get(CorpusAnnotationRun, run_id)
    if not run:
        raise ValueError("Corpus annotation run not found")
    report = run.configuration_snapshot.get("calibration_report")
    if not report:
        raise ValueError("Run the measured hybrid calibration before approval")
    if execution_scope not in {"official_benchmark", "full_corpus"}:
        raise ValueError("Execution scope must be official_benchmark or full_corpus")
    maximum = settings.mammotab_hard_api_cap_usd - settings.mammotab_budget_safety_margin_usd
    if approved_limit_usd <= 0 or approved_limit_usd > maximum:
        raise ValueError(f"Approved submission limit must be between $0 and ${maximum:.2f}")
    projection = report["projection"]
    projected = projection.get(
        "projected_total_batch_cost", projection.get("projected_batch_api_cost")
    )
    if projected is None:
        raise ValueError("Calibration report does not contain a projected Batch API cost")
    scope_projection: dict[str, Any]
    if execution_scope == "official_benchmark":
        official_groups = int(report["official_benchmark"]["annotation_groups"])
        full_groups = int(report["full_corpus_scalability"]["base_context_groups"])
        embedding_tokens = math.ceil(
            int(projection["projected_embedding_input_tokens"])
            * official_groups
            / max(1, full_groups)
        )
        embedding_cost = (
            embedding_tokens
            * settings.mammotab_embedding_price_per_million
            * float(report.get("batch_discount", 0.5))
            / 1_000_000
        )
        scope_cost = float(projection["projected_benchmark_luna_batch_cost"]) + embedding_cost
        scope_projection = {
            "scope": execution_scope,
            "tables": int(report["official_benchmark"]["table_files"]),
            "targets": int(report["official_benchmark"]["target_cells"]),
            "groups": official_groups,
            "projected_embedding_input_tokens": embedding_tokens,
            "projected_embedding_batch_cost": round(embedding_cost, 4),
            "projected_luna_batch_cost": float(projection["projected_benchmark_luna_batch_cost"]),
            "projected_total_batch_cost": round(scope_cost, 4),
        }
    else:
        scope_cost = float(projected)
        full = report.get("full_corpus_scalability", {})
        scope_projection = {
            "scope": execution_scope,
            "tables": int(full.get("tables", run.configuration_snapshot.get("table_count", 0))),
            "targets": int(full.get("target_cells", run.total_targets)),
            "groups": int(full.get("base_context_groups", run.grouped_targets)),
            "projected_embedding_input_tokens": int(
                projection.get("projected_embedding_input_tokens", 0)
            ),
            "projected_embedding_batch_cost": float(
                projection.get("projected_embedding_batch_cost", 0.0)
            ),
            "projected_luna_batch_cost": round(
                float(
                    projection.get(
                        "projected_benchmark_luna_batch_cost",
                        projection.get("projected_batch_api_cost", projected),
                    )
                )
                + float(projection.get("projected_scale_luna_batch_cost", 0.0)),
                4,
            ),
            "projected_total_batch_cost": scope_cost,
        }
    if scope_cost > approved_limit_usd:
        raise ValueError("Projected cost exceeds the requested approved limit")
    run.configuration_snapshot = {
        **run.configuration_snapshot,
        "paid_execution_approved": True,
        "approved_limit_usd": approved_limit_usd,
        "approval_note": approval_note,
        "approved_at": _now().isoformat(),
        "execution_scope": execution_scope,
        "approved_scope_projection": scope_projection,
    }
    if execution_scope == "official_benchmark":
        run.total_targets = int(scope_projection["targets"])
        run.grouped_targets = int(scope_projection["groups"])
    run.status = "approved_for_paid_execution"
    db.add(run)
    db.commit()
    return corpus_run_dict(run)


def assert_budget_allows_submission(
    run: CorpusAnnotationRun,
    *,
    projected_incremental_cost: float,
) -> None:
    settings = get_settings()
    snapshot = run.configuration_snapshot
    if not snapshot.get("paid_execution_approved"):
        raise ValueError("Paid execution has not been approved after measured calibration")
    approved = min(
        float(snapshot.get("approved_limit_usd", 0.0)),
        settings.mammotab_hard_api_cap_usd - settings.mammotab_budget_safety_margin_usd,
    )
    projected_total = float(run.actual_cost) + max(0.0, projected_incremental_cost)
    if projected_total > approved:
        raise ValueError(
            f"Budget guard stopped submission: projected ${projected_total:.2f} exceeds "
            f"the approved operational limit ${approved:.2f}"
        )
