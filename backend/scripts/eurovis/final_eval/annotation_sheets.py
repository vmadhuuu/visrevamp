"""Final evaluation: the two human annotation sheets (Governor, Liberal) and a one-item-at-a-time review page.

    cd backend
    .venv/bin/python -I scripts/eurovis/final_eval/annotation_sheets.py build            # sheets + page (never overwrites decisions)
    .venv/bin/python -I scripts/eurovis/final_eval/annotation_sheets.py apply FILE.json  # the page's export -> the sheets
    .venv/bin/python -I scripts/eurovis/final_eval/annotation_sheets.py status           # counts, and agreement with the suggestions
    .venv/bin/python -I scripts/eurovis/final_eval/annotation_sheets.py batches DIR      # blind inputs for the AI annotators
    .venv/bin/python -I scripts/eurovis/final_eval/annotation_sheets.py suggestions DIR  # their outputs -> references/suggestions.json (once)

Reference method (protocol.json -> references): AI-suggested, author-confirmed. A blind AI annotator proposes a decision for
every row from exactly what the page shows; the author confirms or overrides every row, and the sheet holds only the
author's decision. Nothing is pre-filled: "Use suggestion" copies it into the form, and the author can change it.

What the annotator (human or AI) sees: the reference policy, the occurrence identifier, and the source context (the article
around the mention; the table rows around the cell, with only verified source headers and captions). Never shown: the
existing annotation (ReFinED / GRASP), the benchmark links (Mewsli / MAmmoTab CEA), Section 6.1 LLM-judge labels or any
ConVera output. Items are in a label-blind order (sha256 of the occurrence id).

Each item records what the occurrence DENOTES (a category and, where there is one, its Wikidata referent), not what the
annotation should be: the convention policy maps a reading to the expected annotation (protocol.json -> reference_policy),
so a policy decision does not require relabelling.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
FIXTURES = BACKEND / "app" / "reference_planner" / "fixtures"
EVAL = BACKEND.parent / "evaluation" / "eurovis" / "final-eval"
REFS = EVAL / "references"
QID = re.compile(r"^Q[1-9][0-9]*$")
SUGGESTIONS = REFS / "suggestions.json"
AUTHOR = ("category", "referent_qid", "referent_label", "reason_code", "author_reason")

# Decision categories and standardized reason codes (the author's reference policies, 2026-11-29). A row records the
# category, the Wikidata item where the category needs one, ONE reason code valid for that category, and an optional note.
SHEETS = {
    "governor": {
        "case": "mewsli9-en-governor-eval", "prefix": "G", "file": "R_governor.csv",
        "title": "Mewsli-9 · “governor” (news text)",
        "policy": ("Link to the jurisdiction-specific political office when the source establishes the jurisdiction, not to the named "
                   "officeholder. An office being sought (e.g. a campaign for governor of a state) counts as the office. The officeholder "
                   "may establish the jurisdiction through Wikidata only when the office Wikidata gives corresponds to that person AND to "
                   "the historical period the source describes. Generic uses link to the general concept. Governor-general, lieutenant "
                   "governor and non-political governors are outside this convention (not applicable). When a specific office is intended "
                   "but cannot be established from the evidence or the knowledge graph, withhold."),
        "policy_status": "FINAL (approved by the author 2026-11-29, with clarifications 1-3)",
        "categories": {
            "OFFICE": "a jurisdiction-specific political office the source establishes (e.g. Governor of Texas), held or sought: give the OFFICE's item, never the person's",
            "GENERIC": "the role of governor in general, no particular jurisdiction (links to the general concept; no item needed)",
            "WITHHOLD": "a specific office is intended, but its jurisdiction or its Wikidata item cannot be established",
            "NOT_APPLICABLE": "not the political office of governor: governor-general, lieutenant governor, a non-political governor, part of a name, another sense",
            "NO_LINK": "refers to nothing at all (rare)",
            "CANNOT_JUDGE": "you cannot tell from the source what is meant: say why",
        },
        "needs_qid": {"OFFICE"},
        "reasons": {
            "OFFICE": {"J_IN_PHRASE": "the jurisdiction is in the mention's own phrase (“Texas Governor”, “running for governor of New York”)",
                       "J_IN_ARTICLE": "the jurisdiction is established elsewhere in the article",
                       "J_VIA_HOLDER_KG": ("only the officeholder is named; Wikidata gives that person this office for the period the source "
                                           "describes (not merely some office they held at another time)")},
            "GENERIC": {"G_ROLE": "the role or office in general", "G_CLASS": "governors as a class (e.g. “governors met”)"},
            "WITHHOLD": {"W_NO_JURISDICTION": "the jurisdiction is not established", "W_AMBIGUOUS": "several jurisdictions remain possible",
                         "W_NO_KG_ITEM": "the office is established but has no Wikidata item"},
            "NOT_APPLICABLE": {"NA_NON_POLITICAL": "a non-political governor (e.g. a bank's or an institution's)",
                               "NA_OTHER_TITLE": "governor-general or lieutenant governor",
                               "NA_PART_OF_NAME": "part of a proper name", "NA_OTHER_SENSE": "another sense of the word"},
            "NO_LINK": {"N_NON_REFERENTIAL": "does not refer to anything"},
            "CANNOT_JUDGE": {"U_UNCLEAR": "the source does not let you decide (explain in the note)"},
        },
        "columns": ("item", "occurrence_id", "article_id", "article_title", "article_date", "mention_in_context"),
        "author": AUTHOR,
    },
    "liberal": {
        "case": "mammotab-liberal-eval", "prefix": "L", "file": "R_liberal.csv",
        "title": "MAmmoTab · “Liberal” (table cells)",
        "policy": ("Link to the party at the jurisdictional level the electoral context establishes: federal, provincial/state, or another "
                   "jurisdiction. A uniquely identifiable electoral district, or established membership of a legislature, counts as electoral "
                   "evidence when it corresponds to the relevant election or historical period. Geographic location alone does not "
                   "distinguish a federal from a provincial election. Missing headers stay missing; unsupported decisions are withheld."),
        "policy_status": "FINAL (approved by the author 2026-11-29, with clarification 4)",
        "categories": {
            "FEDERAL": "a national (federal) party: give its item (e.g. Liberal Party of Canada)",
            "PROVINCIAL_STATE": "a provincial or state party or a state division of a party: give its item",
            "OTHER_JURISDICTION": "a party of another jurisdiction or era (e.g. a historical or foreign Liberal Party): give its item",
            "WITHHOLD": "the electoral context does not establish the level, or the party has no Wikidata item",
            "NOT_APPLICABLE": "the cell is not a political party",
            "CANNOT_JUDGE": "you cannot tell from the table what is meant: say why",
        },
        "needs_qid": {"FEDERAL", "PROVINCIAL_STATE", "OTHER_JURISDICTION"},
        "reasons": {
            **{c: {"E_ELECTION_IN_TABLE": "the table names the election or legislature (a row or verified caption)",
                   "E_PARTY_FORM_IN_TABLE": "other cells name the party with its level (e.g. “WA Liberals”, “LPC”)",
                   "E_MEMBER_KG": "the member in the row is established (Wikidata) as a member of that legislature for the relevant election or period",
                   "E_DISTRICT_UNIQUE": ("the electoral district is uniquely identifiable at one level for the relevant election or period "
                                         "(a place name alone is not enough)")}
               for c in ("FEDERAL", "PROVINCIAL_STATE", "OTHER_JURISDICTION")},
            "WITHHOLD": {"W_GEOGRAPHY_ONLY": "only places are given (no unique district, no established membership): not enough to tell the level",
                         "W_NO_ELECTORAL_CONTEXT": "no electoral context in the shown rows", "W_NO_KG_ITEM": "the party has no Wikidata item"},
            "NOT_APPLICABLE": {"NA_NOT_A_PARTY": "not a party (e.g. an ideology or another column's value)"},
            "CANNOT_JUDGE": {"U_UNCLEAR": "the table does not let you decide (explain in the note)"},
        },
        "columns": ("item", "occurrence_id", "table_id", "caption_verified", "headers_verified", "rows_with_cell"),
        "author": AUTHOR,
    },
}


def _order(occurrence_id: str) -> str:
    return hashlib.sha256(occurrence_id.encode()).hexdigest()


def _bundle_documents() -> dict[str, dict]:
    bundle = json.loads((BACKEND / "data" / "external" / "mewsli9-governor" / "bundle.json").read_text())
    return {d["id"]: d for d in bundle["documents"]}, {m["id"]: m for m in bundle["mentions"]}


def _article_date(text: str) -> str:
    first = text.strip().splitlines()[0] if text.strip() else ""
    return first if re.search(r"\b(19|20)\d\d\b", first) and len(first) < 40 else ""


def governor_rows() -> tuple[list[dict], dict[str, str]]:
    case = json.loads((FIXTURES / "mewsli9-en-governor-eval.json").read_text())
    documents, mentions = _bundle_documents()
    rows, articles = [], {}
    for o in sorted(case["occurrences"], key=lambda o: _order(o["id"])):
        doc, m = documents[o["document_id"]], mentions[o["id"]]
        text, a, z = doc["text"], m["start"], m["end"]
        left, right = text[max(0, a - 450):a], text[z:z + 450]
        left = left.split(" ", 1)[-1] if a > 450 else left
        right = right.rsplit(" ", 1)[0] if z + 450 < len(text) else right
        rows.append({"occurrence_id": o["id"], "article_id": o["document_id"].removeprefix("mewsli:"), "article_title": doc["title"],
                     "article_date": _article_date(text), "mention_in_context": re.sub(r"[ \t]+", " ", f"{left}[[{text[a:z]}]]{right}").strip()})
        articles[o["document_id"].removeprefix("mewsli:")] = text
    return rows, articles


def liberal_rows() -> list[dict]:
    case = json.loads((FIXTURES / "mammotab-liberal-eval.json").read_text())
    rows = []
    for o in sorted(case["occurrences"], key=lambda o: _order(o["id"])):
        cell = o["cell"]
        headers = " | ".join(h if h else "[header not verified]" for h in cell["headers"])
        lines = []
        for i, values in enumerate(cell["rows"]):
            here = i == cell["target_row_offset"]
            shown = [f"[[{v}]]" if here and j == cell["column_index"] else v for j, v in enumerate(values)]
            lines.append(("→ " if here else "  ") + " | ".join(shown))
        rows.append({"occurrence_id": o["id"], "table_id": cell["table_id"], "caption_verified": cell.get("caption") or "[no verified caption]",
                     "headers_verified": headers, "rows_with_cell": "\n".join(lines)})
    return rows


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write(path: Path, fields: tuple[str, ...], rows: list[dict]) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(fields))
    writer.writeheader()
    writer.writerows(rows)
    path.write_bytes(buffer.getvalue().encode("utf-8"))


def build() -> dict:
    REFS.mkdir(parents=True, exist_ok=True)
    conventions = json.loads((EVAL / "conventions_draft.json").read_text())
    governor, articles = governor_rows()
    made = {"governor": governor, "liberal": liberal_rows()}
    page_items, report = [], {}
    for name, spec in SHEETS.items():
        path = REFS / spec["file"]
        prior = {r["occurrence_id"]: r for r in _read(path)} if path.is_file() else {}
        fields = spec["columns"] + spec["author"]
        rows = []
        for index, row in enumerate(made[name], 1):
            kept = {k: prior.get(row["occurrence_id"], {}).get(k, "") for k in spec["author"]}  # author decisions are never overwritten
            rows.append({"item": f"{spec['prefix']}{index:03d}", **row, **kept})
        _write(path, fields, rows)
        report[name] = {"items": len(rows), "decided": sum(1 for r in rows if r["category"])}
        for r in rows:
            page_items.append({"sheet": name, **{k: r[k] for k in spec["columns"]}})
    del conventions  # the sheets show the author's REFERENCE policy, not the computational convention
    suggestions = json.loads(SUGGESTIONS.read_text())["suggestions"] if SUGGESTIONS.is_file() else {}
    data = {"sheets": {n: {"title": s["title"], "categories": s["categories"], "needs_qid": sorted(s["needs_qid"]),
                           "reasons": s["reasons"], "policy": s["policy"]}
                       for n, s in SHEETS.items()},
            "items": page_items, "articles": articles, "suggestions": suggestions}
    html = PAGE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
    # Blindness by construction: an item carries only its sheet's context columns, never a label of any kind.
    allowed = {n: set(s["columns"]) | {"sheet"} for n, s in SHEETS.items()}
    assert all(set(i) <= allowed[i["sheet"]] for i in page_items), "a page item carries more than its context"
    (REFS / "review.html").write_text(html, encoding="utf-8")
    return {"written": [str(REFS / s["file"]) for s in SHEETS.values()] + [str(REFS / "review.html")], **report}


def validate(name: str, row: dict) -> str | None:
    spec, category = SHEETS[name], (row.get("category") or "").strip()
    if not category:
        return None
    if category not in spec["categories"]:
        return f"unknown category {category!r}"
    qid = (row.get("referent_qid") or "").strip()
    if category in spec["needs_qid"] and not QID.match(qid):
        return f"{category} needs a Wikidata item (Q-number)"
    if category not in spec["needs_qid"] and qid:
        return f"{category} takes no Wikidata item (the policy decides its outcome)"
    code = (row.get("reason_code") or "").strip()
    if code not in spec["reasons"][category]:
        return f"{category} needs one reason code of: {', '.join(spec['reasons'][category])}"
    if category == "CANNOT_JUDGE" and not (row.get("author_reason") or "").strip():
        return "CANNOT_JUDGE needs a note"
    return None


def apply(path: Path, replace: bool = False, dry_run: bool = False) -> dict:
    decisions = json.loads(path.read_text())
    out = {}
    for name, spec in SHEETS.items():
        sheet = REFS / spec["file"]
        rows = _read(sheet)
        by_item = {r["item"]: r for r in rows}
        written = skipped = 0
        for d in decisions.get("decisions", []):
            if d.get("sheet") != name or d.get("item") not in by_item:
                continue
            row = by_item[d["item"]]
            new = {"category": d.get("category", ""), "referent_qid": (d.get("qid") or "").strip(), "referent_label": (d.get("label") or "").strip(),
                   "reason_code": (d.get("code") or "").strip(), "author_reason": (d.get("reason") or "").strip()}
            problem = validate(name, new)
            if problem:
                raise SystemExit(f"{d['item']}: {problem}")
            if row["category"] and any(row[k] != new[k] for k in spec["author"]) and not replace:
                skipped += 1
                continue
            row.update(new)
            written += 1
        if not dry_run:
            _write(sheet, spec["columns"] + spec["author"], rows)
        out[name] = {"written": written, "kept_existing_different": skipped, "decided": sum(1 for r in rows if r["category"]), "items": len(rows),
                     "invalid": sum(1 for r in rows if validate(name, r))}
    return out


def status() -> dict:
    suggestions = json.loads(SUGGESTIONS.read_text())["suggestions"] if SUGGESTIONS.is_file() else {}
    out = {}
    for name, spec in SHEETS.items():
        rows = _read(REFS / spec["file"])
        kept = Counter()
        for r in rows:
            sg = suggestions.get(f"{name}:{r['item']}")
            if r["category"] and sg:
                if r["category"] != sg["category"]:
                    kept["category_changed"] += 1
                elif (r["referent_qid"], r["reason_code"]) != (sg.get("qid", ""), sg.get("code", "")):
                    kept["item_or_reason_changed"] += 1
                else:
                    kept["kept_unchanged"] += 1
        out[name] = {"items": len(rows), "decided": sum(1 for r in rows if r["category"]),
                     "by_category": {c: sum(1 for r in rows if r["category"] == c) for c in spec["categories"]},
                     "invalid": sum(1 for r in rows if validate(name, r)), "suggested": sum(1 for k in suggestions if k.startswith(name + ":")),
                     "author_vs_suggestion": dict(kept)}
    return out


SUGGESTER_TASK = """You are annotating occurrences for a research evaluation, under a fixed reference policy. For each item decide what
the marked occurrence ([[...]]) denotes: ONE category, a Wikidata item (Q-number) only for the categories that need one,
ONE reason code valid for that category, and a one-sentence note citing the words in the source that decide it. Follow
the policy literally. Use only the source shown and Wikidata; when the source does not establish something, do not
guess: use the policy's withhold or cannot-judge categories. Never give a person's item where an office or party is
asked for."""


def batches(out_dir: Path, per_batch: int = 20) -> dict:
    """Blind inputs for the AI annotators: per batch, the policy, categories, reason codes and exactly the page items.
    Liberal items are grouped by table, so one annotator sees a whole table."""
    governor, articles = governor_rows()
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, spec in SHEETS.items():
        rows = governor if name == "governor" else liberal_rows()
        items = [{"sheet": name, "item": f"{spec['prefix']}{i:03d}", **{k: r[k] for k in spec["columns"] if k != "item"}} for i, r in enumerate(rows, 1)]
        if name == "governor":
            for it in items:
                it["full_article"] = articles[it["article_id"]]
            groups = [items[i:i + per_batch] for i in range(0, len(items), per_batch)]
        else:
            tables: dict[str, list] = {}
            for it in items:
                tables.setdefault(it["table_id"], []).append(it)
            groups, current = [], []
            for t in sorted(tables, key=lambda t: -len(tables[t])):
                if current and len(current) + len(tables[t]) > max(per_batch * 2, len(tables[t])):
                    groups.append(current)
                    current = []
                current += tables[t]
            if current:
                groups.append(current)
        for k, group in enumerate(groups, 1):
            for it in group:
                it.pop("occurrence_id", None)  # the item code is the key; the id carries nothing the annotator needs
            path = out_dir / f"input_{name}_{k}.json"
            path.write_text(json.dumps({"task": SUGGESTER_TASK, "policy": spec["policy"], "categories": spec["categories"],
                                        "needs_qid": sorted(spec["needs_qid"]), "reason_codes": spec["reasons"],
                                        "answer_format": [{"sheet": name, "item": "<item>", "category": "<CATEGORY>", "qid": "<Q.. or empty>",
                                                           "label": "<Wikidata label or empty>", "code": "<REASON_CODE>", "note": "<one sentence>"}],
                                        "items": group}, ensure_ascii=False, indent=1))
            written.append({"file": str(path), "items": len(group)})
    return {"batches": written}


def suggestions(in_dir: Path) -> dict:
    """The AI annotators' answers (DIR/output_*.json) -> references/suggestions.json, validated by the same rules as the
    author's decisions. Written once and never overwritten, so the record shows what the author was shown."""
    if SUGGESTIONS.is_file():
        raise SystemExit(f"{SUGGESTIONS} exists: the suggestions shown to the author are kept unchanged")
    expected = {}
    for name, spec in SHEETS.items():
        rows = governor_rows()[0] if name == "governor" else liberal_rows()
        expected.update({f"{name}:{spec['prefix']}{i:03d}": name for i in range(1, len(rows) + 1)})
    got, problems = {}, []
    for path in sorted(in_dir.glob("output_*.json")):
        for d in json.loads(path.read_text()):
            key = f"{d.get('sheet')}:{d.get('item')}"
            if key not in expected:
                problems.append(f"{path.name}: unknown item {key}")
                continue
            if key in got:
                problems.append(f"{path.name}: duplicate {key}")
                continue
            row = {"category": (d.get("category") or "").strip(), "referent_qid": (d.get("qid") or "").strip(),
                   "reason_code": (d.get("code") or "").strip(), "author_reason": (d.get("note") or "").strip()}
            problem = validate(expected[key], row) if row["category"] else "no category"
            if problem:
                problems.append(f"{key}: {problem}")
                continue
            got[key] = {"category": row["category"], "qid": row["referent_qid"], "label": (d.get("label") or "").strip(),
                        "code": row["reason_code"], "note": row["author_reason"]}
    problems += [f"missing {k}" for k in expected if k not in got]
    if problems:
        raise SystemExit("suggestions refused:\n" + "\n".join(problems[:60]))
    SUGGESTIONS.write_text(json.dumps({"_note": ("AI suggestions (blind Claude annotators; see protocol.json -> references). NOT references: "
                                                 "the author confirms or overrides each row on review.html."),
                                       "suggestions": got}, ensure_ascii=False, indent=1) + "\n")
    return {"written": str(SUGGESTIONS), "suggestions": len(got),
            "by_category": {n: dict(Counter(v["category"] for k, v in got.items() if k.startswith(n + ":"))) for n in SHEETS}}


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ConVera annotation</title>
<style>
:root{--bg:#fbfaf7;--fg:#1b1b1a;--muted:#5d5c58;--line:#dedbd2;--accent:#1f5fbf;--mark:#ffe58a;--card:#ffffff}
@media (prefers-color-scheme:dark){:root{--bg:#161615;--fg:#ecebe6;--muted:#a3a19a;--line:#3a3935;--accent:#7fb0ff;--mark:#6b5a12;--card:#1f1f1d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{position:sticky;top:0;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 16px;display:flex;gap:12px;align-items:center;flex-wrap:wrap;z-index:2}
main{max-width:980px;margin:0 auto;padding:16px}.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px;margin-bottom:14px}
.muted{color:var(--muted);font-size:13px}.conv{font-size:14px;white-space:pre-wrap}pre{white-space:pre-wrap;font:13px/1.45 ui-monospace,Menlo,monospace;margin:0;overflow-x:auto}
mark{background:var(--mark);color:inherit;padding:0 2px;border-radius:2px;font-weight:600}label.opt{display:block;padding:8px 10px;border:1px solid var(--line);border-radius:6px;margin:6px 0;cursor:pointer}
label.opt:has(input:checked){border-color:var(--accent);outline:1px solid var(--accent)}input[type=text],textarea{width:100%;padding:7px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);font:inherit}
button,select{font:inherit;padding:6px 12px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);cursor:pointer}button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.grow{flex:1}details summary{cursor:pointer;color:var(--accent)}.done{color:#22a06b}
</style></head><body>
<header><strong>ConVera annotation</strong><select id="sheet"></select><span id="pos" class="muted"></span><span class="grow"></span>
<button id="prev">← Prev</button><button id="next">Next →</button><button id="nextOpen">Next undecided</button><button id="export" class="primary">Export JSON</button></header>
<main>
<div class="card"><div class="muted">Reference policy</div><div id="conv" class="conv"></div></div>
<div class="card"><div class="row"><strong id="item"></strong><span id="oid" class="muted"></span></div><div id="meta" class="muted"></div><div id="ctx" style="margin-top:10px"></div>
<details id="fullWrap" style="margin-top:10px"><summary>Full article</summary><pre id="full"></pre></details></div>
<div class="card" id="sgCard"><div class="row"><span class="muted">AI suggestion (not a reference: confirm or change it)</span><span class="grow"></span><button id="useSg">Use suggestion</button></div><div id="sg" style="margin-top:6px"></div></div>
<div class="card"><div class="muted">What does the marked occurrence denote?</div><div id="cats"></div>
<div class="row" style="margin-top:8px"><div class="grow"><input id="qid" type="text" placeholder="Wikidata item, e.g. Q5589725"></div><div class="grow"><input id="label" type="text" placeholder="its label (optional)"></div>
<button id="wd">Search Wikidata ↗</button></div>
<div class="row" style="margin-top:8px"><div class="grow"><select id="code" style="width:100%"></select></div></div>
<textarea id="reason" rows="2" placeholder="note (optional; required for CANNOT_JUDGE)" style="margin-top:8px"></textarea>
<div id="msg" class="muted" style="margin-top:6px"></div></div>
<p class="muted">Decisions are kept in this browser. Export, then run <code>annotation_sheets.py apply FILE.json</code>. This page shows no existing annotation, benchmark link or ConVera output. The AI suggestion came from a blind annotator that saw only what this page shows; the decision recorded is yours. “Search Wikidata” opens wikidata.org in a new tab with the words you type.</p>
</main>
<script>
const DATA = __DATA__;
const KEY = "convera-final-eval-annotation-v2";
let store = {}; try { store = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { store = {}; }
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) {} };
const $ = id => document.getElementById(id);
let sheet = Object.keys(DATA.sheets)[0], idx = 0;
const items = () => DATA.items.filter(i => i.sheet === sheet);
const esc = s => String(s).replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
const marked = s => esc(s).replace(/\[\[(.+?)\]\]/g, "<mark>$1</mark>");
for (const [k, v] of Object.entries(DATA.sheets)) { const o = document.createElement("option"); o.value = k; o.textContent = v.title; $("sheet").append(o); }
function decided(it) { const d = store[it.sheet + ":" + it.item]; return d && d.category; }
function render() {
  const list = items(), it = list[idx], spec = DATA.sheets[sheet], d = store[sheet + ":" + it.item] || {};
  $("conv").textContent = spec.policy;
  $("pos").textContent = `${idx + 1} / ${list.length} · ${list.filter(decided).length} decided`;
  $("item").textContent = it.item; $("oid").textContent = it.occurrence_id;
  if (sheet === "governor") {
    $("meta").textContent = `${it.article_title}${it.article_date ? " · " + it.article_date : ""} · article ${it.article_id}`;
    $("ctx").innerHTML = `<div>${marked(it.mention_in_context)}</div>`;
    $("fullWrap").style.display = ""; $("full").textContent = DATA.articles[it.article_id] || "";
  } else {
    $("meta").innerHTML = `table ${esc(it.table_id)} · caption: ${esc(it.caption_verified)}<br>headers: ${esc(it.headers_verified)}`;
    $("ctx").innerHTML = `<pre>${marked(it.rows_with_cell)}</pre>`; $("fullWrap").style.display = "none";
  }
  $("cats").innerHTML = Object.entries(spec.categories).map(([k, v]) =>
    `<label class="opt"><input type="radio" name="cat" value="${k}" ${d.category === k ? "checked" : ""}> <strong>${k}</strong> <span class="muted">— ${esc(v)}</span></label>`).join("");
  codes(d.category, d.code);
  const sg = DATA.suggestions[sheet + ":" + it.item];
  $("sgCard").style.display = sg ? "" : "none";
  if (sg) $("sg").innerHTML = `<strong>${esc(sg.category)}</strong>${sg.qid ? ` · <a href="https://www.wikidata.org/wiki/${esc(sg.qid)}" target="_blank" rel="noopener">${esc(sg.qid)}</a> ${esc(sg.label || "")}` : ""} · ${esc(sg.code)}<div class="muted">${esc(sg.note || "")}</div>`;
  $("qid").value = d.qid || ""; $("label").value = d.label || ""; $("reason").value = d.reason || ""; check();
}
function codes(category, chosen) {
  const opts = (DATA.sheets[sheet].reasons[category] || {});
  $("code").innerHTML = `<option value="">reason code…</option>` + Object.entries(opts).map(([k, v]) => `<option value="${k}" ${k === chosen ? "selected" : ""}>${k} — ${esc(v)}</option>`).join("");
  $("code").disabled = !category;
}
function current() { const c = document.querySelector("input[name=cat]:checked"); return {category: c ? c.value : "", qid: $("qid").value.trim(), label: $("label").value.trim(), reason: $("reason").value.trim(), code: $("code").value}; }
function check() {
  const v = current(), spec = DATA.sheets[sheet]; let m = "";
  if (v.category && spec.needs_qid.includes(v.category) && !/^Q[1-9][0-9]*$/.test(v.qid)) m = "this category needs a Wikidata Q-number";
  else if (v.category && !spec.needs_qid.includes(v.category) && v.qid) m = "this category takes no Wikidata item: clear it";
  else if (v.category && !v.code) m = "choose a reason code";
  else if (v.category === "CANNOT_JUDGE" && !v.reason) m = "CANNOT_JUDGE needs a note";
  else if (v.qid && !/^Q[1-9][0-9]*$/.test(v.qid)) m = "not a Q-number";
  $("msg").textContent = m || (v.category ? "saved" : ""); $("msg").className = m ? "muted" : "muted done";
  const it = items()[idx]; if (!m) { store[sheet + ":" + it.item] = {...v, sheet, item: it.item, occurrence_id: it.occurrence_id}; save(); $("pos").textContent = `${idx + 1} / ${items().length} · ${items().filter(decided).length} decided`; }
}
document.addEventListener("change", e => { if (e.target.name === "cat") { codes(e.target.value, ""); check(); } });
for (const id of ["qid", "label", "reason"]) $(id).addEventListener("input", check);
$("code").addEventListener("change", check);
$("useSg").onclick = () => { const sg = DATA.suggestions[sheet + ":" + items()[idx].item]; if (!sg) return;
  const r = document.querySelector(`input[name=cat][value="${sg.category}"]`); if (r) r.checked = true; codes(sg.category, sg.code);
  $("qid").value = sg.qid || ""; $("label").value = sg.label || ""; check(); };
