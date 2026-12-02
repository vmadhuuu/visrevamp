"""Extension E-1: the author's reference sheet R3 (every Mewsli-9 extension occurrence), built after inference.

Single-author mode (amendment SA-1): the first author decides each item. Unlike R1/R2 there are no AI suggestions on this
sheet. It shows only the convention, the article title and the article text around the marked mention; never Convera's
output, the baseline or the benchmark link. Writes extension-mewsli9/references/R3_mewsli9_author.csv (never overwrites
a sheet that already holds an author decision) and keys/R3_keys.json (item -> occurrence id; not needed for deciding).

    cd backend && .venv/bin/python -I scripts/eurovis/extension_mewsli9/build_reference_sheet_mx.py
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ext  # noqa: E402,F401  (rebinds fs_common to the extension)
import fs_common  # noqa: E402

from app.reference_planner.cases import load_case  # noqa: E402

STUDY = fs_common.STUDY
OUT = STUDY / "references"
SHEET = OUT / "R3_mewsli9_author.csv"
COLUMNS = ["item", "convention", "article_title", "article_with_mention", "author_status", "referent_qid", "referent_is_none", "author_reason"]
WINDOW = 700


def excerpt(text: str, start: int, end: int) -> str:
    left = max(0, text.rfind("\n", 0, max(0, start - WINDOW)) + 1, start - WINDOW)
    right = min(len(text), end + WINDOW)
    body = text[left:start] + "[[" + text[start:end] + "]]" + text[end:right]
    return ("… " if left > 0 else "") + re.sub(r"\s+", " ", body).strip() + (" …" if right < len(text) else "")


def main() -> None:
    if SHEET.is_file():
        with SHEET.open(encoding="utf-8-sig") as f:
            if any((row.get("author_status") or "").strip() for row in csv.DictReader(f)):
                raise SystemExit(f"{SHEET} already holds author decisions; not overwritten")
    bundle = json.loads((fs_common.BACKEND / "data" / "external" / "mewsli9" / "bundle.json").read_text(encoding="utf-8"))
    documents = {d["id"]: d for d in bundle["documents"]}
    mentions = {m["id"]: m for m in bundle["mentions"]}
    conventions = json.loads((STUDY / "conventions.json").read_text())["cases"]
    rows, keys = [], {}
    for case_id in sorted(fs_common.cases()):
        for o in sorted(load_case(case_id).occurrences, key=lambda o: o.id):
            m = mentions[o.id]
            d = documents[m["document_id"]]
            item = f"M{len(rows) + 1:03d}"
            keys[item] = {"case": case_id, "occurrence_id": o.id}
            rows.append({"item": item, "convention": conventions[case_id]["convention"]["statement"], "article_title": d["title"],
                         "article_with_mention": excerpt(d["text"], m["start"], m["end"]), "author_status": "", "referent_qid": "",
                         "referent_is_none": "", "author_reason": ""})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "keys").mkdir(exist_ok=True)
    with SHEET.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    (OUT / "keys" / "R3_keys.json").write_text(json.dumps(keys, indent=1) + "\n")
    print({"items": len(rows), "sheet": str(SHEET)})
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
