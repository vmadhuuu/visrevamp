"""Revision 1: new held-out MAmmoTab populations (authentic, verified source headers), selected label-blind.

The three existing MAmmoTab cases are build_table_dataset_fixtures.py's top 3. The new held-out cases are the NEXT
populations of the same label-blind ranking (GRASP's own inconsistency x tables; verified headers only; gold never
ranks). Run into a scratch directory; the existing cases must re-emit identically (display titles from the label store
and provenance aside); only the new case files and their withheld gold are copied. The manifest keeps its
provider_inference field. No gold is read here.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

import build_table_dataset_fixtures as builder  # noqa: E402

NEW = int(sys.argv[1]) if len(sys.argv) > 1 else 3
FIXTURES, GOLD = builder.OUT, builder.GOLD
manifest_path = FIXTURES / "datasets" / "mammotab.json"
existing = json.loads(manifest_path.read_text())["cases"]
scratch = Path(tempfile.mkdtemp(prefix="revision1-mammotab-"))
(scratch / "fixtures" / "datasets").mkdir(parents=True)
builder.OUT, builder.GOLD = scratch / "fixtures", scratch / "gold"
builder.main(len(existing) + NEW)
emitted = json.loads((scratch / "fixtures" / "datasets" / "mammotab.json").read_text())["cases"]
old, new = [c for c in emitted if c in existing], [c for c in emitted if c not in existing]


def comparable(path: Path) -> dict:
    case = json.loads(path.read_text())
    case.pop("provenance", None)
    for occurrence in case["occurrences"]:
        for prediction in occurrence.get("predictions", []):
            for candidate in prediction.get("candidates", []):
                for field in ("title", "description"):
                    (candidate.get("label") or {}).pop(field, None)
            for field in ("title", "description"):
                prediction.get("label", {}).pop(field, None)
    return case


missing = sorted(set(existing) - set(old))
drift = [c for c in old if comparable(scratch / "fixtures" / f"{c}.json") != comparable(FIXTURES / f"{c}.json")]
print({"existing": existing, "re_emitted": old, "missing_from_top": missing, "drift": drift, "new": new})
if drift or missing:
    raise SystemExit("the existing populations are not re-emitted identically by the builder's top ranks; nothing copied")
for case_id in new:
    shutil.copy(scratch / "fixtures" / f"{case_id}.json", FIXTURES / f"{case_id}.json")
    shutil.copy(scratch / "gold" / f"{case_id}.json", GOLD / f"{case_id}.json")
manifest = json.loads(manifest_path.read_text())
manifest["cases"] = sorted(set(manifest["cases"]) | set(new))
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
out = BACKEND.parent / "evaluation" / "eurovis" / "revision1" / "selection_mammotab.json"
out.write_text(json.dumps({"rule": "build_table_dataset_fixtures.py label-blind ranking, populations after the existing 3", "new_cases": new}, indent=1) + "\n")
print("wrote", out)
