"""Final study: agreement between the two independent reviewers and the resolved references (protocol.json `references`).

    cd backend && .venv/bin/python -I scripts/eurovis/final_study/score_references.py

Reads references/reviewer_A/ and reviewer_B/ (R1 text, R2 tables), and references/resolution/<sheet>.csv for the items
the reviewers disagreed on. Reports per sheet: rows filled by each reviewer, Cohen's kappa and percent agreement on the
categorical answer (a QID, none / not_established, undecidable) BEFORE resolution, and the disagreeing items. A sheet is
`complete` only when both reviewers filled every row and every disagreement has a resolution; only then are its
resolved references written to references/resolved/ for the scoring and the simulation. Never fills a judgment.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import STUDY, SUMMARY  # noqa: E402

REFS = STUDY / "references"
SHEETS = {"R1": ("R1_text_referents.csv", "referent_is_none"), "R2": ("R2_table_referents.csv", "not_established")}
QID = re.compile(r"^Q[1-9][0-9]*$")


def read(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def yes(value: str | None) -> bool:
    return (value or "").strip().lower() in ("yes", "y", "true", "1")


def answer(row: dict, none_column: str) -> str | None:
    """The categorical answer of one row, or None when the row is not (validly) filled: exactly one of a QID, none, undecidable."""
    qid = (row.get("referent_qid") or "").strip().upper()
    chosen = [bool(qid), yes(row.get(none_column)), yes(row.get("undecidable"))]
    if sum(chosen) != 1 or (qid and not QID.match(qid)):
        return None
    return f"entity:{qid}" if qid else ("none" if chosen[1] else "undecidable")


def kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    ca, cb = Counter(a), Counter(b)
    expected = sum(ca[k] * cb[k] for k in set(a) | set(b)) / (n * n)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def score_sheet(sheet: str) -> dict:
    name, none_column = SHEETS[sheet]
    keys = json.loads((REFS / "keys" / f"{sheet}_items.json").read_text())
    rows = {r: {row["item"]: row for row in read(REFS / r / name)} for r in ("reviewer_A", "reviewer_B")}
    answers = {r: {item: answer(row, none_column) for item, row in rows[r].items()} for r in rows}
    filled = {r: sum(1 for item in keys if answers[r].get(item)) for r in rows}
    invalid = {r: sorted(item for item, row in rows[r].items() if any((row.get(c) or "").strip() for c in ("referent_qid", none_column, "undecidable")) and answers[r].get(item) is None) for r in rows}
    both = [item for item in keys if answers["reviewer_A"].get(item) and answers["reviewer_B"].get(item)]
    a = [answers["reviewer_A"][i] for i in both]
    b = [answers["reviewer_B"][i] for i in both]
    disagreements = [i for i in both if answers["reviewer_A"][i] != answers["reviewer_B"][i]]
    resolution = {row["item"]: row for row in read(REFS / "resolution" / name)}
    resolved_answers = {i: answer(resolution[i], none_column) for i in disagreements if i in resolution}
    unresolved = [i for i in disagreements if not resolved_answers.get(i)]
    complete = filled["reviewer_A"] == len(keys) and filled["reviewer_B"] == len(keys) and not unresolved and not any(invalid.values())
    status = "complete" if complete else ("not started" if not any(filled.values()) else "in progress")
    report = {"items": len(keys), "filled": filled, "invalid_rows": invalid, "status": status,
              "kappa_before_resolution": kappa(a, b) if both else None,
              "percent_agreement_before_resolution": (sum(x == y for x, y in zip(a, b, strict=True)) / len(both)) if both else None,
              "jointly_filled": len(both), "disagreements": len(disagreements), "unresolved": unresolved[:50],
              "answer_distribution": {"reviewer_A": dict(Counter(x.split(":")[0] for x in a)), "reviewer_B": dict(Counter(x.split(":")[0] for x in b))}}
    if complete:
        out = {}
        for item, key in keys.items():
            final = resolved_answers.get(item) or answers["reviewer_A"][item]
            reasons = [rows[r][item].get("reason", "").strip() for r in rows] + ([resolution[item].get("reason", "").strip()] if item in resolution else [])
            reference = final if final.startswith("entity:") else ("nil:" if (final == "none" and sheet == "R1") else ("not_established" if final == "none" else "undecidable"))
            out[key["occurrence_id"]] = {"reference": reference, "item": item, "case": key["case"], "reason": " / ".join(r for r in reasons if r),
                                        "resolved_by_discussion": item in resolution, **({"stratum": key["stratum"]} if "stratum" in key else {})}
        target = REFS / "resolved" / f"{sheet}_{'text' if sheet == 'R1' else 'table'}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"status": "complete", "sheet": sheet, "references": out}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        report["resolved_file"] = f"references/resolved/{target.name}"
    return report


def main() -> None:
    report = {sheet: score_sheet(sheet) for sheet in SHEETS}
    SUMMARY.mkdir(parents=True, exist_ok=True)
    (SUMMARY / "reference_agreement.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({s: {k: v[k] for k in ("status", "filled", "kappa_before_resolution", "disagreements")} for s, v in report.items()}, indent=1))


if __name__ == "__main__":
    main()