$("sheet").onchange = e => { sheet = e.target.value; idx = 0; render(); };
$("prev").onclick = () => { idx = Math.max(0, idx - 1); render(); };
$("next").onclick = () => { idx = Math.min(items().length - 1, idx + 1); render(); };
$("nextOpen").onclick = () => { const l = items(); for (let k = 1; k <= l.length; k++) { const j = (idx + k) % l.length; if (!decided(l[j])) { idx = j; break; } } render(); };
$("wd").onclick = () => { const q = $("label").value || (sheet === "governor" ? "Governor of " : "Liberal Party "); window.open("https://www.wikidata.org/w/index.php?search=" + encodeURIComponent(q), "_blank", "noopener"); };
$("export").onclick = () => { const blob = new Blob([JSON.stringify({exported_at: new Date().toISOString(), decisions: Object.values(store).filter(d => d.category)}, null, 1)], {type: "application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "convera_final_eval_annotations.json"; a.click(); };
document.addEventListener("keydown", e => { if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return; if (e.key === "ArrowRight") $("next").click(); if (e.key === "ArrowLeft") $("prev").click(); });
render();
</script></body></html>
"""


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["build"]:
        print(json.dumps(build(), indent=1))
    elif args[:1] == ["apply"] and len(args) >= 2:
        print(json.dumps(apply(Path(args[1]).expanduser(), replace="--replace" in args, dry_run="--dry-run" in args), indent=1))
    elif args[:1] == ["status"]:
        print(json.dumps(status(), indent=1))
    elif args[:1] == ["batches"] and len(args) >= 2:
        print(json.dumps(batches(Path(args[1]).expanduser()), indent=1))
    elif args[:1] == ["suggestions"] and len(args) >= 2:
        print(json.dumps(suggestions(Path(args[1]).expanduser()), indent=1))
    else:
        raise SystemExit(__doc__)
