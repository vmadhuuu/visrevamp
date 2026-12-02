"""Final study: the SINGLE-AUTHOR reference mode (amendment SA-1, 2026-11-23). It is a documented deviation from the
protocol's two independent reviewers.

    cd backend
    P=scripts/eurovis/final_study
    .venv/bin/python -I $P/single_author.py receive <R1_text_referents_review.csv> <R2_table_referents_review.csv>
    .venv/bin/python -I $P/single_author.py audit       # what the received files are; writes summary/reference_audit_single_author.json
    .venv/bin/python -I $P/single_author.py prepare     # the author-confirmation sheets (never overwrites author entries)
    .venv/bin/python -I $P/single_author.py resolve     # author sheets -> single-author-references/resolved/ (only rows the author decided)
    .venv/bin/python -I $P/single_author.py score       # 6.1 Table 1 on the confirmed references, else BLOCKED
    .venv/bin/python -I $P/single_author.py simulate    # 6.2 on confirmed R1 (asks P3 live for unrecorded keys), else BLOCKED
    .venv/bin/python -I $P/single_author.py plot        # Figure 1 from the simulation

**References.** They come from ONE person, the first author. The author adjudicates every item, assisted by
preliminary AI suggestions that the author received as `R*_referents_review.csv`.
- **Status.** An AI suggestion is NEVER a reference by itself. A row becomes a reference only when the author records an
  explicit `author_status`:
  - `confirmed`: adopt the AI's QID or no-link answer;
  - `corrected`: the author's own answer;
  - `undecidable`: genuinely undecidable, with a reason.
- **AI placeholders.** An AI "undecidable" placeholder can only be corrected or declared undecidable by the author.
- **No agreement statistics.** No Cohen's kappa or agreement statistic is computed: there is one adjudicator.
- **Everything else is unchanged.** These stay exactly as frozen in protocol.json:
  - the inference results (raw/predictions_*.jsonl);
  - the conditions, metrics and weights;
  - the bootstrap and the oracle policy.

  The scoring reuses score_fs.py and oracle_sim.py as they are; only the reference source and the output paths differ.
No benchmark gold is read, and no model is called, except P3 inside `simulate`, exactly as the frozen S3 condition
does.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import random
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[3])]
from fs_common import (  # noqa: E402
    PROTOCOL,
    RAW,
    RECORDINGS,
    STUDY,
    SUMMARY,
    read_jsonl,
    selection,
    write_jsonl,
)

SA = STUDY / "single-author-references"
FIGURES = STUDY / "figures"
PROCESS = "single_author_ai_assisted"
LABEL = "author-adjudicated references (one adjudicator, the first author, assisted by preliminary AI suggestions); not independent ground truth"
SHEETS: dict[str, dict[str, Any]] = {
    "R1": {"received": "R1_text_referents_review.csv", "sheet": "R1_author_confirmation.csv", "none": "referent_is_none", "items": 136,
           "context": ["convention", "subreddit", "thread_title", "comment_with_mention"], "resolved": "R1_text.json"},
    "R2": {"received": "R2_table_referents_review.csv", "sheet": "R2_author_confirmation.csv", "none": "not_established", "items": 91,
           "context": ["convention", "caption", "header", "rows_with_cell"], "resolved": "R2_table.json"},
}
QID = re.compile(r"^Q[1-9][0-9]*$")
BOM = b"\xef\xbb\xbf"
# Review instructions the AI appended to its reasons. They are removed (verbatim) when the AI reason is the only reason
# the oracle can give; the author's own reason, when written, always takes precedence.
BOILERPLATE = [
    " Needs author check; undecidable here means AI cannot safely assign a verified QID, not necessarily genuinely undecidable for a human.",
    "; inspect contextual qualifiers and alternative meanings before accepting.",
    " Human must inspect header and highlighted row; do not treat this as genuinely undecidable by the source.",
]
PLACEHOLDER_MARKS = ("not necessarily genuinely undecidable", "do not treat this as genuinely undecidable")
CHECK_MARKS = ("inspect", "verify", "check", "needs author")
STATUSES = ("confirmed", "corrected", "undecidable")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.removeprefix(BOM).decode("utf-8"), newline="")))


def yes(value: str | None) -> bool:
    return (value or "").strip().lower() in ("yes", "y", "true", "1")


def answer_of(row: dict, none_column: str) -> str | None:
    """The scorer's rule (score_references.answer): exactly one of a QID, none, undecidable; else None."""
    qid = (row.get("referent_qid") or "").strip().upper()
    chosen = [bool(qid), yes(row.get(none_column)), yes(row.get("undecidable"))]
    if sum(chosen) != 1 or (qid and not QID.match(qid)):
        return None
    return f"entity:{qid}" if qid else ("none" if chosen[1] else "undecidable")


