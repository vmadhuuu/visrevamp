"""Final study: check and install the sheets the independent reviewers return, and draft the resolution sheets.

    cd backend
    .venv/bin/python -I scripts/eurovis/final_study/reviewer_returns.py check   A <folder-with-returned-csvs>
    .venv/bin/python -I scripts/eurovis/final_study/reviewer_returns.py install A <folder-with-returned-csvs>
    .venv/bin/python -I scripts/eurovis/final_study/reviewer_returns.py resolution-template

`check` validates a returned folder without writing anything. It never prints a judgment, only counts and item ids.
  - Both CSVs must be present, with the original columns and exactly the original items.
  - Each row needs exactly one valid answer (the scorer's own rule), plus a `confidence` of high/low and a `reason`.
  - A UTF-8 byte-order mark (Excel's "CSV UTF-8") is accepted.
  - An edited context column is reported as a warning: the scorer reads only `item` and the answer columns.
`install` runs `check`, and copies the files into references/reviewer_<X>/ only when every row is valid.
  - The byte-order mark is stripped; everything else is kept byte for byte.
  - It refuses to overwrite a sheet that already holds judgments: returned sheets are frozen.
`resolution-template`, after both reviewers are installed, writes distribution/resolution/<sheet>.csv.
  - Each file holds one row per item the reviewers disagree on, as the scorer counts them.
  - Each row has the item's context, both reviewers' answers and reasons, and empty answer columns for the joint
    answer.
  - The reviewers fill it together; the author saves it as references/resolution/<sheet>.csv.
No judgment is ever filled here, and nothing reads gold.
"""

from __future__ import annotations

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import STUDY  # noqa: E402
from score_references import SHEETS, answer  # noqa: E402

REFS = STUDY / "references"
OUT = STUDY / "distribution" / "resolution"
BOM = b"\xef\xbb\xbf"
CONTEXT = {"R1": ["convention", "subreddit", "thread_title", "comment_with_mention"], "R2": ["convention", "caption", "header", "rows_with_cell"]}


def blank_sheet(reviewer: str, filename: str) -> bytes:
    """The pristine blank sheet as distributed (the copy in references/ is replaced on install)."""
    with zipfile.ZipFile(STUDY / "distribution" / f"Convera_review_Reviewer_{reviewer}.zip") as archive:
        return archive.read(f"Reviewer_{reviewer}/{filename}")


def parse(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.removeprefix(BOM).decode("utf-8"), newline="")))


def check(reviewer: str, folder: Path) -> dict:
    report = {"reviewer": reviewer, "folder": str(folder), "ok": True, "sheets": {}}
    for sheet, (filename, none_column) in SHEETS.items():
        keys = json.loads((REFS / "keys" / f"{sheet}_items.json").read_text())
        blank = {r["item"]: r for r in parse(blank_sheet(reviewer, filename))}
        path = folder / filename
        entry: dict = {"file": str(path)}
        if not path.is_file():
            entry["error"] = "missing"
            report["ok"] = False
            report["sheets"][sheet] = entry
            continue
        data = path.read_bytes()
        try:
            rows = parse(data)
        except UnicodeDecodeError:
            entry["error"] = "not UTF-8: re-save as 'CSV UTF-8'"
            report["ok"] = False
            report["sheets"][sheet] = entry
            continue
        columns = list(rows[0]) if rows else []
        expected_columns = ["item", *CONTEXT[sheet], "referent_qid", none_column, "undecidable", "confidence", "reason"]
        items = [r.get("item", "") for r in rows]
        missing, extra = sorted(set(keys) - set(items)), sorted(set(items) - set(keys))
        duplicates = sorted({i for i in items if items.count(i) > 1})
        unanswered = sorted(r["item"] for r in rows if r.get("item") in keys and answer(r, none_column) is None)
        no_confidence = sorted(r["item"] for r in rows if r.get("item") in keys and (r.get("confidence") or "").strip().lower() not in ("high", "low"))
        no_reason = sorted(r["item"] for r in rows if r.get("item") in keys and not (r.get("reason") or "").strip())
        context_edited = sorted(r["item"] for r in rows if r.get("item") in blank and any(r.get(c) != blank[r["item"]][c] for c in CONTEXT[sheet]))
        entry |= {"byte_order_mark": data.startswith(BOM), "columns_ok": columns == expected_columns, "rows": len(rows), "missing_items": missing,
                  "unknown_items": extra, "duplicate_items": duplicates, "rows_without_one_valid_answer": unanswered,
                  "rows_without_confidence": no_confidence, "rows_without_reason": no_reason,
                  "warning_context_columns_edited": context_edited}
        entry["valid"] = entry["columns_ok"] and not (missing or extra or duplicates or unanswered or no_confidence or no_reason)
        report["ok"] &= entry["valid"]
        report["sheets"][sheet] = entry
    return report


def holds_judgments(path: Path, none_column: str) -> bool:
    return any(any((r.get(c) or "").strip() for c in ("referent_qid", none_column, "undecidable")) for r in parse(path.read_bytes()))


def install(reviewer: str, folder: Path) -> dict:
    report = check(reviewer, folder)
    if not report["ok"]:
        report["installed"] = False
        return report
    for filename, none_column in SHEETS.values():
        target = REFS / f"reviewer_{reviewer}" / filename
        if target.is_file() and holds_judgments(target, none_column):
            sys.exit(f"refusing: {target} already holds judgments (returned sheets are frozen)")
    for filename, _ in SHEETS.values():
        (REFS / f"reviewer_{reviewer}" / filename).write_bytes((folder / filename).read_bytes().removeprefix(BOM))
    report["installed"] = True
    return report


def resolution_template() -> dict:
    written = {}
    for sheet, (filename, none_column) in SHEETS.items():
        rows = {r: {row["item"]: row for row in parse((REFS / f"reviewer_{r}" / filename).read_bytes())} for r in ("A", "B")}
        keys = json.loads((REFS / "keys" / f"{sheet}_items.json").read_text())
        answers = {r: {i: answer(rows[r][i], none_column) for i in keys if i in rows[r]} for r in rows}
        if not all(answers[r].get(i) for r in rows for i in keys):
            sys.exit(f"{sheet}: both reviewers must be installed with every row valid first (run `check`)")
        disagreeing = [i for i in keys if answers["A"][i] != answers["B"][i]]
        columns = ["item", *CONTEXT[sheet], "reviewer_A_answer", "reviewer_A_reason", "reviewer_B_answer", "reviewer_B_reason",
                   "referent_qid", none_column, "undecidable", "confidence", "reason"]
        OUT.mkdir(parents=True, exist_ok=True)
        with (OUT / filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            for i in disagreeing:
                writer.writerow({"item": i, **{c: rows["A"][i][c] for c in CONTEXT[sheet]},
                                 "reviewer_A_answer": answers["A"][i], "reviewer_A_reason": rows["A"][i].get("reason", ""),
                                 "reviewer_B_answer": answers["B"][i], "reviewer_B_reason": rows["B"][i].get("reason", "")})
        written[sheet] = {"file": str((OUT / filename).relative_to(STUDY)), "disagreeing_items": len(disagreeing)}
    return written


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command in ("check", "install") and len(sys.argv) == 4 and sys.argv[2] in ("A", "B"):
        report = (check if command == "check" else install)(sys.argv[2], Path(sys.argv[3]).expanduser().resolve())
        print(json.dumps(report, indent=1))
        sys.exit(0 if report["ok"] else 1)
    if command == "resolution-template":
        print(json.dumps(resolution_template(), indent=1))
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
