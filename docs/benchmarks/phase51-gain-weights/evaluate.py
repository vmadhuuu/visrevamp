"""Phase 51: gain-oriented MammoTab queue weights versus the original risk weights.

Run from backend/:

    .venv/bin/python ../docs/benchmarks/phase51-gain-weights/evaluate.py

Rows, splits and recorded simulator outcomes come from the Phase 48 eligible-task table, with the
Phase 50 hash split for tasks without a Phase 47 session. Gold-derived outcomes are used only to
fit diagnostics on development tasks and to score rankings. Readiness and live-shortlist checks
run the actual opportunity builder against temporary SQLite copies; the workspace database is
opened read-only.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "docs/benchmarks/phase48-view1-budget/eligible-tasks.csv"
SOURCE_DB = ROOT / "backend/data/visrevamp.db"
COMPONENTS = (
    "recurrence",
    "source_tables",
    "prediction_disagreement",
    "candidate_ambiguity",
    "candidate_coverage_gap",
    "contextual_diversity",
    "existing_risk",
)
TYPES = ("Ambiguous Entity", "Missing Candidate / NIL", "Conflicting Recurring Link")
ORIGINAL = dict(zip(COMPONENTS, (0.20, 0.20, 0.20, 0.15, 0.10, 0.10, 0.05), strict=True))
GAIN = dict(zip(COMPONENTS, (0.05, 0.0, 0.40, 0.10, 0.05, 0.0, 0.40), strict=True))
TASK_BUDGETS = (1, 2, 3, 5, 10, 17, 18)


def load_rows() -> list[dict]:
    rows = []
    with SOURCE.open(newline="") as handle:
        for source in csv.DictReader(handle):
            mention = source["population_key"]
            split = source["split"]
            if not split:
                digest = hashlib.sha1(f"selector-v1::{mention}".encode()).hexdigest()
                split = "held_out" if int(digest[:8], 16) / 0xFFFFFFFF < 0.4 else "development"
            rows.append(
                {
                    "mention": mention,
                    "review_type": source["review_type"],
                    "split": split,
                    "net": int(source["net"]),
                    "hurt": int(source["hurt"]),
                    **{name: float(source[f"component_{name}"]) for name in COMPONENTS},
                }
            )
    return rows


def score(row: dict, weights: dict[str, float]) -> float:
    return sum(weights[name] * row[name] for name in COMPONENTS)


def ranked(rows: list[dict], weights: dict[str, float], per_type: int | None) -> list[dict]:
    order = sorted(rows, key=lambda row: (-score(row, weights), row["mention"]))
    if per_type is None:
        return order
    kept = [row for kind in TYPES for row in [r for r in order if r["review_type"] == kind][:per_type]]
    return sorted(kept, key=lambda row: (-score(row, weights), row["mention"]))


def curve(order: list[dict]) -> dict[str, dict[str, int]]:
    return {
        str(k): {
            "judgments": 2 * k,
            "net": sum(row["net"] for row in order[:k]),
            "hurt": sum(row["hurt"] for row in order[:k]),
        }
        for k in TASK_BUDGETS
    }


def development_fit(rows: list[dict]) -> dict[str, float]:
    from sklearn.linear_model import LogisticRegression

    dev = [row for row in rows if row["split"] == "development"]
    model = LogisticRegression(max_iter=2000).fit(
        [[row[name] for name in COMPONENTS] for row in dev], [row["net"] > 0 for row in dev]
    )
    return {name: round(float(value), 3) for name, value in zip(COMPONENTS, model.coef_[0], strict=True)}


def temporary_database(folder: str) -> Path:
    path = Path(folder) / "visrevamp.db"
    with (
        sqlite3.connect(f"file:{SOURCE_DB}?mode=ro", uri=True) as source,
        sqlite3.connect(path) as target,
    ):
        source.backup(target)
    return path


def readiness_worker(mentions: list[str]) -> dict[str, str]:
    """Materialize exactly these tasks with the original selection hook replaced."""
    from app.db.session import SessionLocal
    from app.real_data import discovery
    from app.real_data.opportunities import opportunity_summaries

    wanted = set(mentions)

    def select(eligible: list[dict]) -> list[dict]:
        return [row for row in eligible if str(row["group_id"]).removeprefix("mention:") in wanted]

    discovery._select_mammo_review_specs = select
    discovery.REVIEW_REGION_SEMANTICS_VERSION += "-phase51-readiness"
    with SessionLocal() as db:
        summaries = opportunity_summaries(db, "mammotab25")
    return {discovery.normalize_surface(t["surface_mention"]): t["readiness"] for t in summaries}


def live_worker(weights: str, per_type: int) -> list[dict]:
    """Build the live Recommended shortlist exactly as the app does on first load."""
    from app.db.session import SessionLocal
    from app.real_data import discovery
    from app.real_data.opportunities import opportunity_summaries

    discovery.MAMMO_REVIEW_PRIORITY_WEIGHTS = ORIGINAL if weights == "original" else GAIN
    discovery.MAMMO_REVIEW_TASKS_PER_TYPE = per_type
    discovery.REVIEW_REGION_SEMANTICS_VERSION += f"-phase51-live-{weights}-{per_type}"
    with SessionLocal() as db:
        summaries = opportunity_summaries(db, "mammotab25")
    return [
        {
            "mention": discovery.normalize_surface(t["surface_mention"]),
            "review_type": t["review_type"],
            "priority_score": t["priority_score"],
            "readiness": t["readiness"],
        }
        for t in sorted(summaries, key=lambda t: -t["priority_score"])
    ]


def in_subprocess(payload: dict):
    """Each worker binds its own engine to a fresh database copy."""
    with tempfile.TemporaryDirectory(prefix="visrevamp-phase51-", dir="/private/tmp") as folder:
        env = {**os.environ, "DATABASE_URL": f"sqlite:///{temporary_database(folder)}"}
        result = subprocess.run(
            [sys.executable, __file__, "--worker", json.dumps(payload)],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
    return json.loads(result.stdout.strip().splitlines()[-1])


def main() -> None:
    rows = load_rows()
    by_mention = {row["mention"]: row for row in rows}
    held = [row for row in rows if row["split"] == "held_out"]
    results: dict = {
        "status": "offline diagnostic; oracle-reviewer simulator outcomes from Phase 47",
        "weights": {"original": ORIGINAL, "gain": GAIN},
        "development_logistic_coefficients": development_fit(rows),
        "tasks": {
            "development": len(rows) - len(held),
            "held_out": len(held),
        },
    }

    offline = {}
    for name, weights in (("original", ORIGINAL), ("gain", GAIN)):
        offline[name] = curve(ranked(held, weights, None))
        offline[f"{name}_quota6"] = curve(ranked(held, weights, 6))
    results["held_out_without_readiness"] = offline

    lists = {name: ranked(held, weights, None)[:60] for name, weights in (("original", ORIGINAL), ("gain", GAIN))}
    readiness = in_subprocess(
        {"mode": "readiness", "mentions": sorted({r["mention"] for v in lists.values() for r in v})}
    )
    ready_curves = {}
    for name, order in lists.items():
        ready = [row for row in order if readiness.get(row["mention"]) == "repair_ready"]
        ready_curves[name] = {"repair_ready_of_top60": len(ready), "curve": curve(ready)}
    results["held_out_ready_first"] = ready_curves

    live = {}
    for weights, per_type in (("original", 6), ("original", 9), ("gain", 6), ("gain", 9)):
        shortlist = in_subprocess({"mode": "live", "weights": weights, "per_type": per_type})
        visible = [task for task in shortlist if task["readiness"] == "repair_ready"]
        summary = {"materialized": len(shortlist), "visible": len(visible)}
        for split in ("development", "held_out"):
            subset = [
                by_mention[t["mention"]]
                for t in visible
                if t["mention"] in by_mention and by_mention[t["mention"]]["split"] == split
            ]
            summary[split] = {
                "tasks": len(subset),
                "net": sum(r["net"] for r in subset),
                "hurt": sum(r["hurt"] for r in subset),
            }
        live[f"{weights}_{per_type}_per_type"] = {**summary, "shortlist": shortlist}
    results["live_recommended"] = live

    (HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps({k: v for k, v in results.items() if k != "live_recommended"}, indent=1))
    for name, value in live.items():
        print(name, {k: v for k, v in value.items() if k != "shortlist"})


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        payload = json.loads(sys.argv[2])
        if payload["mode"] == "readiness":
            output = readiness_worker(payload["mentions"])
        else:
            output = live_worker(payload["weights"], payload["per_type"])
        print(json.dumps(output))
    else:
        main()
