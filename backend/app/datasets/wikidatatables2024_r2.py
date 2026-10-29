from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pyarrow.parquet as pq

DATASET_VERSION = "wikidatatables2024-r2"
SPLIT_SEED = 20260917
SPLIT_QUOTAS = {
    "pilot": 1_850,
    "development": 5_550,
    "calibration": 5_550,
    "final_test": 5_550,
}
GROUPS_PER_LUNA_REQUEST = 12
NEAR_DUPLICATE_JACCARD = 0.80
MAX_LSH_BUCKET = 200
CANDIDATE_EVIDENCE_FIELDS = (
    "uri",
    "label",
    "description",
    "aliases",
    "types",
    "retrieval_score",
)


def validate_candidate_evidence(candidates: list[dict[str, Any]]) -> None:
    """Validate the existing Wikidata candidate shape without retrieving candidates."""
    for index, candidate in enumerate(candidates):
        missing = [field for field in CANDIDATE_EVIDENCE_FIELDS if field not in candidate]
        if missing:
            raise ValueError(f"Candidate {index} is missing required fields: {missing}")
        if not re.fullmatch(r"https?://www\.wikidata\.org/entity/Q\d+", candidate["uri"]):
            raise ValueError(f"Candidate {index} has a non-Wikidata URI")


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().casefold())


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_target_id(table_id: str, row_index: int, column_index: int) -> str:
    key = f"{DATASET_VERSION}\x1f{table_id}\x1f{row_index}\x1f{column_index}\x1fCEA"
    return "wdt24r2-" + _sha256_bytes(key.encode())[:24]


@dataclass(frozen=True)
class TableProfile:
    table_id: str
    row_count: int
    column_count: int
    exact_hash: str
    cell_values: frozenset[str]
    minhash: tuple[int, ...]


class UnionFind:
    def __init__(self, items: Iterable[str]):
        self.parent = {item: item for item in items}

    def find(self, item: str) -> str:
        parent = self.parent[item]
        if parent != item:
            self.parent[item] = self.find(parent)
        return self.parent[item]

    def union(self, left: str, right: str) -> None:
        left_root = self.find(left)
        right_root = self.find(right)
        if left_root == right_root:
            return
        if right_root < left_root:
            left_root, right_root = right_root, left_root
        self.parent[right_root] = left_root


