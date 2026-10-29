"""Offline audit setup: real source populations in an explicitly isolated database.

Gold is read here only to classify audit scenarios and choose a reviewer repair/example.
No gold columns, labels, scope masks, or evaluation metadata enter runtime case payloads.
The ordinary runtime API, encoder, graph, inference and acquisition code are unchanged.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from profile_boundary_graph import load_population_cases  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.datasets.fixtures import ingest_synthetic  # noqa: E402
from app.db.models import AnnotationCaseRecord, Dataset  # noqa: E402
from app.db.session import SessionLocal, init_db  # noqa: E402
from app.real_data.discovery import generate_patterns, generate_semantic_map_points  # noqa: E402
from app.repair_boundaries.service import _case_payload, create_risk_region  # noqa: E402

PROJECT = Path(__file__).resolve().parents[2]
OUTPUT = PROJECT / "docs/benchmarks/workflow-audit"
SCENARIOS = (
    ("small-homogeneous-wrong-qid", "henry jackson hunt", "wrong_qid"),
    ("small-heterogeneous-nil", "1955-56", "over_link"),
    ("large-homogeneous-under-link", "germany", "under_link"),
    ("largest-exception-bearing-under-link", "united states", "under_link"),
)


def main():
    settings = get_settings()
    if not os.environ.get("DATABASE_URL", "").startswith(
        "sqlite:////private/tmp/visrevamp-workflow-audit-"
    ):
        raise ValueError("Audit setup requires an explicitly isolated /private/tmp database")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    init_db()
    root = settings.mammotab_data_dir.resolve()
    if "--entrypoint" in sys.argv:
        with SessionLocal() as db:
            ingest_synthetic(db)
            if db.get(Dataset, "mammotab25-full") is None:
                db.add(Dataset(
                    id="mammotab25-full", name="MAmmoTab25", version="isolated-entrypoint-audit",
                    source="mammotab25", metadata_json={
                        "root": str(root), "status": "ready", "corpus_kind": "parquet_duckdb",
                        "duckdb_path": str(root / "mammotab.duckdb"),
                        "official_benchmark": {"root": str(root / "benchmark/semtab-2025-round-1")},
                    },
                ))
                db.commit()
        print("Prepared isolated real-source entrypoint; normal runtime queue creates its own regions. No gold read.")
        return
    truth = pq.read_table(
        root / "benchmark/semtab-2025-round-1/ground_truth/cea.parquet",
        columns=["target_id", "accepted_uris", "label_state"],
    ).to_pylist()
    accepted = {
        f"mammotab25:{r['target_id']}": {"NIL"}
        if r["label_state"] == "NIL"
        else set(r["accepted_uris"])
        for r in truth
    }
    previous_runs = []
    for name in ("development.json", "held-out.json"):
        previous_runs.extend(
            json.loads((PROJECT / "docs/benchmarks/phase35" / name).read_text())["runs"]
        )
    scenarios = []
    with SessionLocal() as db:
        ingest_synthetic(db)
        dataset = db.get(Dataset, "mammotab25-full")
        if dataset is None:
            dataset = Dataset(
                id="mammotab25-full",
                name="MAmmoTab25 — isolated real-source workflow audit",
                version="workflow-audit",
                source="published real source rows and predictions",
                metadata_json={
                    "official_benchmark": {"root": str(root / "benchmark/semtab-2025-round-1")},
                    "audit_isolated": True,
                },
            )
            db.add(dataset)
            db.commit()
        for name, mention, error in SCENARIOS:
            cases = list(load_population_cases(root, mention))
            by_id = {case.annotation_id: case for case in cases}
            old_run = next(
                r for r in previous_runs
                if r["mention"] == mention and r["error_type"] == error and r["k"] == 1
            )
            seed = old_run["seed"]
            intended = sorted(accepted[seed])[0]
            counter = next(
                (case.annotation_id for case in cases if intended not in accepted[case.annotation_id]),
                None,
            )
            # Reproduce the existing region cap rather than granting extra authorization scope.
            ordered = [by_id[seed], *[case for case in cases if case.annotation_id != seed]]
            if counter is not None and counter not in {case.annotation_id for case in ordered[:150]}:
                ordered.insert(1, by_id[counter])
            region_cases = ordered[:150]
            region_id = f"synthetic-audit-{name}"
            # The synthetic prefix enables explicit region selection only. All case content is real.
            patterns = generate_patterns(region_id, region_cases)
            points = generate_semantic_map_points(region_cases, patterns)
            create_risk_region(
                db, region_id=region_id, dataset_id=dataset.id,
                name=f"Audit: {mention}", description="Isolated real-source workflow inspection",
                cases=region_cases, risk_signals={}, related_region_ids=[],
                metadata={"dataset_key": "mammotab25", "surface_value": mention,
                          "primary_case_id": seed, "audit_real_source": True},
                patterns=patterns, semantic_map_points=points,
            )
            # Preserve per-case source candidates in the full graph instead of region-level fallbacks.
            for case in cases:
                if db.get(AnnotationCaseRecord, case.annotation_id) is None:
                    db.add(AnnotationCaseRecord(id=case.annotation_id, region_ids=[], **_case_payload(case)))
            db.commit()
            entity = next((c.model_dump() for c in by_id[seed].candidate_entities if c.uri == intended), None)
            if intended != "NIL" and entity is None:
                raise ValueError("Use a scenario with an inspectable existing intended candidate")
            scenarios.append({
                "name": name, "mention": mention, "n": len(cases), "region_n": len(region_cases),
                "population_kind": old_run["population_kind"], "error_type": error,
                "region_id": region_id, "seed": seed, "intended_uri": intended,
                "intended_entity": entity, "counterexample": counter,
                "region_case_ids": [c.annotation_id for c in region_cases],
            })
    protocol = json.loads((PROJECT / "docs/benchmarks/phase5/protocol.json").read_text())
    frozen = {}
    for name, expected in protocol["source_sha256"].items():
        actual = hashlib.sha256((PROJECT / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Frozen algorithm source changed: {name}")
        frozen[name] = actual
    report = {
        "method": "Offline scenario classification; isolated SQLite; actual MAmmoTab rows, published predictions, cached ranker candidates; ordinary runtime API. Explicit audit region selection; existing 150-case authorization cap retained. No fabricated populations or accuracy results.",
        "database": settings.database_url, "frozen_source_sha256": frozen, "scenarios": scenarios,
    }
    (OUTPUT / "setup.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps([{k: s[k] for k in ("name", "mention", "n", "region_n", "seed", "intended_uri", "counterexample")} for s in scenarios], indent=2))


if __name__ == "__main__":
    main()
