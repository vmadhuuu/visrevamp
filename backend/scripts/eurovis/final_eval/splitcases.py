"""Final evaluation: derivation-only and test-only views of the two evaluation cases, for the HARNESS process only.

Test occurrences' source contexts must stay unseen until a revised interpretation is frozen (protocol.json →
conditions.held_out_rule). ConVera's preview reads every occurrence of a case, so refinement generation, preview and
acceptance run on `<case>--derivation`; an authorized (frozen) interpretation is then compiled on `<case>--test`. The
original reading (P1) is also proposed on the derivation view. Both views are written to a temporary copy of the fixture
folder, and `app.reference_planner.cases` is pointed at it in this process only: the product's fixtures are unchanged, and
no other process sees the split cases.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

from app.reference_planner import cases

EVAL = Path(__file__).resolve().parents[4] / "evaluation" / "eurovis" / "final-eval"
CASES = ["mewsli9-en-governor-eval", "mammotab-liberal-eval"]


def derivation(case_id: str) -> str:
    return f"{case_id}--derivation"


def test_view(case_id: str) -> str:
    return f"{case_id}--test"


def install() -> dict[str, dict[str, int]]:
    """Copy the fixtures to a temporary folder, add both views of each evaluation case to its dataset manifest, and point
    `cases` there. Returns the number of occurrences in each view."""
    splits = json.loads((EVAL / "population" / "splits.json").read_text())
    root = Path(tempfile.mkdtemp(prefix="final-eval-fixtures-"))
    shutil.copytree(cases.FIXTURES, root, dirs_exist_ok=True)
    counts: dict[str, dict[str, int]] = {}
    for case_id in CASES:
        case = json.loads((root / f"{case_id}.json").read_text())
        assignment = splits[case_id]["assignment"]
        views = {}
        for split, view_id in (("derivation", derivation(case_id)), ("test", test_view(case_id))):
            view = dict(case, id=view_id, occurrences=[o for o in case["occurrences"] if assignment[o["document_id"]] == split])
            (root / f"{view_id}.json").write_text(json.dumps(view, ensure_ascii=False) + "\n", encoding="utf-8")
            views[split] = len(view["occurrences"])
        counts[case_id] = views
        for manifest_path in (root / "datasets").glob("*.json"):
            manifest = json.loads(manifest_path.read_text())
            if case_id in manifest.get("cases", []):
                manifest["cases"] = sorted(set(manifest["cases"]) | {derivation(case_id), test_view(case_id)})
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cases.FIXTURES, cases.DATASETS = root, root / "datasets"
    cases.load_datasets.cache_clear()
    return counts