def ai_flag(row: dict, answer: str | None) -> str:
    reason = (row.get("reason") or "").lower()
    if answer is None:
        return "invalid"
    if answer == "undecidable":
        return "ai_placeholder_undecidable" if any(m in reason for m in PLACEHOLDER_MARKS) else "ai_undecidable_unqualified"
    return "ai_suggestion_flagged_for_check" if any(m in reason for m in CHECK_MARKS) else "ai_suggestion_unflagged"


def strip_boilerplate(reason: str) -> str:
    for text in BOILERPLATE:
        reason = reason.replace(text, "." if text.startswith(";") else "")
    return reason.strip()


def keys_of(sheet: str) -> dict:
    return json.loads((STUDY / "references" / "keys" / f"{sheet}_items.json").read_text())


def blank_rows(sheet: str) -> dict[str, dict]:
    name = "R1_text_referents.csv" if sheet == "R1" else "R2_table_referents.csv"
    with zipfile.ZipFile(STUDY / "distribution" / "Convera_review_Reviewer_A.zip") as archive:  # the pristine blank sheet
        return {r["item"]: r for r in parse(archive.read(f"Reviewer_A/{name}"))}


def recorded_labels() -> dict[str, tuple[str, str | None]]:
    labels: dict[str, tuple[str, str | None]] = {}
    for path in sorted((RECORDINGS / "kg").glob("*.json")):
        kg = json.loads(path.read_text())
        for hits in kg.get("searches", {}).values():
            for h in hits:
                labels.setdefault(h["id"], (h.get("label"), h.get("description")))
        for q, f in kg.get("facts", {}).items():
            if f.get("label"):
                labels.setdefault(q, (f["label"], f.get("description")))
    return labels


# ---- receive / audit / prepare ---------------------------------------------------------------------------------------

