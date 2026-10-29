from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from app.datasets.wikidatatables2024_r2 import (
    GROUPS_PER_LUNA_REQUEST,
    MAX_LSH_BUCKET,
    NEAR_DUPLICATE_JACCARD,
    TableProfile,
    _jaccard,
    _profile_table,
    _read_table,
    _sha256_file,
)

SENTINEL = (1 << 64) - 1
R1_ARCHIVE_MD5 = "aa0d8dc1dcc6b9e84df15de54f4f8397"


def _band_keys(profile: TableProfile) -> list[tuple[int, int, int, tuple[int, ...]]]:
    row_band = int(math.log2(max(1, profile.row_count)))
    return [
        (profile.column_count, row_band, band, profile.minhash[band * 4 : (band + 1) * 4])
        for band in range(4)
    ]


def _informative(key: tuple[int, int, int, tuple[int, ...]]) -> bool:
    return any(value != SENTINEL for value in key[3])


def _profile_directories(directories: list[tuple[str, Path]]) -> dict[str, TableProfile]:
    profiles: dict[str, TableProfile] = {}
    for source, directory in directories:
        for path in sorted(directory.glob("*.csv")):
            profile = _profile_table(path)
            identifier = f"{source}:{profile.table_id}"
            profiles[identifier] = TableProfile(
                table_id=identifier,
                row_count=profile.row_count,
                column_count=profile.column_count,
                exact_hash=profile.exact_hash,
                cell_values=profile.cell_values,
                minhash=profile.minhash,
            )
    return profiles


