"""Final study: the held-out population, selected label-blind by the repository's own builders (protocol.json `population`).

Text: Reddit EL, build_text_dataset_fixtures.py's ranking, ranks 22-70, the protocol's `included` surfaces only. Tables:
MAmmoTab, build_table_dataset_fixtures.py's ranking, ranks 7-20. Each builder runs into a scratch directory; the cases
already in the repository must re-emit identically (a determinism check, display titles and provenance aside). Source-level
split: occurrences in a Reddit comment, or cells in a table, used by any earlier case are dropped (amendment 1; occurrences
whose THREAD an earlier case used are listed for the thread-disjoint sensitivity analysis); a case left with fewer
than 3 occurrences is dropped. Only the new case files and their withheld gold FILES are copied (gold is copied as a
file, never parsed here). Writes final-study/case_selection.json and dataset_manifest.json.

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/build_population.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
ROOT = BACKEND.parent
STUDY = ROOT / "evaluation" / "eurovis" / "final-study"
sys.path[:0] = [str(BACKEND), str(BACKEND / "scripts")]

import build_table_dataset_fixtures as table_builder  # noqa: E402
import build_text_dataset_fixtures as text_builder  # noqa: E402

PROTOCOL = json.loads((STUDY / "protocol.json").read_text())
FIXTURES, GOLD = text_builder.OUT, text_builder.GOLD
TABLE_RANKS = ["cycling", "buckingham", "johnson", "j2-league", "richmond", "c-rdoba", "victoria", "george-w-bush", "julianne-moore",
               "minnesota", "texas", "athletics", "winchester", "bolton"]


def comparable(path: Path) -> dict:
    case = json.loads(path.read_text())
    case.pop("provenance", None)
    for occurrence in case["occurrences"]:
        for prediction in occurrence.get("predictions", []):
            for candidate in prediction.get("candidates", []):
                for field in ("title", "description"):
                    (candidate.get("label") or {}).pop(field, None)
            for field in ("title", "description"):
                (prediction.get("label") or {}).pop(field, None)
    return case


FINAL = {f"reddit-el-{s}" for s in PROTOCOL["population"]["text"]["included"]} | {f"mammotab-{s}" for s in TABLE_RANKS}


def earlier_fixture_texts(prefix: str) -> list[dict]:
    """Every earlier case of the dataset: the current fixtures and every committed version in git history (this study's
    own cases, written by an earlier run of this script, excluded)."""
    out = [json.loads(p.read_text()) for p in FIXTURES.glob(f"{prefix}-*.json") if p.stem not in FINAL]
    log = subprocess.run(["git", "-C", str(ROOT), "log", "--all", "--pretty=format:%H", "--name-only", "--",
                          f"backend/app/reference_planner/fixtures/{prefix}-*.json"], capture_output=True, text=True, check=True).stdout
    commit = None
    for line in log.splitlines():
        if len(line) == 40 and " " not in line and "/" not in line:
            commit = line
        elif line.strip() and commit:
            shown = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{line.strip()}"], capture_output=True, text=True)
            if shown.returncode == 0:
                out.append(json.loads(shown.stdout))
    return out


def filter_case(path: Path, used: set[str], unit: str) -> tuple[dict, int]:
    case = json.loads(path.read_text())
    key = (lambda o: o["document_id"]) if unit == "comment" else (lambda o: (o.get("cell") or {}).get("table_id"))
    kept = [o for o in case["occurrences"] if key(o) not in used]
    dropped = len(case["occurrences"]) - len(kept)
    case["occurrences"] = kept
    if dropped:
        case.setdefault("provenance", {})["final_study_split"] = (f"{dropped} occurrence(s) dropped: their {unit} was used by an earlier case "
                                                                  "(source-level split, evaluation/eurovis/final-study/protocol.json)")
    return case, dropped


def copy_gold(source: Path, target: Path, kept: set[str]) -> None:
    """The withheld gold file, restricted BY KEY to the occurrences the case keeps (labels are neither read nor printed;
    tests/test_gold_isolation.py requires a gold file to cover only its case's occurrences)."""
    gold = json.loads(source.read_text(encoding="utf-8"))
    gold["occurrences"] = {oid: value for oid, value in gold["occurrences"].items() if oid in kept}
    target.write_text(json.dumps(gold, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def text_population(scratch: Path) -> tuple[list[dict], dict]:
    manifest_path = FIXTURES / "datasets" / "reddit-el.json"
    existing = [c for c in json.loads(manifest_path.read_text())["cases"] if c not in FINAL]
    (scratch / "fixtures" / "datasets").mkdir(parents=True)
    shutil.copy(manifest_path, scratch / "fixtures" / "datasets" / "reddit-el.json")
    text_builder.OUT, text_builder.GOLD = scratch / "fixtures", scratch / "gold"
    meta, items, inputs = text_builder.load_bundle(BACKEND / "data" / "external" / "reddit_el")
    emitted = text_builder.emit(meta, items, inputs, limit=70)
    text_builder.OUT, text_builder.GOLD = FIXTURES, GOLD
    drift = [c for c in existing if comparable(scratch / "fixtures" / f"{c}.json") != comparable(FIXTURES / f"{c}.json")]
    if drift or not set(existing) <= set(emitted):
        raise SystemExit(f"existing Reddit cases do not re-emit identically: {drift}")
    earlier = earlier_fixture_texts("reddit-el")
    used = {o["document_id"] for case in earlier for o in case["occurrences"]}
    used_threads = {o["features"].get("thread") for case in earlier for o in case["occurrences"]}
    included = [f"reddit-el-{s}" for s in PROTOCOL["population"]["text"]["included"]]
    missing = [c for c in included if c not in emitted]
    if missing:
        raise SystemExit(f"protocol surfaces not emitted by the builder's ranks 1-70: {missing}")
    rank = {c: i + 1 for i, c in enumerate(emitted)}
    rows = []
    for case_id in included:
        case, dropped = filter_case(scratch / "fixtures" / f"{case_id}.json", used, "comment")
        shared = sorted(o["id"] for o in case["occurrences"] if o["features"].get("thread") in used_threads)
        rows.append({"case": case_id, "rank": rank[case_id], "modality": "text", "occurrences": len(case["occurrences"]), "dropped_shared_source": dropped,
                     "thread_shared_with_earlier_case": shared,
                     "documents": len({o["document_id"] for o in case["occurrences"]}), "threads": len({o["features"].get("thread") for o in case["occurrences"]}),
                     "_case": case, "_gold": scratch / "gold" / f"{case_id}.json"})
    return rows, {"builder_inputs": inputs["inputs"], "existing_reemitted_identically": len(existing), "earlier_comments": len(used), "earlier_threads": len(used_threads)}


def table_population(scratch: Path) -> tuple[list[dict], dict]:
    manifest_path = FIXTURES / "datasets" / "mammotab.json"
    existing = [c for c in json.loads(manifest_path.read_text())["cases"] if c not in FINAL]
    (scratch / "fixtures" / "datasets").mkdir(parents=True)
    table_builder.OUT, table_builder.GOLD = scratch / "fixtures", scratch / "gold"
    table_builder.main(20)
    emitted = json.loads((scratch / "fixtures" / "datasets" / "mammotab.json").read_text())["cases"]
    drift = [c for c in existing if comparable(scratch / "fixtures" / f"{c}.json") != comparable(FIXTURES / f"{c}.json")]
    if drift or not set(existing) <= set(emitted):
        raise SystemExit(f"existing MAmmoTab cases do not re-emit identically: {drift}")
    used = {(o.get("cell") or {}).get("table_id") for case in earlier_fixture_texts("mammotab") for o in case["occurrences"]}
    rows = []
    for rank, surface in enumerate(TABLE_RANKS, start=7):
        case_id = f"mammotab-{surface}"
        if case_id not in emitted:
            raise SystemExit(f"{case_id} not emitted by the builder's top 20")
        case, dropped = filter_case(scratch / "fixtures" / f"{case_id}.json", used, "table")
        rows.append({"case": case_id, "rank": rank, "modality": "table", "occurrences": len(case["occurrences"]), "dropped_shared_source": dropped,
                     "tables": len({o["cell"]["table_id"] for o in case["occurrences"]}), "_case": case, "_gold": scratch / "gold" / f"{case_id}.json"})
    return rows, {"existing_reemitted_identically": len(existing), "earlier_tables": len(used)}


def main() -> None:
    scratch = Path(tempfile.mkdtemp(prefix="final-study-"))
    text_rows, text_meta = text_population(scratch / "text")
    table_rows, table_meta = table_population(scratch / "table")
    kept, dropped_cases = [], []
    for row in text_rows + table_rows:
        (kept if row["occurrences"] >= 3 else dropped_cases).append(row)
    for row in kept:
        case = row.pop("_case")
        (FIXTURES / f"{row['case']}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        copy_gold(row.pop("_gold"), GOLD / f"{row['case']}.json", {o["id"] for o in case["occurrences"]})
        row["fixture_sha256_16"] = sha16((FIXTURES / f"{row['case']}.json").read_text())
    for row in dropped_cases:
        row.pop("_case"), row.pop("_gold")
    for dataset, rows in (("reddit-el", [r for r in kept if r["modality"] == "text"]), ("mammotab", [r for r in kept if r["modality"] == "table"])):
        path = FIXTURES / "datasets" / f"{dataset}.json"
        manifest = json.loads(path.read_text())
        manifest["cases"] = sorted(set(manifest["cases"]) | {r["case"] for r in rows})
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    text = [r for r in kept if r["modality"] == "text"]
    table = [r for r in kept if r["modality"] == "table"]
    selection = {"rule": "protocol.json `population` (label-blind builder ranks; inclusion rules R1-R4; source-level split)", "text": text_meta, "table": table_meta,
                 "cases": kept, "dropped_cases_fewer_than_3": dropped_cases,
                 "totals": {"conventions": len(kept), "text_conventions": len(text), "table_conventions": len(table),
                            "occurrences": sum(r["occurrences"] for r in kept), "text_occurrences": sum(r["occurrences"] for r in text),
                            "table_cells": sum(r["occurrences"] for r in table), "dropped_shared_source": sum(r["dropped_shared_source"] for r in text_rows + table_rows)}}
    (STUDY / "case_selection.json").write_text(json.dumps(selection, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(selection["totals"]), "dropped cases:", [r["case"] for r in dropped_cases])
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