def receive(r1: Path, r2: Path) -> dict:
    """Byte-identical copies of the received files with their provenance. The originals are only read."""
    target = SA / "received"
    target.mkdir(parents=True, exist_ok=True)
    out = {}
    for sheet, source in (("R1", r1), ("R2", r2)):
        dest = target / SHEETS[sheet]["received"]
        data = source.read_bytes()
        if dest.is_file() and dest.read_bytes() != data:
            sys.exit(f"refusing: {dest} exists with different content (received files are never replaced)")
        dest.write_bytes(data)
        out[sheet] = {"file": dest.name, "sha256": sha(data), "bytes": len(data), "source_path": str(source),
                      "source_modified": datetime.fromtimestamp(source.stat().st_mtime, UTC).isoformat()}
    meta = {"received_at": datetime.now(UTC).isoformat(), "files": out,
            "statement": "Prepared with AI-assisted suggestions for first-author review (the author's description). Not annotations from two "
                         "independent reviewers. No row in these files is marked as confirmed by the author."}
    (target / "RECEIVED.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def audit() -> dict:
    labels = recorded_labels()
    nouns = PROTOCOL["population"]["case_inputs_noun_concepts"]
    report: dict[str, Any] = {"reference_process": PROCESS, "author_confirmed_rows": 0, "sheets": {}}
    for sheet, spec in SHEETS.items():
        data = (SA / "received" / spec["received"]).read_bytes()
        rows = parse(data)
        keys, blank = keys_of(sheet), blank_rows(sheet)
        expected = ["item", *spec["context"], "referent_qid", spec["none"], "undecidable", "confidence", "reason"]
        answers = {r["item"]: answer_of(r, spec["none"]) for r in rows}
        flags = {r["item"]: ai_flag(r, answers[r["item"]]) for r in rows}
        qids = [a.removeprefix("entity:") for a in answers.values() if a and a.startswith("entity:")]
        entry: dict[str, Any] = {
            "file": spec["received"], "sha256": sha(data), "byte_order_mark": data.startswith(BOM), "rows": len(rows), "columns_match_sheet": list(rows[0]) == expected,
            "items_match_keys": sorted(answers) == sorted(keys), "context_columns_identical_to_blank_sheet": all(r[c] == blank[r["item"]][c] for r in rows for c in spec["context"]),
            "author_confirmation_column_present": any(c.lower().startswith("author") or "confirm" in c.lower() for c in rows[0]),
            "schema_valid_rows": sum(1 for a in answers.values() if a), "invalid_rows": sorted(i for i, a in answers.items() if a is None),
            "rows_missing_confidence": sorted(r["item"] for r in rows if (r.get("confidence") or "").strip().lower() not in ("high", "low")),
            "rows_missing_reason": sorted(r["item"] for r in rows if not (r.get("reason") or "").strip()),
            "ai_answer": dict(Counter((a or "invalid").split(":")[0] for a in answers.values())),
            "ai_confidence": dict(Counter((r.get("confidence") or "").strip() for r in rows)),
            "ai_flag": dict(Counter(flags.values())),
            "qids": {"distinct": len(set(qids)), "well_formed": all(QID.match(q) for q in qids),
                     "with_recorded_wikidata_label": sum(1 for q in set(qids) if q in labels),
                     "labels": {q: labels.get(q, (None, None))[0] for q in sorted(set(qids), key=lambda x: int(x[1:]))}},
            "status": {"author_confirmed": 0, "author_genuinely_undecidable": 0,
                       "awaiting_author_verification": len(rows),
                       "of_which_ai_answer_to_confirm": sum(1 for f in flags.values() if f.startswith("ai_suggestion")),
                       "of_which_ai_placeholder_undecidable": sum(1 for f in flags.values() if f == "ai_placeholder_undecidable")},
        }
        if sheet == "R1":
            concept = {i: nouns.get(keys[i]["case"].removeprefix("reddit-el-"), [None])[0] for i in keys}
            entity_rows = [i for i, a in answers.items() if a and a.startswith("entity:")]
            entry["structure"] = {
                "ai_qid_rows_equal_to_convention_general_concept": sum(1 for i in entity_rows if answers[i] == f"entity:{concept[i]}"),
                "ai_qid_rows": len(entity_rows),
                "ai_specific_entity_suggestions": sum(1 for i in entity_rows if answers[i] != f"entity:{concept[i]}"),
                "pronoun_rows_with_ai_answer": sum(1 for i in keys if keys[i]["case"] == "reddit-el-she" and answers[i] != "undecidable"),
                "note": "Every AI QID is the convention's named general concept; every specific-referent reading was left as an AI placeholder. "
                        "Scoring the AI answers as they stand would exclude exactly the occurrences where the conventions call for a specific "
                        "entity, so they cannot stand in for references.",
            }
        else:
            by_case: dict[str, Counter] = defaultdict(Counter)
            for i, a in answers.items():
                by_case[keys[i]["case"]][a or "invalid"] += 1
            entry["structure"] = {"ai_answer_by_convention": {c: dict(v) for c, v in sorted(by_case.items())},
                                  "not_established_used": sum(1 for a in answers.values() if a == "none"),
                                  "note": "All 28 cycling cells carry the AI suggestion cycle sport (Q2215841). It is the same target as B2's reusable "
                                          "proposal in case study B, which the author has seen. These rows need particularly careful independent "
                                          "checking; the table convention's other answer, not_established, was never suggested."}
        report["sheets"][sheet] = entry
    SUMMARY.mkdir(parents=True, exist_ok=True)
    (SUMMARY / "reference_audit_single_author.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def ai_display(answer: str | None, labels: dict) -> str:
    if answer is None:
        return "invalid"
    if answer == "undecidable":
        return "(no answer: AI could not assign one)"
    if answer == "none":
        return "no link / not established"
    q = answer.removeprefix("entity:")
    return f"{q} ({labels.get(q, (None,))[0] or 'label not recorded'})"


def prepare() -> dict:
    labels = recorded_labels()
    target = SA / "author_confirmation"
    target.mkdir(parents=True, exist_ok=True)
    out = {}
    for sheet, spec in SHEETS.items():
        path = target / spec["sheet"]
        if path.is_file() and any((r.get("author_status") or "").strip() for r in parse(path.read_bytes())):
            out[sheet] = {"file": str(path.relative_to(STUDY)), "written": False, "why": "it already holds author entries"}
            continue
        rows = parse((SA / "received" / spec["received"]).read_bytes())
        columns = ["item", *spec["context"], "ai_suggestion", "ai_confidence", "ai_reason", "author_status", "referent_qid", spec["none"], "author_reason"]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            for r in rows:
                writer.writerow({"item": r["item"], **{c: r[c] for c in spec["context"]}, "ai_suggestion": ai_display(answer_of(r, spec["none"]), labels),
                                 "ai_confidence": r.get("confidence", ""), "ai_reason": r.get("reason", "")})
        out[sheet] = {"file": str(path.relative_to(STUDY)), "written": True, "rows": len(rows)}
    return out


# ---- resolve ---------------------------------------------------------------------------------------------------------

def resolve_sheet(sheet: str, rows: list[dict], received: list[dict], keys: dict) -> dict:
    """One sheet's references from the author's decisions. A row without a valid author decision is not a reference."""
    spec = SHEETS[sheet]
    ai = {r["item"]: r for r in received}
    refs, problems, pending = {}, {}, []
    origins: Counter[str] = Counter()
    for row in rows:
        item = row["item"]
        status = (row.get("author_status") or "").strip().lower()
        if not status:
            pending.append(item)
            continue
        ai_answer = answer_of(ai[item], spec["none"])
        own = answer_of({"referent_qid": row.get("referent_qid", ""), spec["none"]: row.get(spec["none"], ""), "undecidable": ""}, spec["none"])
        filled = bool((row.get("referent_qid") or "").strip() or yes(row.get(spec["none"])))
        reason = (row.get("author_reason") or "").strip()
        if status not in STATUSES:
            problems[item] = f"author_status must be one of {STATUSES}"
            continue
        if status == "confirmed":
            if ai_answer in (None, "undecidable"):
                problems[item] = "nothing to confirm: the AI gave no answer (use corrected or undecidable)"
                continue
            if filled and own != ai_answer:
                problems[item] = "confirmed, but the answer columns differ from the AI suggestion (use corrected)"
                continue
            final, origin = ai_answer, "ai_suggestion_confirmed_by_author"
        elif status == "corrected":
            if own is None or own == "undecidable":
                problems[item] = "corrected needs exactly one of referent_qid (a valid QID) or the none column"
                continue
            final, origin = own, "author_answer"
        else:
            if filled:
                problems[item] = "undecidable takes no answer"
                continue
            if not reason:
                problems[item] = "undecidable needs author_reason"
                continue
            final, origin = "undecidable", "author_undecidable"
        if final.startswith("entity:"):
            reference = final
        elif final == "none":
            reference = "nil:" if sheet == "R1" else "not_established"
        else:
            reference = "undecidable"
        oracle_reason = reason or strip_boilerplate(ai[item].get("reason", ""))
        origins[origin] += 1
        refs[keys[item]["occurrence_id"]] = {"reference": reference, "item": item, "case": keys[item]["case"], "origin": origin, "reason": oracle_reason,
                                             "reason_origin": "author" if reason else "ai_suggestion", **({"stratum": keys[item]["stratum"]} if "stratum" in keys[item] else {})}
    complete = not pending and not problems and len(refs) == len(keys)
    return {"status": "complete" if complete else ("not started" if not refs and not problems else "incomplete"), "sheet": sheet,
            "reference_process": PROCESS, "label": LABEL, "agreement_statistics": "none (single adjudicator)",
            "counts": {"items": len(keys), "decided": len(refs), "pending": len(pending), "invalid": len(problems), **dict(origins),
                       "undecidable_excluded_from_denominators": sum(1 for v in refs.values() if v["reference"] == "undecidable")},
            "invalid_rows": problems, "pending_items": pending[:200], "references": refs if complete else {}}


def resolve() -> dict:
    out = {}
    target = SA / "resolved"
    target.mkdir(parents=True, exist_ok=True)
    for sheet, spec in SHEETS.items():
        path = SA / "author_confirmation" / spec["sheet"]
        rows = parse(path.read_bytes()) if path.is_file() else []
        received = parse((SA / "received" / spec["received"]).read_bytes())
        result = resolve_sheet(sheet, rows, received, keys_of(sheet))
        result["provenance"] = {"received_sha256": sha((SA / "received" / spec["received"]).read_bytes()),
                                "author_sheet_sha256": sha(path.read_bytes()) if path.is_file() else None, "resolved_at": datetime.now(UTC).isoformat()}
        (target / spec["resolved"]).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        out[sheet] = {k: result[k] for k in ("status", "counts")} | {"invalid_rows": len(result["invalid_rows"])}
    (SUMMARY / "reference_status_single_author.json").write_text(json.dumps(out, indent=1) + "\n")
    return out


def load_confirmed(sheet: str) -> dict[str, dict] | None:
    path = SA / "resolved" / SHEETS[sheet]["resolved"]
    if not path.is_file():
        return None
    data = json.loads(path.read_text())
    return data["references"] if data.get("status") == "complete" and data.get("reference_process") == PROCESS else None


# ---- 6.1 -------------------------------------------------------------------------------------------------------------

def wilson(k: float, n: float) -> list[float] | None:
    if not n:
        return None
    z, p = 1.959964, k / n
    centre, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def kinds_flagged() -> dict[str, str]:
    """occurrence -> fidelity verdict, for occurrences in a reading kind the fidelity check flagged (intent departure)."""
    out = {}
    for path in (RECORDINGS / "readings").glob("*.json"):
        intent = json.loads(path.read_text()).get("intent") or {}
        for kind in intent.get("kinds", []):
            verdict = (kind.get("fidelity") or {}).get("verdict")
            if verdict and verdict != "consistent":
                out |= dict.fromkeys(kind.get("occurrence_ids", []), verdict)
    return out


def related(a: str, b: str, facts: dict[str, dict]) -> bool:
    """A direct broader/narrower link between two entities in the recorded Wikidata facts (P31, P279, P361, P3450)."""
    for x, y in ((a, b), (b, a)):
        claims = (facts.get(x) or {}).get("claims") or {}
        if any(y in claims.get(p, []) for p in ("P31", "P279", "P361", "P3450")):
            return True
    return False


def failure_analysis(rows: list[dict], refs: dict[str, dict], weight: dict[str, float]) -> dict:
    import score_fs

    flagged = kinds_flagged()
    nouns = PROTOCOL["population"]["case_inputs_noun_concepts"]
    facts: dict[str, dict] = {}
    for path in (RECORDINGS / "kg").glob("*.json"):
        facts |= json.loads(path.read_text()).get("facts", {})
    base = score_fs.failure_categories(rows, refs)
    items = []
    for item in base["items"]:
        r = next(x for x in rows if x["occurrence_id"] == item["occurrence_id"])
        category = item["category"]
        ref, res = item["reference"], item["resulting"] or ""
        concept = nouns.get(r["case"].removeprefix("reddit-el-"), [None])[0]
        if r["occurrence_id"] in flagged:
            category = f"intent mismatch (reading kind flagged {flagged[r['occurrence_id']]})"
        elif ref.startswith("entity:") and res.startswith("entity:") and (
                (concept and f"entity:{concept}" in (ref, res)) or related(ref[7:], res[7:], facts)):
            category = "granularity mismatch (broader/narrower entity than the reference)"
        items.append(item | {"category": category, "weight": weight.get(item["occurrence_id"], 1.0)})
    counts: Counter[str] = Counter()
    weighted: dict[str, float] = defaultdict(float)
    for i in items:
        counts[i["category"]] += 1
        weighted[i["category"]] += i["weight"]
    return {"counts": dict(counts), "weighted": dict(weighted) if weight else None, "items": items,
            "rules": "score_fs.failure_categories (frozen), refined mechanically: an error inside a fidelity-flagged reading kind is an intent "
                     "mismatch; an entity-for-entity error where one side is the convention's general concept, or the two are directly linked "
                     "(P31/P279/P361/P3450) in the recorded Wikidata facts, is a granularity mismatch. 'incorrect abstention' covers withhold or "
                     "outside_scope on a wrong annotation (inappropriate abstention)."}


def score() -> dict:
    import score_fs

    refs1, refs2 = load_confirmed("R1"), load_confirmed("R2")
    conditions = {c: read_jsonl(RAW / f"predictions_{c}.jsonl") for c in ("B0", "B1", "B2")}
    weight = score_fs.table_weights()
    nouns = {r["occurrence_id"] for r in conditions["B1"]}
    text = {c: [r for r in rows if r.get("modality") == "text"] for c, rows in conditions.items() if c != "B1"}
    shared = {o for row in selection()["cases"] for o in row.get("thread_shared_with_earlier_case", [])}
    tables = {c: [r for r in rows if r.get("modality") == "table" and r["occurrence_id"] in weight] for c, rows in conditions.items() if c != "B1"}

    def blk(rows_by: dict, refs: dict | None, w: dict) -> dict:
        out = score_fs.block(rows_by, refs or {}, w)
        for entry in out.values():
            if "counts" in entry:
                c = entry["counts"]
                entry["fractions"] = {"repair_precision": [c.get("changed_correct", 0), c.get("changed", 0)],
                                      "error_correction_recall": [c.get("corrected", 0), c.get("baseline_wrong", 0)],
                                      "final_accuracy": [c.get("correct", 0), c.get("decidable", 0)], "harmful_changes": c.get("harmful", 0)}
            cov = entry["coverage"]
            if cov.get("n"):
                cov["wilson95"] = wilson(cov["k"], cov["n"])
            if refs is None and "reference_dependent" in entry:
                entry["reference_dependent"] = "BLOCKED: the author has not confirmed the references for this sheet (single-author mode)"
        return out

    report = {
        "reference_process": PROCESS, "label": LABEL, "agreement_statistics": "none (single adjudicator)",
        "reference_status": {s: json.loads((SA / "resolved" / SHEETS[s]["resolved"]).read_text())["status"] if (SA / "resolved" / SHEETS[s]["resolved"]).is_file() else "missing" for s in SHEETS},
        "text_all": blk(text, refs1, {}),
        "text_nouns_matched": blk({c: [r for r in rows if r["occurrence_id"] in nouns] for c, rows in conditions.items() if c != "B1"} | {"B1": conditions["B1"]}, refs1, {}),
        "text_thread_disjoint": blk({c: [r for r in rows if r["occurrence_id"] not in shared] for c, rows in text.items()}, refs1, {}),
        "tables_weighted": blk(tables, refs2, weight),
        "tables_sample_unweighted": blk(tables, refs2, {}),
        "tables_population_coverage": {c: score_fs.coverage([r for r in rows if r.get("modality") == "table"], c) for c, rows in conditions.items() if c != "B1"},
        "failure_analysis_B2": {"text": failure_analysis(text["B2"], refs1, {}) if refs1 else "BLOCKED",
                                "tables": failure_analysis(tables["B2"], refs2, weight) if refs2 else "BLOCKED"},
        "notes": ["Undecidable references are excluded from every correctness denominator and counted.",
                  "Tables: inverse-inclusion-probability weights of the predeclared stratified sample (sample_design.json); numerators and "
                  "denominators of weighted rows are weighted counts; tables_sample_unweighted gives the raw sample counts.",
                  "Intervals: cluster bootstrap over conventions, 2000 resamples, seed 20261121 (score_fs.bootstrap, unchanged); coverage: Wilson.",
                  "Benchmark agreement is reported separately (summary/benchmark_agreement.json) and is not correctness under the convention."],
    }
    (SUMMARY / "table1_single_author.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    write_table(report)
    return {k: report[k] for k in ("reference_status",)} | {"written": "summary/table1_single_author.json, figures/table1_semantic_repair_quality.{md,tex}"}


def _cell(entry: dict, metric: str, digits: int = 2) -> str:
    if "fractions" not in entry:
        return "BLOCKED"
    k, n = entry["fractions"][metric]
    value = entry.get(metric)
    ci = (entry.get("ci95_cluster_bootstrap") or {}).get(metric)
    if value is None:
        return f"— ({k:g}/{n:g})"
    return f"{value:.{digits}f} ({k:g}/{n:g})" + (f" [{ci[0]:.2f}, {ci[1]:.2f}]" if ci else "")


def write_table(report: dict) -> None:
    names = {"B0": "Existing annotations (B0)", "B1": "Fixed-target convention (B1)", "B2": "Convera automatic (B2)"}
    blocks = [("Text, all conventions", "text_all", ["B0", "B2"]), ("Text, noun conventions (matched)", "text_nouns_matched", ["B0", "B1", "B2"]),
              ("Tables, stratified sample (weighted)", "tables_weighted", ["B0", "B2"])]
    md = ["| Method | Repair precision | Error-correction recall | Final accuracy | Harmful changes | Coverage |", "|---|---|---|---|---|---|"]
    tex = [r"\begin{tabular}{lccccc}", r"\toprule", r"Method & Repair prec. & Error-corr. recall & Final acc. & Harmful & Coverage \\", r"\midrule"]
    for title, key, conds in blocks:
        n = report[key]["B2"]["occurrences"]
        size = f"sample n = {n} of {report['tables_population_coverage']['B2']['n']} cells" if key == "tables_weighted" else f"n = {n}"
        md.append(f"| **{title}** ({size}) | | | | | |")
        tex.append(rf"\multicolumn{{6}}{{l}}{{\textit{{{title}}} ({size})}} \\")
        for c in conds:
            e = report[key][c]
            cov = report["tables_population_coverage"][c] if key == "tables_weighted" else e["coverage"]
            coverage = "n/a" if cov.get("resolved") is None else f"{cov['resolved']:.2f} ({cov['k']}/{cov['n']})"
            harmful = f"{e['fractions']['harmful_changes']:g}" if "fractions" in e else "BLOCKED"
            if c == "B0":
                cells = ["—", "—", _cell(e, "final_accuracy"), "—", coverage]
            else:
                cells = [_cell(e, "repair_precision"), _cell(e, "error_correction_recall"), _cell(e, "final_accuracy"), harmful, coverage]
            md.append(f"| {names[c]} | " + " | ".join(cells) + " |")
            tex.append(f"{names[c]} & " + " & ".join(x.replace("[", "{[}").replace("]", "{]}") for x in cells) + r" \\")
    tex += [r"\bottomrule", r"\end{tabular}"]
    status = report["reference_status"]
    caption = (f"Semantic repair quality against {LABEL}. Reference status: R1 text {status['R1']}, R2 tables {status['R2']}. "
               "Values: estimate (numerator/denominator) [95% convention-cluster bootstrap]. Undecidable references excluded. "
               "Tables weighted by inverse inclusion probability. Coverage counts affirmative decisions (keep, set entity, set NIL); for tables it is measured on all 257 cells.")
    FIGURES.mkdir(exist_ok=True)
    (FIGURES / "table1_semantic_repair_quality.md").write_text("# Table 1: Semantic repair quality\n\n" + "\n".join(md) + "\n\n" + caption + "\n")
    (FIGURES / "table1_semantic_repair_quality.tex").write_text("% " + caption + "\n" + "\n".join(tex) + "\n")


# ---- 6.2 -------------------------------------------------------------------------------------------------------------

def curve_bootstrap(per_condition: dict[str, dict[str, list[list[float]]]], case_of: dict[str, str], conditions: list[str], budgets: list[int],
                    resamples: int = 2000, seed: int = 20261121) -> dict:
    """Protocol 6.2 uncertainty: the seed-averaged curve per occurrence (fraction of seeds in which it is correct at each
    budget), resampled by convention (cluster bootstrap). Also paired differences between conditions and ALC."""
    def alc(points: list[float]) -> float:  # oracle_sim.alc's trapezoid, over the budgets given
        area = sum((budgets[i + 1] - budgets[i]) * (points[i] + points[i + 1]) / 2 for i in range(len(budgets) - 1))
        return area / (budgets[-1] - budgets[0])

    occ = sorted(next(iter(per_condition.values())))
    by_case: dict[str, list[str]] = defaultdict(list)
    for o in occ:
        by_case[case_of[o]].append(o)
    cases = sorted(by_case)

    def curve(cond: str, sample: list[str]) -> list[float]:
        return [sum(sum(per_condition[cond][o][i]) / len(per_condition[cond][o][i]) for o in sample) / len(sample) for i in range(len(budgets))]

    point = {c: curve(c, occ) for c in conditions}
    rng = random.Random(seed)
    draws: dict[str, list[list[float]]] = defaultdict(list)
    pairs = [(a, b) for a in conditions for b in conditions if a < b]
    for _ in range(resamples):
        sample = [o for case in (rng.choice(cases) for _ in cases) for o in by_case[case]]
        curves = {c: curve(c, sample) for c in conditions}
        for c in conditions:
            draws[c].append(curves[c] + [alc(curves[c])])
        for a, b in pairs:
            draws[f"{a}-{b}"].append([x - y for x, y in zip(curves[a], curves[b], strict=True)] + [alc(curves[a]) - alc(curves[b])])

    def interval(values: list[list[float]]) -> list[list[float]]:
        cols = list(zip(*values, strict=True))
        return [[sorted(v)[int(0.025 * len(v))], sorted(v)[min(len(v) - 1, int(0.975 * len(v)))]] for v in cols]

    return {"resamples": resamples, "seed": seed, "clusters": len(cases), "budgets": budgets,
            "curves": {c: {"mean": point[c], "alc": alc(point[c]), "ci95": interval(draws[c])[:-1], "alc_ci95": interval(draws[c])[-1]} for c in conditions},
            "paired_differences": {f"{a}-{b}": {"mean": [x - y for x, y in zip(point[a], point[b], strict=True)], "alc": alc(point[a]) - alc(point[b]),
                                                "ci95": interval(draws[f"{a}-{b}"])[:-1], "alc_ci95": interval(draws[f"{a}-{b}"])[-1]} for a, b in pairs}}


def correctness_by_occurrence(runs: list, references: dict, pool: list[str], budgets: list[int]) -> dict[str, dict[str, list[list[float]]]]:
    """condition -> occurrence -> per budget, a 0/1 per seed (decidable references only)."""
    from oracle_sim import same

    out: dict[str, dict[str, list[list[float]]]] = defaultdict(lambda: defaultdict(lambda: [[] for _ in budgets]))
    for run in runs:
        for o in pool:
            if not references[o].decidable:
                continue
            for i, b in enumerate(budgets):
                out[run.condition][o][i].append(1.0 if same(run.snapshots[b][o], references[o].reference) else 0.0)
    return out


def simulate(args: list[str]) -> dict:
    import oracle_sim

    refs = load_confirmed("R1")
    conditions = (args[args.index("--conditions") + 1] if "--conditions" in args else "S1,S2,S3,S3_no_reason").split(",")
    seeds = list(range(1, (int(args[args.index("--seeds") + 1]) if "--seeds" in args else 25) + 1))
    if refs is None:
        status = {"status": "BLOCKED", "reason": "the author has not confirmed every R1 text reference (single-author-references/resolved/R1_text.json is not "
                  "complete); AI suggestions are never used as oracle answers", "conditions": conditions, "seeds": len(seeds), "budgets": oracle_sim.BUDGETS,
                  "accept_path_check": "summary/harness_accept_S3_synthetic.json"}
        (SUMMARY / "oracle_status_single_author.json").write_text(json.dumps(status, indent=1) + "\n")
        return status
    references = {o: oracle_sim.Answer(v["reference"], v.get("reason", "")) for o, v in refs.items()}
    b2 = {r["occurrence_id"]: r for r in read_jsonl(RAW / "predictions_B2.jsonl") if r["modality"] == "text"}
    pool = sorted(o for o in b2 if o in references)
    case_of = {o: b2[o]["case"] for o in pool}
    initial, baseline = {o: b2[o]["resulting"] for o in pool}, {o: b2[o]["baseline"] for o in pool}
    factory = None
    if any(c.startswith("S3") for c in conditions):
        from api_system import ApiSystem  # noqa: I001  (the real HTTP API on a temporary database)

        factory = ApiSystem.factory()
    runs = []
    for condition in conditions:
        for s in seeds:
            runs.append(oracle_sim.simulate(condition, s, pool, case_of, initial, baseline, references, factory))
        if condition in ("S1", "S2"):
            for s in seeds:
                runs.append(oracle_sim.simulate(f"{condition}_from_B0", s, pool, case_of, baseline, baseline, references, None))
        write_jsonl(RAW / f"oracle_steps_single_author_{condition}.jsonl", [st for r in runs if r.condition == condition for st in r.steps])
    summary = oracle_sim.summarize(runs, references, pool)
    for entry in summary.values():
        n = entry["propagated_changes"]
        entry["harmful_propagated_pct"] = entry["harmful_propagated"] / n if n else None
    primary = [c for c in conditions if c in ("S1", "S2", "S3", "S3_no_reason")]
    boot = curve_bootstrap(correctness_by_occurrence(runs, references, pool, oracle_sim.BUDGETS), case_of, primary, oracle_sim.BUDGETS)
    meta = {"reference_process": PROCESS, "label": LABEL, "pool": len(pool), "undecidable_in_pool": sum(1 for o in pool if not references[o].decidable),
            "not_a_user_study": True}
    (SUMMARY / "oracle_curves_single_author.json").write_text(json.dumps(meta | {"conditions": summary, "convention_bootstrap": boot}, indent=1) + "\n")
    (SUMMARY / "oracle_refinements_single_author.json").write_text(json.dumps(meta | {"accounting": oracle_sim.refinement_accounting(runs, references)}, indent=1) + "\n")
    return {c: {"alc_mean": v["alc_mean"], "acc": v["accuracy_mean_by_budget"]} for c, v in summary.items()}


def plot() -> str:
    path = SUMMARY / "oracle_curves_single_author.json"
    if not path.is_file():
        return "BLOCKED: no single-author simulation output; Figure 1 is not drawn"
    return draw_fig1(json.loads(path.read_text()), FIGURES)


def draw_fig1(data: dict, out: Path) -> str:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    series = [("S3", "Convera-guided refinement", "#2a78d6", "-", "o"), ("S2", "Fixed-scope propagation", "#eb6834", "--", "s"),
              ("S1", "Instance-only correction", "#1baf7a", ":", "^")]
    boot = data["convention_bootstrap"]
    budgets = boot["budgets"]
    fig, ax = plt.subplots(figsize=(3.5, 2.5), dpi=300)
    for key, name, color, style, marker in series:
        c = boot["curves"].get(key)
        if not c:
            continue
        lo, hi = [x[0] for x in c["ci95"]], [x[1] for x in c["ci95"]]
        ax.fill_between(budgets, lo, hi, color=color, alpha=0.14, linewidth=0)
        ax.plot(budgets, c["mean"], style, color=color, linewidth=1.6, marker=marker, markersize=3, label=f"{name} (ALC {c['alc']:.3f})")
    ax.set_xlabel("Oracle review budget (judgments)", fontsize=7)
    ax.set_ylabel("Final annotation accuracy", fontsize=7)
    ax.set_xticks(budgets)
    ax.tick_params(labelsize=6, length=2, color="#c3c2b7")
    ax.grid(axis="y", color="#e8e7e1", linewidth=0.5)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(fontsize=5.5, frameon=False, loc="lower right")
    n = data["pool"] - data.get("undecidable_in_pool", 0)
    seeds = next(iter(data["conditions"].values()))["seeds"]
    ax.set_title(f"n = {n} decidable text occurrences (author-adjudicated), {seeds} seeds\nbands: 95% convention-cluster bootstrap", fontsize=5.5, color="#5f5e5a")
    out.mkdir(exist_ok=True)
    fig.tight_layout()
    fig.savefig(out / "fig1_accuracy_vs_budget.pdf")
    fig.savefig(out / "fig1_accuracy_vs_budget.png")
    plt.close(fig)
    return f"wrote {out / 'fig1_accuracy_vs_budget.pdf'}"


def main() -> None:
    args = sys.argv[1:]
    command = args[0] if args else ""
    if command == "receive" and len(args) == 3:
        result: Any = receive(Path(args[1]).expanduser(), Path(args[2]).expanduser())
    elif command == "audit":
        result = audit()
        result = {s: {"rows": e["rows"], "ai_answer": e["ai_answer"], "ai_flag": e["ai_flag"], "status": e["status"]} for s, e in result["sheets"].items()}
    elif command == "prepare":
        result = prepare()
    elif command == "resolve":
        result = resolve()
    elif command == "score":
        result = score()
    elif command == "simulate":
        result = simulate(args[1:])
    elif command == "plot":
        result = plot()
    else:
        sys.exit(__doc__)
    print(json.dumps(result, indent=1, default=str))
    assert "app.evaluation.reference_gold" not in sys.modules


if __name__ == "__main__":
    main()
