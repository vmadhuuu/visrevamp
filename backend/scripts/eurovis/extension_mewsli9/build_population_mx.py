"""Extension E-1 (Mewsli-9 English WikiNews): the held-out population, selected label-blind by the repository's own text
builder, with the final study's inclusion rules R1-R4 and source-level split (extension-mewsli9/protocol.json).

The builder (build_text_dataset_fixtures.py, unchanged) ranks every Mewsli-9 surface with >= 3 mentions by the ReFinED run's
own inconsistency and uncertainty; ranks 1-15 are the repository's existing Mewsli-9 cases (never sent to a provider, but
earlier fixtures, so excluded by R2). The protocol lists, for every rank 16-164, whether R1-R4 include it. Occurrences in an
article used by any earlier Mewsli-9 case are dropped; a case left with fewer than 3 occurrences is dropped. Gold is copied
as a file, restricted by key, never parsed here. Writes extension-mewsli9/case_selection.json.

    cd backend && .venv/bin/python -I scripts/eurovis/extension_mewsli9/build_population_mx.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
ROOT = BACKEND.parent
STUDY = ROOT / "evaluation" / "eurovis" / "final-study" / "extension-mewsli9"
sys.path[:0] = [str(BACKEND), str(BACKEND / "scripts"), str(BACKEND / "scripts" / "eurovis" / "final_study")]

import build_text_dataset_fixtures as text_builder  # noqa: E402
from build_population import comparable, copy_gold, earlier_fixture_texts, filter_case  # noqa: E402

PROTOCOL = json.loads((STUDY / "protocol.json").read_text())
FIXTURES, GOLD = text_builder.OUT, text_builder.GOLD
DATASET = "mewsli9-en"
BUNDLE = BACKEND / "data" / "external" / "mewsli9"


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def main() -> None:
    pop = PROTOCOL["population"]
    included = [f"{DATASET}-{s}" for s in pop["included"]]
    scratch = Path(tempfile.mkdtemp(prefix="ext-mewsli9-"))
    manifest_path = FIXTURES / "datasets" / f"{DATASET}.json"
    existing = [c for c in json.loads(manifest_path.read_text())["cases"] if c not in included]
    (scratch / "fixtures" / "datasets").mkdir(parents=True)
    shutil.copy(manifest_path, scratch / "fixtures" / "datasets" / f"{DATASET}.json")
    text_builder.OUT, text_builder.GOLD = scratch / "fixtures", scratch / "gold"
    meta, items, inputs = text_builder.load_bundle(BUNDLE)
    emitted = text_builder.emit(meta, items, inputs, limit=pop["builder_limit"])
    text_builder.OUT, text_builder.GOLD = FIXTURES, GOLD
    drift = [c for c in existing if comparable(scratch / "fixtures" / f"{c}.json") != comparable(FIXTURES / f"{c}.json")]
    if drift or not set(existing) <= set(emitted):
        raise SystemExit(f"existing Mewsli-9 cases do not re-emit identically: {drift}")
    rank = {c: i + 1 for i, c in enumerate(emitted)}
    decided = set(pop["included"]) | set(pop["excluded_with_rule"])
    undecided = [c.removeprefix(f"{DATASET}-") for c in emitted[15:] if c.removeprefix(f"{DATASET}-") not in decided]
    if undecided:
        raise SystemExit(f"ranks without a recorded R1-R4 decision: {undecided}")
    missing = [c for c in included if c not in emitted]
    if missing:
        raise SystemExit(f"protocol surfaces not emitted by the builder: {missing}")
    earlier = earlier_fixture_texts(DATASET)
    earlier = [c for c in earlier if c["id"] not in included]
    used = {o["document_id"] for case in earlier for o in case["occurrences"]}
    kept, dropped_cases = [], []
    for case_id in included:
        case, dropped = filter_case(scratch / "fixtures" / f"{case_id}.json", used, "comment")
        row = {"case": case_id, "rank": rank[case_id], "modality": "text", "occurrences": len(case["occurrences"]),
               "dropped_shared_source": dropped, "documents": len({o["document_id"] for o in case["occurrences"]}),
               "_case": case, "_gold": scratch / "gold" / f"{case_id}.json"}
        (kept if row["occurrences"] >= 3 else dropped_cases).append(row)
    for row in kept:
        case = row.pop("_case")
        (FIXTURES / f"{row['case']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        copy_gold(row.pop("_gold"), GOLD / f"{row['case']}.json", {o["id"] for o in case["occurrences"]})
        row["fixture_sha256_16"] = sha16((FIXTURES / f"{row['case']}.json").read_text())
    for row in dropped_cases:
        row.pop("_case"), row.pop("_gold")
    manifest = json.loads(manifest_path.read_text())
    manifest["cases"] = sorted(set(manifest["cases"]) | {r["case"] for r in kept})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    selection = {"rule": "extension-mewsli9/protocol.json `population` (label-blind builder ranks 16-164; R1-R4; article-level split)",
                 "text": {"builder_inputs": inputs["inputs"], "existing_reemitted_identically": len(existing), "earlier_articles": len(used),
                          "eligible_surfaces": len(emitted)},
                 "cases": kept, "dropped_cases_fewer_than_3": dropped_cases,
                 "totals": {"conventions": len(kept), "text_conventions": len(kept), "table_conventions": 0,
                            "occurrences": sum(r["occurrences"] for r in kept), "text_occurrences": sum(r["occurrences"] for r in kept),
                            "table_cells": 0,
                            "dropped_shared_source": sum(r["dropped_shared_source"] for r in kept + dropped_cases)}}
    selection["totals"]["documents"] = len({o["document_id"] for r in kept for o in json.loads((FIXTURES / f"{r['case']}.json").read_text())["occurrences"]})
    (STUDY / "case_selection.json").write_text(json.dumps(selection, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(selection["totals"]), "dropped cases:", [(r["case"], r["occurrences"]) for r in dropped_cases])
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