def _read_table(path: Path) -> tuple[list[str], list[list[str]]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        rows = list(csv.reader(handle))
    if not rows:
        raise ValueError(f"R2 table is empty: {path}")
    width = len(rows[0])
    if width == 0:
        raise ValueError(f"R2 table has no columns: {path}")
    headers = rows[0]
    data = [row[:width] + [""] * max(0, width - len(row)) for row in rows[1:]]
    return headers, data


def _bottom_hashes(values: Iterable[str], size: int = 16) -> tuple[int, ...]:
    hashed = sorted(
        {
            int.from_bytes(hashlib.sha256(value.encode()).digest()[:8], "big")
            for value in values
            if value
        }
    )
    sentinel = (1 << 64) - 1
    return tuple((hashed + [sentinel] * size)[:size])


def _informative_minhash_signature(signature: tuple[int, ...]) -> bool:
    return any(value != (1 << 64) - 1 for value in signature)


def _profile_table(path: Path) -> TableProfile:
    headers, rows = _read_table(path)
    normalized_rows = [[_normalize(value) for value in row] for row in rows]
    canonical = json.dumps(
        {"column_count": len(headers), "rows": normalized_rows},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    values = frozenset(value for row in normalized_rows for value in row if value)
    return TableProfile(
        table_id=path.stem,
        row_count=len(rows),
        column_count=len(headers),
        exact_hash=_sha256_bytes(canonical),
        cell_values=values,
        minhash=_bottom_hashes(values),
    )


def _jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    union = left | right
    return len(left & right) / len(union) if union else 1.0


def build_components(
    table_dir: Path,
    *,
    mammotab_rows_path: Path | None = None,
    r1_overlap_csv: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build label-blind duplicate components from table content only."""
    paths = sorted(table_dir.glob("*.csv"))
    if not paths:
        raise ValueError(f"No R2 CSV tables found in {table_dir}")
    profiles = {profile.table_id: profile for profile in map(_profile_table, paths)}
    union = UnionFind(profiles)

    exact_groups: dict[str, list[str]] = defaultdict(list)
    for profile in profiles.values():
        exact_groups[profile.exact_hash].append(profile.table_id)
    for members in exact_groups.values():
        for member in members[1:]:
            union.union(members[0], member)

    buckets: dict[tuple[int, int, int, tuple[int, ...]], list[str]] = defaultdict(list)
    for profile in profiles.values():
        row_band = int(math.log2(max(1, profile.row_count)))
        for band in range(4):
            signature = profile.minhash[band * 4 : (band + 1) * 4]
            buckets[(profile.column_count, row_band, band, signature)].append(profile.table_id)

    near_edges: set[tuple[str, str]] = set()
    unresolved_oversize_buckets = 0
    padding_buckets_discarded = 0
    for key, members in buckets.items():
        if len(members) > MAX_LSH_BUCKET:
            if _informative_minhash_signature(key[3]):
                unresolved_oversize_buckets += 1
            else:
                padding_buckets_discarded += 1
            continue
        for position, left in enumerate(members):
            left_profile = profiles[left]
            for right in members[position + 1 :]:
                pair = (left, right) if left < right else (right, left)
                if pair in near_edges:
                    continue
                right_profile = profiles[right]
                row_ratio = min(left_profile.row_count, right_profile.row_count) / max(
                    1, left_profile.row_count, right_profile.row_count
                )
                if row_ratio < 0.80:
                    continue
                if (
                    _jaccard(left_profile.cell_values, right_profile.cell_values)
                    < NEAR_DUPLICATE_JACCARD
                ):
                    continue
                near_edges.add(pair)
                union.union(*pair)
    if unresolved_oversize_buckets:
        raise ValueError(
            f"{unresolved_oversize_buckets} informative LSH buckets exceed the safe comparison cap"
        )

    mammotab_exact_matches: dict[str, list[str]] = defaultdict(list)
    mammotab_near_matches: dict[str, set[str]] = defaultdict(set)
    if mammotab_rows_path is not None:
        rows = pq.read_table(mammotab_rows_path).to_pylist()
        by_table: dict[str, list[list[str]]] = defaultdict(list)
        for row in rows:
            by_table[str(row["table_id"])].append([str(value or "") for value in row["values"]])
        external_exact: dict[str, list[str]] = defaultdict(list)
        external_profiles: dict[str, TableProfile] = {}
        for table_id, table_rows in by_table.items():
            width = max((len(row) for row in table_rows), default=0)
            normalized_rows = [
                [_normalize(value) for value in row[:width]] + [""] * max(0, width - len(row))
                for row in table_rows
            ]
            canonical = json.dumps(
                {"column_count": width, "rows": normalized_rows},
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
            values = frozenset(value for row in normalized_rows for value in row if value)
            profile = TableProfile(
                table_id=table_id,
                row_count=len(table_rows),
                column_count=width,
                exact_hash=_sha256_bytes(canonical),
                cell_values=values,
                minhash=_bottom_hashes(values),
            )
            external_profiles[table_id] = profile
            external_exact[profile.exact_hash].append(table_id)
        for table_id, profile in profiles.items():
            mammotab_exact_matches[table_id].extend(external_exact.get(profile.exact_hash, []))
        external_buckets: dict[tuple[int, int, int, tuple[int, ...]], list[str]] = defaultdict(list)
        for profile in external_profiles.values():
            row_band = int(math.log2(max(1, profile.row_count)))
            for band in range(4):
                signature = profile.minhash[band * 4 : (band + 1) * 4]
                if not _informative_minhash_signature(signature):
                    continue
                external_buckets[(profile.column_count, row_band, band, signature)].append(
                    profile.table_id
                )
        for table_id, profile in profiles.items():
            row_band = int(math.log2(max(1, profile.row_count)))
            candidates: set[str] = set()
            for band in range(4):
                signature = profile.minhash[band * 4 : (band + 1) * 4]
                if not _informative_minhash_signature(signature):
                    continue
                candidates.update(
                    external_buckets.get((profile.column_count, row_band, band, signature), [])
                )
            for candidate in candidates:
                other = external_profiles[candidate]
                row_ratio = min(profile.row_count, other.row_count) / max(
                    1, profile.row_count, other.row_count
                )
                if row_ratio >= 0.80 and _jaccard(profile.cell_values, other.cell_values) >= 0.80:
                    mammotab_near_matches[table_id].add(candidate)

    r1_exact_matches: dict[str, set[str]] = defaultdict(set)
    r1_near_matches: dict[str, set[str]] = defaultdict(set)
    if r1_overlap_csv is not None:
        with r1_overlap_csv.open(newline="") as handle:
            for row in csv.DictReader(handle):
                reference = f"{row['r1_fold']}:{row['r1_table_id']}"
                destination = r1_exact_matches if row["match_type"] == "exact" else r1_near_matches
                destination[row["r2_table_id"]].add(reference)

    members_by_root: dict[str, list[str]] = defaultdict(list)
    for table_id in profiles:
        members_by_root[union.find(table_id)].append(table_id)
    component_id_by_table: dict[str, str] = {}
    for members in members_by_root.values():
        component_id = "wdt24r2-cmp-" + _sha256_bytes("\x1f".join(sorted(members)).encode())[:20]
        for member in members:
            component_id_by_table[member] = component_id

    rows = []
    for table_id in sorted(profiles):
        profile = profiles[table_id]
        rows.append(
            {
                "table_id": table_id,
                "component_id": component_id_by_table[table_id],
                "row_count": profile.row_count,
                "column_count": profile.column_count,
                "exact_table_sha256": profile.exact_hash,
                "mammotab_exact_match_table_ids": sorted(mammotab_exact_matches[table_id]),
                "mammotab_near_match_table_ids": sorted(mammotab_near_matches[table_id]),
                "r1_exact_match_table_ids": sorted(r1_exact_matches[table_id]),
                "r1_near_match_table_ids": sorted(r1_near_matches[table_id]),
                "prior_exposure_excluded": bool(
                    mammotab_exact_matches[table_id]
                    or mammotab_near_matches[table_id]
                    or r1_exact_matches[table_id]
                    or r1_near_matches[table_id]
                ),
            }
        )
    component_sizes = Counter(row["component_id"] for row in rows)
    summary = {
        "method": "exact normalized row hash plus 16-value bottom-hash LSH; verified cell-set Jaccard >= 0.80, same column count, row-count ratio >= 0.80",
        "labels_used": False,
        "table_count": len(rows),
        "component_count": len(component_sizes),
        "exact_duplicate_groups": sum(len(items) > 1 for items in exact_groups.values()),
        "tables_in_exact_duplicate_groups": sum(
            len(items) for items in exact_groups.values() if len(items) > 1
        ),
        "near_duplicate_edges": len(near_edges),
        "largest_component_tables": max(component_sizes.values()),
        "informative_oversize_buckets_unresolved": unresolved_oversize_buckets,
        "noninformative_padding_buckets_discarded": padding_buckets_discarded,
        "mammotab_exact_match_tables": sum(
            bool(value) for value in mammotab_exact_matches.values()
        ),
        "mammotab_near_match_tables": sum(bool(value) for value in mammotab_near_matches.values()),
        "r1_overlap_status": "measured from label-blind R1 table content"
        if r1_overlap_csv is not None
        else "not supplied",
        "r1_exact_match_tables": sum(bool(value) for value in r1_exact_matches.values()),
        "r1_near_match_tables": sum(bool(value) for value in r1_near_matches.values()),
    }
    return rows, summary


def _target_counts(target_path: Path) -> tuple[Counter[str], dict[str, Any]]:
    counts: Counter[str] = Counter()
    unique: set[tuple[str, int, int]] = set()
    malformed = 0
    with target_path.open(encoding="utf-8-sig", newline="") as handle:
        for values in csv.reader(handle):
            if len(values) != 3:
                malformed += 1
                continue
            table_id, external_row, column = values
            coordinate = (table_id, int(external_row), int(column))
            if coordinate in unique:
                raise ValueError(f"Duplicate R2 CEA coordinate: {coordinate}")
            unique.add(coordinate)
            counts[table_id] += 1
    return counts, {
        "target_count": len(unique),
        "unique_coordinate_count": len(unique),
        "malformed_rows": malformed,
        "target_table_count": len(counts),
    }


def audit_target_bounds(dataset_root: Path) -> dict[str, int]:
    """Validate every label-free target against the physical table coordinate contract."""
    table_dir = dataset_root / "tables"
    dimensions = {}
    for path in sorted(table_dir.glob("*.csv")):
        headers, rows = _read_table(path)
        dimensions[path.stem] = (len(rows), len(headers))
    invalid = 0
    checked = 0
    with (dataset_root / "targets" / "cea_targets.csv").open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        for table_id, external_row, column_index in csv.reader(handle):
            checked += 1
            row_count, column_count = dimensions.get(table_id, (-1, -1))
            row = int(external_row)
            column = int(column_index)
            if not (1 <= row <= row_count and 0 <= column < column_count):
                invalid += 1
    return {
        "coordinates_checked": checked,
        "out_of_bounds_coordinates": invalid,
        "table_files_checked": len(dimensions),
    }


def _assign_components(
    component_rows: list[dict[str, Any]], target_counts: Counter[str]
) -> dict[str, str]:
    tables_by_component: dict[str, list[str]] = defaultdict(list)
    excluded: set[str] = set()
    for row in component_rows:
        tables_by_component[row["component_id"]].append(row["table_id"])
        if row["prior_exposure_excluded"]:
            excluded.add(row["component_id"])
    weights = {
        component: sum(target_counts[table] for table in tables)
        for component, tables in tables_by_component.items()
        if component not in excluded
    }
    total = sum(weights.values())
    desired = {
        split: total * quota / sum(SPLIT_QUOTAS.values()) for split, quota in SPLIT_QUOTAS.items()
    }
    assigned = dict.fromkeys(SPLIT_QUOTAS, 0)
    rng = np.random.Generator(np.random.PCG64(SPLIT_SEED))
    jitter = {component: float(rng.random()) for component in weights}
    result: dict[str, str] = {}
    for component in sorted(weights, key=lambda item: (-weights[item], jitter[item], item)):
        deficits = {split: desired[split] - assigned[split] for split in SPLIT_QUOTAS}
        split = max(deficits, key=lambda item: (deficits[item], -list(SPLIT_QUOTAS).index(item)))
        result[component] = split
        assigned[split] += weights[component]
    return result


def _reservoir_sample(
    target_path: Path,
    table_split: dict[str, str],
) -> dict[str, list[tuple[str, int, int]]]:
    reservoirs: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    seen: Counter[str] = Counter()
    generators = {
        split: np.random.Generator(np.random.PCG64(SPLIT_SEED + index + 1))
        for index, split in enumerate(SPLIT_QUOTAS)
    }
    with target_path.open(encoding="utf-8-sig", newline="") as handle:
        for table_id, external_row, column in csv.reader(handle):
            split = table_split.get(table_id)
            if split is None:
                continue
            item = (table_id, int(external_row), int(column))
            seen[split] += 1
            quota = SPLIT_QUOTAS[split]
            if len(reservoirs[split]) < quota:
                reservoirs[split].append(item)
            else:
                replacement = int(generators[split].integers(0, seen[split]))
                if replacement < quota:
                    reservoirs[split][replacement] = item
    for split, quota in SPLIT_QUOTAS.items():
        if len(reservoirs[split]) != quota:
            raise ValueError(
                f"Split {split} has {len(reservoirs[split])} targets, expected {quota}"
            )
    return reservoirs


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: json.dumps(value, separators=(",", ":"))
                    if isinstance(value, (list, dict))
                    else value
                    for key, value in row.items()
                }
            )


def prepare_label_blind_study(
    dataset_root: Path,
    output_root: Path,
    *,
    mammotab_rows_path: Path | None = None,
    r1_overlap_csv: Path | None = None,
) -> dict[str, Any]:
    """Prepare label-free R2 manifests. This function cannot accept or read a gold path."""
    from app.evaluation.wikidatatables2024_r2_unblock import assert_runtime_label_isolation

    assert_runtime_label_isolation(dataset_root)
    table_dir = dataset_root / "tables"
    target_path = dataset_root / "targets" / "cea_targets.csv"
    if not target_path.exists():
        raise ValueError(f"R2 CEA target file not found: {target_path}")
    component_rows, component_summary = build_components(
        table_dir,
        mammotab_rows_path=mammotab_rows_path,
        r1_overlap_csv=r1_overlap_csv,
    )
    target_counts, target_summary = _target_counts(target_path)
    bounds_summary = audit_target_bounds(dataset_root)
    if bounds_summary["out_of_bounds_coordinates"]:
        raise ValueError("R2 target coordinates do not map to physical table cells")
    if set(target_counts) != {row["table_id"] for row in component_rows}:
        raise ValueError("R2 table/target identifier sets do not reconcile")
    component_split = _assign_components(component_rows, target_counts)
    table_component = {row["table_id"]: row["component_id"] for row in component_rows}
    table_split = {
        row["table_id"]: component_split[row["component_id"]]
        for row in component_rows
        if row["component_id"] in component_split
    }
    reservoirs = _reservoir_sample(target_path, table_split)

    selected: list[dict[str, Any]] = []
    table_cache: dict[str, tuple[list[str], list[list[str]]]] = {}
    for split in SPLIT_QUOTAS:
        for table_id, external_row, column_index in reservoirs[split]:
            if table_id not in table_cache:
                table_cache[table_id] = _read_table(table_dir / f"{table_id}.csv")
            headers, rows = table_cache[table_id]
            internal_row = external_row - 1
            if external_row < 1 or internal_row >= len(rows):
                raise ValueError(
                    f"R2 row coordinate is out of bounds: {table_id},{external_row},{column_index}"
                )
            if column_index < 0 or column_index >= len(headers):
                raise ValueError(
                    f"R2 column coordinate is out of bounds: {table_id},{external_row},{column_index}"
                )
            raw_value = rows[internal_row][column_index]
            selected.append(
                {
                    "target_id": stable_target_id(table_id, internal_row, column_index),
                    "dataset_version": DATASET_VERSION,
                    "table_id": table_id,
                    "component_id": table_component[table_id],
                    "split": split,
                    "external_row_index": external_row,
                    "row_index": internal_row,
                    "column_index": column_index,
                    "raw_value": raw_value,
                    "normalized_value": _normalize(raw_value),
                    "column_header": headers[column_index],
                    "label_present": False,
                }
            )
    selected.sort(key=lambda row: (row["split"], row["target_id"]))
    if len({row["target_id"] for row in selected}) != sum(SPLIT_QUOTAS.values()):
        raise ValueError("Stable target identifiers are not unique")

    component_output = output_root / "r2_components.csv"
    target_output = output_root / "r2_sampled_coordinate_manifest.csv"
    request_output = output_root / "r2_luna_request_allocation.csv"
    _write_csv(
        component_output,
        component_rows,
        [
            "table_id",
            "component_id",
            "row_count",
            "column_count",
            "exact_table_sha256",
            "mammotab_exact_match_table_ids",
            "mammotab_near_match_table_ids",
            "r1_exact_match_table_ids",
            "r1_near_match_table_ids",
            "prior_exposure_excluded",
        ],
    )
    _write_csv(target_output, selected, list(selected[0]))

    requests = []
    for start in range(0, len(selected), GROUPS_PER_LUNA_REQUEST):
        members = selected[start : start + GROUPS_PER_LUNA_REQUEST]
        requests.append(
            {
                "request_id": f"wdt24r2-luna-{start // GROUPS_PER_LUNA_REQUEST:05d}",
                "model": "gpt-5.6-luna",
                "target_count": len(members),
                "target_ids": [member["target_id"] for member in members],
                "payload_status": "blocked_pending_frozen_candidate_evidence",
            }
        )
    _write_csv(request_output, requests, list(requests[0]))

    split_summary = {}
    for split in SPLIT_QUOTAS:
        split_rows = [row for row in selected if row["split"] == split]
        split_summary[split] = {
            "targets": len(split_rows),
            "tables": len({row["table_id"] for row in split_rows}),
            "components": len({row["component_id"] for row in split_rows}),
        }
    manifest = {
        "schema_version": "wikidatatables2024-r2-label-blind-precall-v1",
        "dataset_version": DATASET_VERSION,
        "labels_loaded_by_prepare": False,
        "coordinate_contract": {
            "external_order": ["table_id", "row_index", "column_index"],
            "external_row_basis": "CSV header is row 0; first data row is 1",
            "external_column_basis": 0,
            "internal_row_transform": "external_row_index - 1",
        },
        "seeds": {"split": SPLIT_SEED, "rng": "PCG64"},
        "target_source": {
            **target_summary,
            **bounds_summary,
            "path_basename": target_path.name,
            "sha256": _sha256_file(target_path),
        },
        "component_summary": component_summary,
        "split_summary": split_summary,
        "sampled_target_count": len(selected),
        "luna_request_count": len(requests),
        "luna_groups_per_request": GROUPS_PER_LUNA_REQUEST,
        "candidate_evidence_contract": {
            "required_fields": list(CANDIDATE_EVIDENCE_FIELDS),
            "schema_compatible": True,
            "source_status": "blocked: no frozen 2024-compatible candidate source",
            "gold_conditioning_permitted": False,
        },
        "request_payload_status": "not executable: candidate evidence has not been frozen",
        "terra_request_status": "not materializable until label-blind Luna outputs and risk scores exist",
        "artifacts": {},
    }
    manifest_output = output_root / "r2_label_blind_manifest.json"
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    for name, path in {
        "components": component_output,
        "sampled_coordinates": target_output,
        "luna_request_allocation": request_output,
    }.items():
        manifest["artifacts"][name] = {"path": path.name, "sha256": _sha256_file(path)}
    manifest_output.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return manifest


def audit_gold_reconciliation(target_path: Path, gold_path: Path) -> dict[str, Any]:
    """Audit-only structural reconciliation; never called by label-blind preparation."""
    targets: set[tuple[str, int, int]] = set()
    with target_path.open(encoding="utf-8-sig", newline="") as handle:
        for table_id, row_index, column_index in csv.reader(handle):
            targets.add((table_id, int(row_index), int(column_index)))
    gold: set[tuple[str, int, int]] = set()
    malformed = 0
    qid_format_failures = 0
    with gold_path.open(encoding="utf-8-sig", newline="") as handle:
        for values in csv.reader(handle):
            if len(values) != 4:
                malformed += 1
                continue
            table_id, row_index, column_index, label = values
            gold.add((table_id, int(row_index), int(column_index)))
            if not re.fullmatch(r"https?://www\.wikidata\.org/entity/Q\d+", label):
                qid_format_failures += 1
    return {
        "evaluation_only": True,
        "target_count": len(targets),
        "gold_count": len(gold),
        "target_minus_gold": len(targets - gold),
        "gold_minus_target": len(gold - targets),
        "malformed_gold_rows": malformed,
        "noncanonical_gold_label_rows": qid_format_failures,
        "target_sha256": _sha256_file(target_path),
        "gold_sha256": _sha256_file(gold_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="No-call WikidataTables 2024 R2 preparation")
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser("prepare")
    prepare.add_argument("--dataset-root", type=Path, required=True)
    prepare.add_argument("--output-root", type=Path, required=True)
    prepare.add_argument("--mammotab-rows", type=Path)
    prepare.add_argument("--r1-overlap", type=Path)
    audit = subparsers.add_parser("audit-gold")
    audit.add_argument("--targets", type=Path, required=True)
    audit.add_argument("--gold", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare_label_blind_study(
            args.dataset_root,
            args.output_root,
            mammotab_rows_path=args.mammotab_rows,
            r1_overlap_csv=args.r1_overlap,
        )
    else:
        result = audit_gold_reconciliation(args.targets, args.gold)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
