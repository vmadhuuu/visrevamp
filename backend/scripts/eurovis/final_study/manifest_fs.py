"""Final study: dataset_manifest.json (datasets, licences, baselines, snapshot provenance, counts). No gold is read.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/manifest_fs.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[3])]
from fs_common import RECORDINGS, STUDY, selection  # noqa: E402

from app.reference_planner.cases import dataset_manifest  # noqa: E402


def main() -> None:
    sel = selection()
    out = {"_note": "Written from the repository's dataset manifests, case_selection.json and the recordings; no gold is read.", "datasets": {}, "cases": {}}
    for row in sel["cases"]:
        manifest = dataset_manifest(row["case"]) or {}
        out["datasets"].setdefault(manifest.get("id"), {k: manifest.get(k) for k in ("name", "modality", "task", "split", "license_note", "document_source", "provider_inference", "evaluation_withheld", "annotation_versions")})
        kg = RECORDINGS / "kg" / f"{row['case']}.json"
        snapshot = json.loads(kg.read_text()) if kg.is_file() else {}
        out["cases"][row["case"]] = {k: v for k, v in row.items() if k != "thread_shared_with_earlier_case"} | {
            "thread_shared_with_earlier_case": len(row.get("thread_shared_with_earlier_case", [])),
            "kg_snapshot": {"retrieved_at": snapshot.get("retrieved_at"), "entities": len(snapshot.get("facts", {})), "searches": len(snapshot.get("searches", {}))}}
    out["totals"] = sel["totals"] | {"thread_disjoint_text_occurrences": sel["totals"]["text_occurrences"] - sum(len(r.get("thread_shared_with_earlier_case", [])) for r in sel["cases"])}
    out["kg_source"] = "live Wikidata (wbgetentities, wbsearchentities, SPARQL) recorded per case during the single inference run; every number replays these snapshots"
    (STUDY / "dataset_manifest.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str) + "\n")
    print(json.dumps(out["totals"]))


if __name__ == "__main__":
    main()
