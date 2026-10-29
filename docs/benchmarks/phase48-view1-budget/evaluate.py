"""Replay View 1's saved Recommended order over frozen HarmonyGNN outcomes.

Run with backend/.venv/bin/python. This reads the workspace SQLite database and
the Phase 47 artifact; it does not create opportunities or apply repairs.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND))

from app.annotations.grouping import normalize_surface
from app.db.models import RepairOpportunity, RiskRegion
from app.real_data.discovery import (
    _mammo_specs,
    _select_mammo_review_specs,
    real_region_cache,
)

DB_PATH = BACKEND / "data/visrevamp.db"
PHASE47_PATH = ROOT / "docs/benchmarks/phase47-final/results.json"
BUDGETS = (2, 4, 6, 10, 15, 20, 30, 34, 36)


def outcome(mention: str, population: dict) -> dict[str, int | str | None]:
    entry = population.get(normalize_surface(mention))
    numbers = entry["harmony_r1"] if entry else {}
    helped = int(numbers.get("helped", 0))
    hurt = int(numbers.get("hurt", 0))
    return {
        "mention": mention,
        "population_key": normalize_surface(mention),
        "has_phase47_session": entry is not None,
        "split": entry.get("split") if entry else None,
        "changed": int(numbers.get("changed", 0)),
        "helped": helped,
        "hurt": hurt,
        "net": helped - hurt,
    }


def main() -> None:
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)
    phase47 = json.loads(PHASE47_PATH.read_text())
    baseline = phase47["baseline"]
    population = phase47["per_population"]
    total = int(baseline["total"])
    base_correct = int(baseline["correct"])
    assert (total, base_correct) == (84907, 64272)
    assert (
        sum(
            row["harmony_r1"]["helped"] - row["harmony_r1"]["hurt"]
            for row in population.values()
        )
        == 2969
    )

    # SQLite mode=ro makes the replay safe against accidental workspace writes.
    engine = create_engine(f"sqlite:///file:{DB_PATH}?mode=ro&uri=true")
    with Session(engine) as db:
        all_specs = _mammo_specs(db, curated=False)
        selected_specs = _select_mammo_review_specs(all_specs)
        _, _, prefix = real_region_cache(db, "mammotab25")
        persisted = db.execute(
            select(RepairOpportunity, RiskRegion)
            .join(RiskRegion, RepairOpportunity.source_risk_region_id == RiskRegion.id)
            .where(RiskRegion.id.like(f"{prefix}%"))
        ).all()
        persisted = [
            (opportunity, region)
            for opportunity, region in persisted
            if not (region.metadata_json or {}).get("explore_only")
        ]
        persisted.sort(
            key=lambda pair: (
                pair[0].readiness != "repair_ready",
                -float((pair[1].risk_signals or {}).get("review_priority", 0)),
                pair[0].id,
            )
        )
        selected_keys = {
            normalize_surface(row["raw_mention"]) for row in selected_specs
        }
        persisted_keys = {
            normalize_surface(pair[0].metadata_json["surface_value"])
            for pair in persisted
        }
        if selected_keys != persisted_keys:
            raise RuntimeError(
                "Persisted Recommended tasks differ from current View 1 selection"
            )

    eligible = []
    for spec in all_specs:
        item = outcome(spec["raw_mention"], population)
        item.update(
            priority_score=float(spec["priority_score"]),
            review_type=spec["review_situation"],
            occurrences=len(spec["member_target_ids"]),
            curated=item["population_key"] in selected_keys,
            **{
                f"component_{name}": float(value)
                for name, value in spec["priority_components"].items()
            },
        )
        eligible.append(item)
    if len({item["population_key"] for item in eligible}) != len(eligible):
        raise RuntimeError("Eligible mention keys are not unique")

    queue = []
    for opportunity, region in persisted:
        if opportunity.readiness != "repair_ready":
            continue  # ReviewQueueView filters this before displaying Recommended.
        item = outcome(opportunity.metadata_json["surface_value"], population)
        item.update(
            rank=len(queue) + 1,
            priority_score=float((region.risk_signals or {}).get("review_priority", 0)),
            review_type=opportunity.metadata_json.get("review_situation"),
        )
        queue.append(item)

    pool_net = sum(item["net"] for item in eligible)
    eligible_nets = [item["net"] for item in eligible]
    oracle_order = sorted((item["net"] for item in eligible), reverse=True)
    rng = random.Random(47)
    curve = []
    for budget in BUDGETS:
        opened = min(budget // 2, len(queue))
        prefix_rows = queue[:opened]
        helped = sum(item["helped"] for item in prefix_rows)
        hurt = sum(item["hurt"] for item in prefix_rows)
        changed = sum(item["changed"] for item in prefix_rows)
        net = helped - hurt
        correct = base_correct + net
        random_nets = sorted(
            sum(rng.sample(eligible_nets, opened)) for _ in range(20000)
        )
        curve.append(
            {
                "budget": budget,
                "judgments_used": 2 * opened,
                "tasks_opened": opened,
                "recorded_sessions": sum(
                    item["has_phase47_session"] for item in prefix_rows
                ),
                "changed": changed,
                "helped": helped,
                "hurt": hurt,
                "net": net,
                "correct": correct,
                "precision": correct / total,
                "recall": correct / total,
                "f1": correct / total,
                "delta_f1": net / total,
                "random_eligible_expected_net": opened * pool_net / len(eligible),
                "random_eligible_p05_net": random_nets[999],
                "random_eligible_p95_net": random_nets[18999],
                "random_eligible_fraction_at_least_queue": sum(
                    value >= net for value in random_nets
                )
                / len(random_nets),
                "random_curated_expected_net": opened
                * sum(row["net"] for row in queue)
                / len(queue),
                "eligible_oracle_net": sum(oracle_order[:opened]),
            }
        )

    result = {
        "method": "Retrospective View 1 Recommended replay over Phase 47 HarmonyGNN+R1 outcomes",
        "phase47_source": str(PHASE47_PATH.relative_to(ROOT)),
        "queue_source": str(DB_PATH.relative_to(ROOT)),
        "region_prefix": prefix,
        "corpus_targets": total,
        "baseline_correct": base_correct,
        "baseline_f1": base_correct / total,
        "eligible_task_count": len(eligible),
        "eligible_tasks_with_phase47_session": sum(
            item["has_phase47_session"] for item in eligible
        ),
        "eligible_net_available": pool_net,
        "curated_task_count": len(persisted),
        "recommended_repair_ready_count": len(queue),
        "queue": queue,
        "curve": curve,
    }
    (HERE / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    with (HERE / "eligible-tasks.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(eligible[0]))
        writer.writeheader()
        writer.writerows(eligible)
    print(
        f"Eligible tasks: {len(eligible)}; curated: {len(persisted)}; shown: {len(queue)}"
    )
    print("budget used opened helped hurt net F1 random-eligible-net oracle-net")
    for row in curve:
        print(
            f"{row['budget']:>6} {row['judgments_used']:>4} {row['tasks_opened']:>6} "
            f"{row['helped']:>6} {row['hurt']:>4} {row['net']:>3} "
            f"{row['f1']:.6f} {row['random_eligible_expected_net']:>8.2f} "
            f"{row['eligible_oracle_net']:>6}"
        )


if __name__ == "__main__":
    main()
