"""Check candidate queue tasks through the live opportunity builder on a DB copy.

Run from backend/ with ``.venv/bin/python ../docs/benchmarks/phase50-priority-selector/check_readiness.py``.
The source database is opened read-only; all region and opportunity writes go to a
temporary SQLite backup. This is an exploratory diagnostic, not a queue change.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
SOURCE_DB = ROOT / "backend/data/visrevamp.db"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--heldout", action="store_true")
    parser.add_argument("--current", action="store_true")
    args = parser.parse_args()
    if args.current and not args.heldout:
        parser.error("--current requires --heldout")
    protocol = json.loads((HERE / "results.json").read_text())["full_protocol"]
    source = (
        "held_out_current_top60"
        if args.current
        else "held_out_top60"
        if args.heldout
        else "candidate"
    )
    candidate = protocol[source]
    wanted = {item["mention"] for item in candidate}
    with tempfile.TemporaryDirectory(
        prefix="visrevamp-priority-", dir="/private/tmp"
    ) as folder:
        backup_path = Path(folder) / "visrevamp.db"
        with (
            sqlite3.connect(f"file:{SOURCE_DB}?mode=ro", uri=True) as source,
            sqlite3.connect(backup_path) as target,
        ):
            source.backup(target)
        os.environ["DATABASE_URL"] = f"sqlite:///{backup_path}"
        from app.db.session import SessionLocal
        from app.real_data import discovery
        from app.real_data.opportunities import opportunity_summaries

        def select_candidate(eligible: list[dict]) -> list[dict]:
            lookup = {
                str(row["group_id"]).removeprefix("mention:"): row for row in eligible
            }
            missing = wanted - lookup.keys()
            if missing:
                raise ValueError(
                    f"Candidate tasks absent from eligible pool: {sorted(missing)}"
                )
            return [lookup[item["mention"]] for item in candidate]

        discovery._select_mammo_review_specs = select_candidate
        discovery.REVIEW_REGION_SEMANTICS_VERSION = (
            "cea-review-tasks-v6-phase50-readiness"
        )
        with SessionLocal() as db:
            summaries = opportunity_summaries(db, "mammotab25")

    by_mention = {
        discovery.normalize_surface(row["surface_mention"]): row for row in summaries
    }
    result = []
    for item in candidate:
        task = by_mention.get(item["mention"])
        if task is None:
            raise ValueError(f"No opportunity created for {item['mention']}")
        result.append(
            {
                **item,
                "readiness": task["readiness"],
                "readiness_reasons": task["readiness_reasons"],
                "context_group_count": task["context_group_count"],
            }
        )
    output_path = HERE / (
        "heldout-current-readiness.json"
        if args.current
        else "heldout-readiness.json"
        if args.heldout
        else "readiness.json"
    )
    output_path.write_text(json.dumps(result, indent=2) + "\n")
    for row in result:
        print(row["rank"], row["mention"], row["readiness"], row["readiness_reasons"])
    print("repair_ready", sum(row["readiness"] == "repair_ready" for row in result))
    if args.heldout:
        ready = [row for row in result if row["readiness"] == "repair_ready"]
        for k in (1, 2, 3, 5, 10, 17, 18):
            picked = ready[:k]
            print(
                "heldout_ready",
                k,
                "opened",
                len(picked),
                "recorded_net",
                sum(row["simulator_net"] for row in picked),
                "recorded_hurt",
                sum(row["simulator_hurt"] for row in picked),
                "probe_net",
                sum(row["probe_net"] for row in picked),
                "probe_hurt",
                sum(row["probe_hurt"] for row in picked),
            )


if __name__ == "__main__":
    main()