def audit_r1_overlap(
    r2_table_dir: Path,
    r1_directories: list[tuple[str, Path]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Measure content overlap without reading either release's labels."""
    r2 = _profile_directories([("r2", r2_table_dir)])
    r1 = _profile_directories(r1_directories)
    r1_exact: dict[str, list[str]] = defaultdict(list)
    r1_buckets: dict[tuple[int, int, int, tuple[int, ...]], list[str]] = defaultdict(list)
    r1_small_values: dict[tuple[int, int, str], set[str]] = defaultdict(set)
    for identifier, profile in r1.items():
        r1_exact[profile.exact_hash].append(identifier)
        row_band = int(math.log2(max(1, profile.row_count)))
        for key in _band_keys(profile):
            if _informative(key):
                r1_buckets[key].append(identifier)
        if len(profile.cell_values) < 4:
            for value in profile.cell_values:
                r1_small_values[(profile.column_count, row_band, value)].add(identifier)

    matches: dict[tuple[str, str], dict[str, Any]] = {}
    for r2_identifier, profile in r2.items():
        exact = set(r1_exact.get(profile.exact_hash, []))
        candidates = set(exact)
        row_band = int(math.log2(max(1, profile.row_count)))
        for key in _band_keys(profile):
            if _informative(key):
                candidates.update(r1_buckets.get(key, []))
        if len(profile.cell_values) < 4:
            for value in profile.cell_values:
                candidates.update(
                    r1_small_values.get((profile.column_count, row_band, value), set())
                )
        for r1_identifier in sorted(candidates):
            other = r1[r1_identifier]
            row_ratio = min(profile.row_count, other.row_count) / max(
                1, profile.row_count, other.row_count
            )
            similarity = _jaccard(profile.cell_values, other.cell_values)
            if r1_identifier not in exact and (
                row_ratio < 0.80 or similarity < NEAR_DUPLICATE_JACCARD
            ):
                continue
            key = (r2_identifier.removeprefix("r2:"), r1_identifier)
            matches[key] = {
                "r2_table_id": key[0],
                "r1_table_id": r1_identifier.split(":", 1)[1],
                "r1_fold": r1_identifier.split(":", 1)[0],
                "match_type": "exact" if r1_identifier in exact else "near",
                "cell_set_jaccard": round(similarity, 8),
                "row_count_ratio": round(row_ratio, 8),
                "r2_exact_hash": profile.exact_hash,
                "r1_exact_hash": other.exact_hash,
            }
    rows = sorted(
        matches.values(), key=lambda row: (row["r2_table_id"], row["r1_fold"], row["r1_table_id"])
    )
    return rows, {
        "labels_used": False,
        "r2_tables": len(r2),
        "r1_tables": len(r1),
        "r1_folds": dict(Counter(identifier.split(":", 1)[0] for identifier in r1)),
        "exact_pairs": sum(row["match_type"] == "exact" for row in rows),
        "near_pairs": sum(row["match_type"] == "near" for row in rows),
        "overlapping_r2_tables": len({row["r2_table_id"] for row in rows}),
        "overlapping_r1_tables": len({(row["r1_fold"], row["r1_table_id"]) for row in rows}),
        "method": "exact normalized table hash plus informative bottom-hash LSH; small-value tables additionally blocked by shared normalized cell; Jaccard>=0.80 and row ratio>=0.80",
    }


def resolve_oversized_buckets(
    r2_table_dir: Path,
    component_csv: Path,
    sampled_csv: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Resolve previously skipped buckets and report every component/split assignment."""
    profiles = _profile_directories([("r2", r2_table_dir)])
    buckets: dict[tuple[int, int, int, tuple[int, ...]], list[str]] = defaultdict(list)
    for identifier, profile in profiles.items():
        for key in _band_keys(profile):
            buckets[key].append(identifier.removeprefix("r2:"))
    oversized = [
        (key, members) for key, members in buckets.items() if len(members) > MAX_LSH_BUCKET
    ]

    with component_csv.open(newline="") as handle:
        components = {row["table_id"]: row for row in csv.DictReader(handle)}
    with sampled_csv.open(newline="") as handle:
        sampled = list(csv.DictReader(handle))
    component_split: dict[str, str] = {}
    sampled_targets_by_table = Counter(row["table_id"] for row in sampled)
    for row in sampled:
        prior = component_split.setdefault(row["component_id"], row["split"])
        if prior != row["split"]:
            raise ValueError(f"Component crosses sampled splits: {row['component_id']}")

    bucket_rows: list[dict[str, Any]] = []
    assignment_rows: list[dict[str, Any]] = []
    for key, members in sorted(oversized, key=lambda item: (-len(item[1]), item[0])):
        bucket_id = "r2-lsh-" + hashlib.sha256(repr(key).encode()).hexdigest()[:16]
        informative = _informative(key)
        if informative:
            raise ValueError(f"Oversized bucket unexpectedly contains evidence: {bucket_id}")
        component_members: dict[str, list[str]] = defaultdict(list)
        for table_id in members:
            component_members[components[table_id]["component_id"]].append(table_id)
        split_counts = Counter(
            component_split.get(component_id, "not_sampled_or_excluded")
            for component_id in component_members
        )
        bucket_rows.append(
            {
                "bucket_id": bucket_id,
                "table_count": len(members),
                "column_count": key[0],
                "row_count_log2_band": key[1],
                "minhash_band": key[2],
                "signature": list(key[3]),
                "informative_hash_values": 0,
                "resolution": "discard_as_all_sentinel_non_candidate_band",
                "component_count": len(component_members),
                "sampled_target_count": sum(sampled_targets_by_table[table] for table in members),
                "component_split_counts": dict(sorted(split_counts.items())),
            }
        )
        for component_id, tables in sorted(component_members.items()):
            assignment_rows.append(
                {
                    "bucket_id": bucket_id,
                    "component_id": component_id,
                    "split": component_split.get(component_id, "not_sampled_or_excluded"),
                    "member_table_count": len(tables),
                    "sampled_target_count": sum(
                        sampled_targets_by_table[table] for table in tables
                    ),
                    "member_table_ids": sorted(tables),
                }
            )
    return (
        bucket_rows,
        assignment_rows,
        {
            "previously_skipped_bucket_count": len(oversized),
            "all_sentinel_noninformative_bucket_count": sum(
                not _informative(key) for key, _ in oversized
            ),
            "unresolved_bucket_count": sum(_informative(key) for key, _ in oversized),
            "resolution_rule": "all 14 signatures contain only padding sentinels and therefore assert no shared cell hash; discard them as candidate-generation bands while retaining each table's exact-hash/informative-band component",
        },
    )


def assert_runtime_label_isolation(dataset_root: Path) -> None:
    """Reject any annotation/targeting root that exposes gold-label paths."""
    forbidden = [dataset_root / "gt", dataset_root / "gold", dataset_root / "labels"]
    visible = [path for path in forbidden if path.exists() or path.is_symlink()]
    if visible:
        raise PermissionError(f"Runtime dataset root exposes evaluation labels: {visible}")
    required = [dataset_root / "tables", dataset_root / "targets" / "cea_targets.csv"]
    missing = [path for path in required if not path.exists()]
    if missing:
        raise ValueError(f"Runtime dataset root is incomplete: {missing}")


def validate_locked_vault(vault_root: Path) -> dict[str, Any]:
    files = sorted(path for path in vault_root.rglob("*") if path.is_file())
    readable = [str(path) for path in files if os.access(path, os.R_OK)]
    return {
        "vault_root": str(vault_root),
        "file_count": len(files),
        "ordinary_process_readable_files": readable,
        "locked": bool(files) and not readable,
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: json.dumps(value, sort_keys=True, separators=(",", ":"))
                    if isinstance(value, (list, dict))
                    else value
                    for key, value in row.items()
                }
            )


def file_record(path: Path) -> dict[str, Any]:
    return {"path": path.name, "bytes": path.stat().st_size, "sha256": _sha256_file(path)}


def build_pilot_context_readiness(
    runtime_root: Path,
    sampled_csv: Path,
    output_path: Path,
) -> dict[str, Any]:
    """Materialize label-free pilot context while refusing to invent candidate evidence."""
    assert_runtime_label_isolation(runtime_root)
    with sampled_csv.open(newline="") as handle:
        pilot = [row for row in csv.DictReader(handle) if row["split"] == "pilot"]
    pilot.sort(key=lambda row: row["target_id"])
    cache: dict[str, tuple[list[str], list[list[str]]]] = {}
    records: list[dict[str, Any]] = []
    for row in pilot:
        table_id = row["table_id"]
        if table_id not in cache:
            cache[table_id] = _read_table(runtime_root / "tables" / f"{table_id}.csv")
        headers, table_rows = cache[table_id]
        row_index = int(row["row_index"])
        column_index = int(row["column_index"])
        values = table_rows[row_index]
        if values[column_index] != row["raw_value"]:
            raise ValueError(f"Coordinate provenance mismatch for {row['target_id']}")
        records.append(
            {
                "target_id": row["target_id"],
                "prediction_slot": row["target_id"],
                "table_id": table_id,
                "component_id": row["component_id"],
                "external_row_index": int(row["external_row_index"]),
                "row_index": row_index,
                "column_index": column_index,
                "raw_value": row["raw_value"],
                "column_header": headers[column_index],
                "column_headers": headers,
                "row_values": values,
                "previous_row_values": table_rows[row_index - 1] if row_index > 0 else None,
                "next_row_values": table_rows[row_index + 1]
                if row_index + 1 < len(table_rows)
                else None,
                "candidate_evidence": None,
                "candidate_status": "blocked_pending_wikidata_20240320_offline_index",
            }
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    target_ids = [record["target_id"] for record in records]
    return {
        "pilot_targets": len(records),
        "unique_targets": len(set(target_ids)),
        "prediction_slots": len({record["prediction_slot"] for record in records}),
        "targets_with_table_context": sum(
            bool(record["column_headers"] and record["row_values"]) for record in records
        ),
        "targets_with_coordinate_provenance": sum(
            record["external_row_index"] == record["row_index"] + 1 for record in records
        ),
        "targets_with_candidate_evidence": sum(
            record["candidate_evidence"] is not None for record in records
        ),
        "planned_grouped_requests_if_unblocked": math.ceil(len(records) / GROUPS_PER_LUNA_REQUEST),
        "executable_candidate_bearing_requests": 0,
        "payload_generated": False,
        "reason": "The authoritative 39 GB March 20, 2024 dump is not materialized; candidate evidence may not be fabricated or replaced with live retrieval.",
        "internal_context_artifact": {
            "path": str(output_path),
            "bytes": output_path.stat().st_size,
            "sha256": _sha256_file(output_path),
            "redistribution": "restricted pending benchmark-package license clarification",
        },
    }


def run_overlap_and_bucket_audit(
    *,
    r2_table_dir: Path,
    r1_test_dir: Path,
    r1_valid_dir: Path,
    component_csv: Path,
    sampled_csv: Path,
    output_root: Path,
) -> dict[str, Any]:
    output_root.mkdir(parents=True, exist_ok=True)
    overlap_rows, overlap_summary = audit_r1_overlap(
        r2_table_dir,
        [("r1_test", r1_test_dir), ("r1_valid", r1_valid_dir)],
    )
    bucket_rows, assignment_rows, bucket_summary = resolve_oversized_buckets(
        r2_table_dir, component_csv, sampled_csv
    )
    overlap_path = output_root / "r2_r1_overlap.csv"
    bucket_path = output_root / "oversized_bucket_resolutions.csv"
    assignment_path = output_root / "oversized_bucket_component_assignments.csv"
    write_csv(
        overlap_path,
        overlap_rows,
        [
            "r2_table_id",
            "r1_table_id",
            "r1_fold",
            "match_type",
            "cell_set_jaccard",
            "row_count_ratio",
            "r2_exact_hash",
            "r1_exact_hash",
        ],
    )
    write_csv(
        bucket_path,
        bucket_rows,
        [
            "bucket_id",
            "table_count",
            "column_count",
            "row_count_log2_band",
            "minhash_band",
            "signature",
            "informative_hash_values",
            "resolution",
            "component_count",
            "sampled_target_count",
            "component_split_counts",
        ],
    )
    write_csv(
        assignment_path,
        assignment_rows,
        [
            "bucket_id",
            "component_id",
            "split",
            "member_table_count",
            "sampled_target_count",
            "member_table_ids",
        ],
    )
    manifest = {
        "schema_version": "wikidatatables2024-r2-overlap-and-bucket-audit-v1",
        "labels_used": False,
        "r1_archive_expected_md5": R1_ARCHIVE_MD5,
        "r1_overlap": overlap_summary,
        "oversized_buckets": bucket_summary,
        "artifacts": {
            "overlap": file_record(overlap_path),
            "bucket_resolutions": file_record(bucket_path),
            "bucket_component_assignments": file_record(assignment_path),
        },
    }
    manifest_path = output_root / "overlap_and_bucket_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="No-label R2 overlap and bucket unblock audit")
    parser.add_argument("--r2-tables", type=Path, required=True)
    parser.add_argument("--r1-test-tables", type=Path, required=True)
    parser.add_argument("--r1-valid-tables", type=Path, required=True)
    parser.add_argument("--components", type=Path, required=True)
    parser.add_argument("--sampled-targets", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()
    result = run_overlap_and_bucket_audit(
        r2_table_dir=args.r2_tables,
        r1_test_dir=args.r1_test_tables,
        r1_valid_dir=args.r1_valid_tables,
        component_csv=args.components,
        sampled_csv=args.sampled_targets,
        output_root=args.output_root,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
