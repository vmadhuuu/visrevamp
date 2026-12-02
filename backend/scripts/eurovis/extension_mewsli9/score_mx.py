"""Extension E-1: convention-relative Table 1 rows for Mewsli-9 from the author's sheet R3 (amendment SA-1 labelling).

    cd backend && .venv/bin/python -I scripts/eurovis/extension_mewsli9/score_mx.py

BLOCKED until every R3 row carries author_status `decided` (with exactly one of referent_qid / referent_is_none=yes) or
`undecidable` (with author_reason). The metric definitions, counting and convention-cluster bootstrap are score_fs.py's,
imported unchanged. Writes extension-mewsli9/summary/table1_mewsli9.json. Reads no benchmark gold.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ext  # noqa: E402,F401
import fs_common  # noqa: E402
from score_fs import bootstrap, counts, ratios  # noqa: E402

STUDY = fs_common.STUDY
SHEET = STUDY / "references" / "R3_mewsli9_author.csv"
LABEL = "author-adjudicated references (one adjudicator); not independent ground truth"


def load() -> tuple[dict[str, dict], list[str]]:
    keys = json.loads((STUDY / "references" / "keys" / "R3_keys.json").read_text())
    refs, problems = {}, []
    with SHEET.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            item, status = row["item"], (row.get("author_status") or "").strip().lower()
            qid, none = (row.get("referent_qid") or "").strip(), (row.get("referent_is_none") or "").strip().lower() in ("yes", "y", "true", "1")
            if status == "undecidable":
                if not (row.get("author_reason") or "").strip():
                    problems.append(f"{item}: undecidable needs author_reason")
                    continue
                ref = "undecidable"
            elif status == "decided":
                if bool(qid) == none or (qid and not re.fullmatch(r"Q\d+", qid)):
                    problems.append(f"{item}: give exactly one of referent_qid (Q-number) or referent_is_none=yes")
                    continue
                ref = f"entity:{qid}" if qid else "nil:"
            else:
                problems.append(f"{item}: no author decision")
                continue
            refs[keys[item]["occurrence_id"]] = {"reference": ref, "case": keys[item]["case"]}
    return refs, problems


def block(rows: list[dict], refs: dict) -> dict:
    c = counts(rows, refs, {})
    return {"counts": {k: int(v) for k, v in c.items()}, **ratios(c), "bootstrap95": bootstrap(rows, refs, {})}


def main() -> None:
    refs, problems = load()
    out: dict = {"label": LABEL, "items": len(refs) + len(problems), "decided_or_undecidable": len(refs), "problems": problems[:20]}
    if problems:
        out["status"] = f"BLOCKED: {len(problems)} of {out['items']} rows lack a valid author decision"
    else:
        cond = {c: fs_common.read_jsonl(fs_common.RAW / f"predictions_{c}.jsonl") for c in ("B0", "B1", "B2")}
        nouns = {r["occurrence_id"] for r in cond["B1"]}
        out["status"] = "complete"
        out["all"] = {c: block(rows, refs) for c, rows in cond.items() if c != "B1"}
        out["nouns_matched"] = {c: block([r for r in rows if r["occurrence_id"] in nouns], refs) for c, rows in cond.items()}
    (fs_common.SUMMARY / "table1_mewsli9.json").write_text(json.dumps(out, indent=1) + "\n")
    print(out["status"])


if __name__ == "__main__":
    main()
