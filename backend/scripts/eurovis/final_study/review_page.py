"""A one-item-at-a-time review page for the first author's reference sheets (R1, R2, and the Mewsli-9 sheet R3).

    cd backend
    .venv/bin/python -I scripts/eurovis/final_study/review_page.py build             # writes the page (see PAGE)
    .venv/bin/python -I scripts/eurovis/final_study/review_page.py apply FILE.json   # writes your decisions into the sheets
    .venv/bin/python -I scripts/eurovis/final_study/review_page.py apply FILE.json --dry-run

The page shows only what the sheets' context columns show: the convention, the source and the text or table with the
mention marked. It never shows an AI suggestion, a Convera output, a baseline or a benchmark label; none of them is
embedded in it. Decisions autosave in the browser and are exported as JSON. The only network calls are Wikidata
searches the author starts.

`apply` writes the exported decisions into the author columns only:

- R1/R2 (single_author.py's sheets): an answer is `author_status = corrected`, the author's own answer (the resolver's
  origin `author_answer`), whether or not it coincides with the AI suggestion the page never showed; "can't decide" is
  `undecidable` with the reason.
- R3 (score_mx.py's sheet): `decided` or `undecidable`.

A row that already holds a different author decision is not overwritten unless --replace is given. After writing, it
runs the resolvers' own validity checks and reports counts only.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
STUDY = BACKEND.parent / "evaluation" / "eurovis" / "final-study"
SA = STUDY / "single-author-references"
PAGE = SA / "review" / "convention_review.html"

SHEETS = {
    "R1": {"path": SA / "author_confirmation" / "R1_author_confirmation.csv", "none": "referent_is_none", "kind": "text",
           "answer_status": "corrected", "title": "Reddit EL · text", "source": ("subreddit", "thread_title"), "context": "comment_with_mention"},
    "R2": {"path": SA / "author_confirmation" / "R2_author_confirmation.csv", "none": "not_established", "kind": "table",
           "answer_status": "corrected", "title": "MAmmoTab · tables", "source": ("caption",), "context": "rows_with_cell"},
    "R3": {"path": STUDY / "extension-mewsli9" / "references" / "R3_mewsli9_author.csv", "none": "referent_is_none", "kind": "text",
           "answer_status": "decided", "title": "Mewsli-9 · news", "source": ("article_title",), "context": "article_with_mention"},
}
CONCEPT = re.compile(r"general concept (.+?) \(Wikidata (Q[1-9][0-9]*)\)")
QID = re.compile(r"^Q[1-9][0-9]*$")
AUTHOR_COLUMNS = ("author_status", "referent_qid", "referent_is_none", "not_established", "author_reason")


def read(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write(path: Path, fields: list[str], rows: list[dict]) -> None:
    buffer = io.StringIO(newline="")
    w = csv.DictWriter(buffer, fieldnames=fields)  # \r\n line ends and minimal quoting, as the sheets were written
    w.writeheader()
    w.writerows(rows)
    path.write_bytes(buffer.getvalue().encode("utf-8"))


def items() -> list[dict]:
    out = []
    for sheet, spec in SHEETS.items():
        _, rows = read(spec["path"])
        for row in rows:
            concept = CONCEPT.search(row["convention"])
            entry = {"sheet": sheet, "item": row["item"], "convention": row["convention"],
                     "concept": {"label": concept.group(1), "qid": concept.group(2)} if concept else None,
                     "source": {k: row[k] for k in spec["source"]}}
            if spec["kind"] == "table":
                entry["header"] = row["header"]
                entry["rows"] = row["rows_with_cell"]
            else:
                entry["text"] = row[spec["context"]]
            out.append(entry)
    return out


def build() -> dict:
    data = items()
    sheets = {s: {"title": v["title"], "kind": v["kind"], "count": sum(1 for d in data if d["sheet"] == s)} for s, v in SHEETS.items()}
    html = TEMPLATE.replace("__DATA__", json.dumps({"items": data, "sheets": sheets}, ensure_ascii=False).replace("</", "<\\/"))
    PAGE.parent.mkdir(parents=True, exist_ok=True)
    PAGE.write_text(html, encoding="utf-8")
    forbidden = ("ai_suggestion", "ai_confidence", "ai_reason")
    assert not any(k in html for k in forbidden), "the page must not carry AI suggestion columns"
    return {"page": str(PAGE), "items": {s: v["count"] for s, v in sheets.items()}}


def values_for(sheet: str, decision: dict) -> dict[str, str]:
    spec = SHEETS[sheet]
    kind, qid, reason = decision.get("kind"), (decision.get("qid") or "").strip(), (decision.get("reason") or "").strip()
    v = {"referent_qid": "", spec["none"]: "", "author_reason": reason}
    if kind in ("concept", "entity"):
        if not QID.match(qid):
            raise ValueError(f"{sheet} {decision.get('item')}: {kind} needs a Q-number")
        v |= {"author_status": spec["answer_status"], "referent_qid": qid}
    elif kind == "none":
        v |= {"author_status": spec["answer_status"], spec["none"]: "yes"}
    elif kind == "undecidable":
        if not reason:
            raise ValueError(f"{sheet} {decision.get('item')}: undecidable needs a reason")
        v |= {"author_status": "undecidable"}
    else:
        raise ValueError(f"{sheet} {decision.get('item')}: unknown decision kind {kind!r}")
    return v


def validate(sheet: str, rows: list[dict]) -> dict:
    if sheet == "R3":
        ok = pending = 0
        for row in rows:
            status = (row.get("author_status") or "").strip().lower()
            qid, none = (row.get("referent_qid") or "").strip(), (row.get("referent_is_none") or "").strip().lower() == "yes"
            if not status:
                pending += 1
            elif (status == "decided" and bool(qid) != none and (not qid or QID.match(qid))) or (
                    status == "undecidable" and not qid and not none and (row.get("author_reason") or "").strip()):
                ok += 1
        return {"items": len(rows), "decided": ok, "pending": pending, "invalid": len(rows) - ok - pending}
    sys.path.insert(0, str(HERE))
    import single_author  # noqa: PLC0415

    received = single_author.parse((single_author.SA / "received" / single_author.SHEETS[sheet]["received"]).read_bytes())
    result = single_author.resolve_sheet(sheet, rows, received, single_author.keys_of(sheet))
    return {k: result["counts"][k] for k in ("items", "decided", "pending", "invalid")}


def apply(path: Path, dry_run: bool, replace: bool) -> dict:
    exported = json.loads(path.read_text(encoding="utf-8"))
    decisions = exported["decisions"] if isinstance(exported, dict) else exported
    report = {}
    for sheet, spec in SHEETS.items():
        fields, rows = read(spec["path"])
        by_item = {r["item"]: r for r in rows}
        mine = [d for d in decisions if d.get("sheet") == sheet]
        counts = {"in_export": len(mine), "written": 0, "unchanged": 0, "kept_existing": 0}
        for d in mine:
            row = by_item.get(d.get("item"))
            if row is None:
                raise SystemExit(f"{sheet}: unknown item {d.get('item')!r}")
            new = values_for(sheet, d)
            current = {k: (row.get(k) or "") for k in new}
            if current == new:
                counts["unchanged"] += 1
                continue
            if (row.get("author_status") or "").strip() and not replace:
                counts["kept_existing"] += 1
                continue
            row.update(new)
            counts["written"] += 1
        if counts["written"] and not dry_run:
            write(spec["path"], fields, rows)
        counts["after"] = validate(sheet, rows)
        report[sheet] = counts
    report["dry_run"] = dry_run
    return report


def main(argv: list[str]) -> None:
    if argv[:1] == ["build"]:
        print(json.dumps(build(), indent=1))
    elif argv[:1] == ["apply"] and len(argv) >= 2:
        print(json.dumps(apply(Path(argv[1]).expanduser(), "--dry-run" in argv, "--replace" in argv), indent=1))
    else:
        raise SystemExit(__doc__)


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Convention Review</title>
<style>
:root{--bg:#f6f5f2;--card:#fff;--ink:#1d1d1f;--muted:#6b6b70;--line:#e3e1dc;--accent:#2f5d9e;--accent-soft:#e8eef8;
--mark:#ffe58a;--ok:#2e7d4f;--ok-soft:#e6f3eb;--warn:#a5531b;--warn-soft:#fbeee2}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--card);border-bottom:1px solid var(--line);padding:10px 20px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
header h1{font-size:16px;margin:0 12px 0 0}
.tabs{display:flex;gap:6px;flex-wrap:wrap}
.tab{border:1px solid var(--line);background:var(--card);border-radius:8px;padding:6px 10px;cursor:pointer;font:inherit;font-size:13px}
.tab.on{border-color:var(--accent);background:var(--accent-soft)}
.tab b{font-variant-numeric:tabular-nums}
.spacer{flex:1}
.btn{border:1px solid var(--line);background:var(--card);border-radius:8px;padding:6px 12px;cursor:pointer;font:inherit;font-size:13px}
.btn:hover{border-color:#bbb}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
main{max-width:1180px;margin:0 auto;padding:18px 20px 60px;display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:18px}
@media (max-width:900px){main{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
.label{font-size:11px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:0 0 6px}
.conv{font-size:14px;background:#faf9f6;border-left:3px solid var(--accent);padding:10px 12px;border-radius:4px;margin-bottom:14px}
.src{color:var(--muted);font-size:13px;margin-bottom:10px}
.src b{color:var(--ink);font-weight:600}
.ctx{font:17px/1.65 Georgia,"Times New Roman",serif;max-height:52vh;overflow:auto;padding-right:6px;white-space:pre-wrap}
mark{background:var(--mark);padding:1px 3px;border-radius:3px;font-weight:600}
table.t{border-collapse:collapse;font-size:14px;width:100%}
table.t th,table.t td{border:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}
table.t th{background:#f2f1ed;font-weight:600}
table.t tr.target td{background:#fff8d6}
table.t th.empty{color:var(--muted);font-style:italic;font-weight:400}
.tablewrap{overflow:auto;max-height:52vh}
.nav{display:flex;align-items:center;gap:8px;margin-bottom:12px;flex-wrap:wrap}
.nav .pos{font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px}
.choice{display:block;width:100%;text-align:left;border:1.5px solid var(--line);background:var(--card);border-radius:10px;padding:10px 12px;margin:0 0 8px;cursor:pointer;font:inherit}
.choice:hover{border-color:#b9b9b9}
.choice.on{border-color:var(--accent);background:var(--accent-soft)}
.choice .k{display:inline-block;min-width:20px;font-size:11px;color:var(--muted);border:1px solid var(--line);border-radius:4px;text-align:center;margin-right:8px}
.choice small{display:block;color:var(--muted);margin:2px 0 0 30px;font-size:12px}
.search{margin:4px 0 10px;padding:10px;border:1px dashed var(--line);border-radius:10px;display:none}
.search.on{display:block}
.search input{width:100%;font:inherit;padding:7px 9px;border:1px solid var(--line);border-radius:7px}
.res{max-height:240px;overflow:auto;margin-top:8px}
.r{padding:7px 8px;border-radius:7px;cursor:pointer;border:1px solid transparent}
.r:hover{background:#f4f4f2}
.r.on{border-color:var(--accent);background:var(--accent-soft)}
.r .q{font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums}
.r .d{font-size:12.5px;color:var(--muted)}
.r a{font-size:12px;color:var(--accent);text-decoration:none;margin-left:6px}
textarea{width:100%;min-height:64px;font:inherit;font-size:14px;padding:8px;border:1px solid var(--line);border-radius:8px;resize:vertical}
.hint{font-size:12px;color:var(--muted);margin:4px 0 10px}
.status{font-size:13px;padding:8px 10px;border-radius:8px;margin-top:10px;display:none}
.status.on{display:block}
.status.ok{background:var(--ok-soft);color:var(--ok)}
.status.err{background:var(--warn-soft);color:var(--warn)}
.grid{display:flex;flex-wrap:wrap;gap:3px;margin-top:14px}
.cell{width:13px;height:13px;border-radius:3px;background:#e7e5e0;cursor:pointer}
.cell.done{background:#8fbf9f}
.cell.cur{outline:2px solid var(--accent);outline-offset:1px}
details{margin-top:14px;font-size:13px}
details summary{cursor:pointer;color:var(--accent)}
details li{margin:4px 0}
.saved{font-size:12px;color:var(--ok);margin-left:auto}
.guide{background:#faf9f6;border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:0 0 12px;font-size:13px}
.guide ol{margin:4px 0 0;padding-left:18px}
.guide li{margin:5px 0}
.guide .ex{color:var(--muted);font-size:12px;display:block;margin-top:1px}
.guide .to{font-weight:600;color:var(--accent)}
</style>
</head>
<body>
<header>
  <h1>Convention review</h1>
  <div class="tabs" id="tabs"></div>
  <div class="spacer"></div>
  <button class="btn" id="import">Import…</button>
  <input type="file" id="importfile" accept=".json,application/json" hidden>
  <button class="btn primary" id="export">Export decisions</button>
</header>
<main>
  <section class="card">
    <div class="nav">
      <button class="btn" id="prev" title="Previous (←)">← Prev</button>
      <button class="btn" id="next" title="Next (→)">Next →</button>
      <button class="btn" id="nextopen" title="Next undecided">Next undecided</button>
      <span class="pos" id="pos"></span>
      <span class="saved" id="saved"></span>
    </div>
    <p class="label">Convention</p>
    <div class="conv" id="conv"></div>
    <div class="src" id="src"></div>
    <p class="label" id="ctxlabel">Context</p>
    <div id="ctx"></div>
    <div class="grid" id="grid" title="Items in this sheet (green = decided)"></div>
  </section>
  <aside class="card">
    <div class="guide" id="guide"></div>
    <p class="label">Under this convention, the marked mention…</p>
    <div id="choices"></div>
    <div class="search" id="search">
      <input id="q" placeholder="Search Wikidata, or type a Q-number" autocomplete="off">
      <div class="res" id="res"></div>
    </div>
    <p class="label" style="margin-top:12px">Reason <span id="reasonreq"></span></p>
    <textarea id="reason" placeholder="Quote the words that decide it, e.g. 'the airline' = 'Lufthansa' in the thread title"></textarea>
    <div class="hint">Select words in the context and press <b>Q</b> (or <button class="btn" id="quote" style="padding:1px 6px;font-size:12px">Quote selection</button>) to add them.</div>
    <button class="btn primary" id="save" style="width:100%;padding:9px">Save &amp; next (Enter)</button>
    <div class="status" id="status"></div>
    <details>
      <summary>How to decide</summary>
      <ul id="rules"></ul>
    </details>
    <details>
      <summary>Keyboard</summary>
      <ul><li><b>1–4</b> choose · <b>/</b> search · <b>Q</b> quote selection</li><li><b>Enter</b> save &amp; next · <b>← →</b> move</li><li>In a text box: <b>⌘/Ctrl+Enter</b> saves</li></ul>
    </details>
  </aside>
</main>
<script>
const DATA = __DATA__;
const KEY = "convera-convention-review-v1";
let store = {};
try { store = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { store = {}; }
const persist = () => { try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) {} };
const bySheet = {};
for (const it of DATA.items) (bySheet[it.sheet] ||= []).push(it);
let sheet = "R1", idx = 0, draft = null, picked = null, searchSeq = 0;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const key = it => it.sheet + ":" + it.item;
const cur = () => bySheet[sheet][idx];
const reasonRequired = (it, kind) => kind === "undecidable" || it.sheet === "R1";

const RULES = {
  text: ["The <b>specific entity</b> when the mention names or stands for one (a particular work, event, organization, person or group): find it in Wikidata.",
         "The convention's <b>general concept</b> (its Q-number is printed) only when the general sense is meant.",
         "<b>Stays unlinked</b> when it refers to nothing (an interjection, a form of address, part of an idiom), or when the text does not establish its referent.",
         "<b>Can't decide</b> only when you cannot tell which of these the convention prescribes, or you know the entity but Wikidata has no item for it. Say why.",
         "Use Wikidata and Wikipedia only: no AI tools, no Convera outputs, no benchmark files."],
  table: ["The <b>entity the cell denotes in its row</b> (a place, team, party, person, season…), at the granularity the row establishes.",
          "A finer entity only if the row establishes it: \"Liberal\" in a row about a Canadian province is that province's Liberal party.",
          "<b>Not established</b> when the table does not settle which same-named entity is meant: the cell then stays as it is.",
          "<b>Can't decide</b> only when you truly cannot tell. Say why.",
          "Use Wikidata and Wikipedia only: no AI tools, no Convera outputs, no benchmark files."]
};

// Ask in order; the first "yes" decides. Examples are made up, never items from the sheets.
const GUIDE = {
  text: [
    ["Is the word part of an idiom, an interjection or a form of address?",
     "“hey buddy”, “what on earth”, “break a leg”", "Stays unlinked"],
    ["Does it point to <b>one particular</b> thing: an organization, a work, an event, a person or a group?",
     "In a thread titled “Lufthansa cancels 800 flights”, “the airline says…” means Lufthansa. “The hospital” means the hospital the thread names.",
     "A specific entity"],
    ["…but the text doesn't say <b>which</b> one?",
     "“my hospital”, “the airline I fly with”, where nothing in the comment or thread title identifies it",
     "Stays unlinked"],
    ["Otherwise it means the <b>kind of thing in general</b>.",
     "“airlines should refund people”, “I hate hospitals”, “bands rarely tour there”",
     "General concept"]],
  table: [
    ["What kind of thing does this column hold? Read the header, the caption and the other rows.",
     "A column “Instrument” next to musician names holds instruments; a column “Club” holds teams.", ""],
    ["Does the row pin down <b>one</b> entity of that kind?",
     "“Springfield” in a column “Capital” on the row for Illinois is Springfield, Illinois, not another Springfield.",
     "The entity this cell denotes"],
    ["Several same-named entities fit, and the table doesn't settle which one?",
     "“Newport” in a column “Opponent” with no league or country anywhere in the table.",
     "Not established"]]
};
function guideHTML(it) {
  const g = GUIDE[it.rows !== undefined ? "table" : "text"];
  return '<p class="label" style="margin:0">Ask in order: the first “yes” decides</p><ol>' + g.map(([q, ex, to]) =>
    `<li>${q}${to ? ` → <span class="to">${to}</span>` : ""}<span class="ex">e.g. ${ex}</span></li>`).join("") +
    "</ol>" + (it.rows !== undefined ? "" : '<span class="ex">Read the thread title and the whole text before deciding. Look an entity up on Wikidata or Wikipedia if needed.</span>');
}

function tabs() {
  $("tabs").innerHTML = Object.entries(DATA.sheets).map(([s, v]) => {
    const done = bySheet[s].filter(it => store[key(it)]).length;
    return `<button class="tab ${s === sheet ? "on" : ""}" data-s="${s}">${esc(v.title)} <b>${done}/${v.count}</b></button>`;
  }).join("");
  for (const b of $("tabs").querySelectorAll(".tab")) b.onclick = () => { sheet = b.dataset.s; idx = firstOpen(); render(); };
}
function firstOpen() { const i = bySheet[sheet].findIndex(it => !store[key(it)]); return i < 0 ? 0 : i; }

function markText(t) {
  return esc(t).replace(/\[\[(.+?)\]\]/, '<mark id="m">$1</mark>');
}
function mentionOf(it) {
  const s = it.text ?? it.rows; const m = /\[\[(.+?)\]\]/.exec(s); return m ? m[1] : "";
}
function tableHTML(it) {
  const head = it.header.split(" | ");
  const rows = it.rows.split("\n").map(line => ({target: line.startsWith("→"), cells: line.replace(/^(→ |  )/, "").split(" | ")}));
  const n = Math.max(head.length, ...rows.map(r => r.cells.length));
  let h = '<div class="tablewrap"><table class="t"><tr>';
  for (let i = 0; i < n; i++) { const c = (head[i] ?? "").trim(); h += c ? `<th>${esc(c)}</th>` : '<th class="empty">(no header)</th>'; }
  h += "</tr>";
  for (const r of rows) {
    h += `<tr class="${r.target ? "target" : ""}">`;
    for (let i = 0; i < n; i++) h += `<td>${markText(r.cells[i] ?? "")}</td>`;
    h += "</tr>";
  }
  return h + "</table></div>";
}

function choicesFor(it) {
  const out = [];
  if (it.concept) out.push({kind: "concept", title: `General concept: <b>${esc(it.concept.label)}</b> (${it.concept.qid})`, sub: "the general sense is meant"});
  out.push({kind: "entity", title: it.sheet === "R2" ? "The entity this cell denotes…" : "A specific entity…", sub: "search Wikidata and pick it"});
  out.push({kind: "none", title: it.sheet === "R2" ? "Not established" : "Stays unlinked", sub: it.sheet === "R2" ? "the table does not settle which same-named entity" : "refers to nothing, or the text does not establish its referent"});
  out.push({kind: "undecidable", title: "Can't decide", sub: "reason required"});
  return out;
}

function render() {
  const it = cur(); const saved = store[key(it)];
  draft = saved ? {...saved} : {kind: null, qid: "", label: "", desc: "", reason: ""};
  picked = saved && saved.kind === "entity" ? {id: saved.qid, label: saved.label, description: saved.desc} : null;
  tabs();
  const list = bySheet[sheet];
  $("pos").textContent = `${it.item} · ${idx + 1} of ${list.length}`;
  $("saved").textContent = saved ? "✓ decided" : "";
  $("conv").innerHTML = esc(it.convention).replace(/(“[^”]+”)/, "<b>$1</b>");
  const src = Object.entries(it.source).filter(([, v]) => v).map(([k, v]) => `${esc(k.replace(/_/g, " "))}: <b>${esc(v)}</b>`);
  $("src").innerHTML = src.join(" · ") || "";
  $("ctxlabel").textContent = it.rows !== undefined ? "Table (the marked row is the one under review)" : "Text";
  $("ctx").innerHTML = it.rows !== undefined ? tableHTML(it) : `<div class="ctx" id="ctxbox">${markText(it.text)}</div>`;
  const m = document.getElementById("m"); if (m) m.scrollIntoView({block: "center"});
  window.scrollTo(0, 0);
  $("choices").innerHTML = choicesFor(it).map((c, i) =>
    `<button class="choice" data-kind="${c.kind}"><span class="k">${i + 1}</span>${c.title}<small>${c.sub}</small></button>`).join("");
  for (const b of $("choices").querySelectorAll(".choice")) b.onclick = () => choose(b.dataset.kind);
  $("reason").value = draft.reason || "";
  $("q").value = ""; $("res").innerHTML = ""; searchSeq++;
  $("reasonreq").textContent = it.sheet === "R1" ? "(required on this sheet: Section 6.2 uses it)" : "(optional; required for Can't decide)";
  $("guide").innerHTML = guideHTML(it);
  $("rules").innerHTML = RULES[it.rows !== undefined ? "table" : "text"].map(r => `<li>${r}</li>`).join("");
  $("grid").innerHTML = list.map((x, i) => `<div class="cell ${store[key(x)] ? "done" : ""} ${i === idx ? "cur" : ""}" data-i="${i}" title="${x.item}"></div>`).join("");
  for (const c of $("grid").querySelectorAll(".cell")) c.onclick = () => { idx = +c.dataset.i; render(); };
  status("");
  showChoice(false);
}

function showChoice(searchNow) {
  for (const b of $("choices").querySelectorAll(".choice")) b.classList.toggle("on", b.dataset.kind === draft.kind);
  const on = draft.kind === "entity";
  $("search").classList.toggle("on", on);
  if (on) {
    if (picked) { $("q").value = $("q").value || picked.label || picked.id; renderResults([picked]); }
    else if (searchNow) { $("q").value = mentionOf(cur()); doSearch(); }
  }
}
function choose(kind) {
  draft.kind = kind;
  if (kind === "concept") { draft.qid = cur().concept.qid; draft.label = cur().concept.label; }
  showChoice(true);
  if (kind === "entity") setTimeout(() => $("q").focus(), 0);
  if (kind === "undecidable" || (cur().sheet === "R1" && !$("reason").value)) setTimeout(() => kind !== "entity" && $("reason").focus(), 0);
}

function renderResults(list) {
  $("res").innerHTML = list.length ? list.map(r =>
    `<div class="r ${picked && picked.id === r.id ? "on" : ""}" data-id="${r.id}"><b>${esc(r.label || r.id)}</b> <span class="q">${r.id}</span>
      <a href="https://www.wikidata.org/wiki/${r.id}" target="_blank" rel="noopener">open ↗</a><div class="d">${esc(r.description || "no description")}</div></div>`).join("")
    : '<div class="hint">No results. Try another spelling, or a Q-number.</div>';
  for (const el of $("res").querySelectorAll(".r")) el.onclick = e => {
    if (e.target.tagName === "A") return;
    picked = list.find(x => x.id === el.dataset.id); renderResults(list);
  };
}
async function doSearch() {
  const q = $("q").value.trim(); const seq = ++searchSeq;
  if (!q) { $("res").innerHTML = ""; return; }
  $("res").innerHTML = '<div class="hint">Searching Wikidata…</div>';
  try {
    let list;
    if (/^Q[1-9][0-9]*$/i.test(q)) {
      const id = q.toUpperCase();
      const r = await fetch(`https://www.wikidata.org/w/api.php?action=wbgetentities&ids=${id}&props=labels|descriptions&languages=en&format=json&origin=*`).then(r => r.json());
      const e = r.entities && r.entities[id];
      list = e && !e.missing ? [{id, label: e.labels?.en?.value || id, description: e.descriptions?.en?.value || ""}] : [];
    } else {
      const r = await fetch(`https://www.wikidata.org/w/api.php?action=wbsearchentities&search=${encodeURIComponent(q)}&language=en&uselang=en&type=item&limit=12&format=json&origin=*`).then(r => r.json());
      list = (r.search || []).map(x => ({id: x.id, label: x.label, description: x.description}));
    }
    if (seq === searchSeq) renderResults(list);
  } catch (e) {
    if (seq === searchSeq) $("res").innerHTML = '<div class="hint">Wikidata could not be reached. You can type a Q-number and save; check it later.</div>';
    if (/^Q[1-9][0-9]*$/i.test(q)) picked = {id: q.toUpperCase(), label: q.toUpperCase(), description: "(not checked)"};
  }
}
let timer; $("q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(doSearch, 300); });

function status(msg, ok) { const s = $("status"); s.textContent = msg; s.className = "status" + (msg ? " on " + (ok ? "ok" : "err") : ""); }
function save() {
  const it = cur(); draft.reason = $("reason").value.trim();
  if (!draft.kind) return status("Choose one of the options first.");
  if (draft.kind === "entity") {
    if (!picked) return status("Pick the entity from the search results (or type its Q-number).");
    draft.qid = picked.id; draft.label = picked.label || ""; draft.desc = picked.description || "";
  }
  if (draft.kind === "none" || draft.kind === "undecidable") { draft.qid = ""; draft.label = ""; draft.desc = ""; }
  if (reasonRequired(it, draft.kind) && !draft.reason) return status(draft.kind === "undecidable" ? "Say why you can't decide." : "Add a short reason (quote the deciding words).");
  store[key(it)] = {...draft, at: new Date().toISOString()}; persist();
  const list = bySheet[sheet]; const nextOpen = list.findIndex((x, i) => i > idx && !store[key(x)]);
  if (nextOpen >= 0) { idx = nextOpen; render(); }
  else if (list.every(x => store[key(x)])) { render(); status(`All ${list.length} items in this sheet are decided. Export when you're done.`, true); }
  else { idx = firstOpen(); render(); }
}
function quote() {
  const s = String(window.getSelection() || "").trim().replace(/\s+/g, " ");
  if (!s) return status("Select some words in the context first.");
  const r = $("reason"); r.value = (r.value ? r.value.trim() + " " : "") + `'${s}'`; r.focus();
}

$("save").onclick = save; $("quote").onclick = quote;
$("prev").onclick = () => { if (idx > 0) { idx--; render(); } };
$("next").onclick = () => { if (idx < bySheet[sheet].length - 1) { idx++; render(); } };
$("nextopen").onclick = () => { const l = bySheet[sheet]; const i = l.findIndex((x, j) => j > idx && !store[key(x)]); idx = i >= 0 ? i : firstOpen(); render(); };
document.addEventListener("keydown", e => {
  const typing = ["INPUT", "TEXTAREA"].includes(document.activeElement.tagName);
  if (typing) { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); save(); } else if (e.key === "Escape") document.activeElement.blur(); return; }
  const n = parseInt(e.key, 10); const kinds = choicesFor(cur()).map(c => c.kind);
  if (n >= 1 && n <= kinds.length) { e.preventDefault(); choose(kinds[n - 1]); }
  else if (e.key === "Enter") { e.preventDefault(); save(); }
  else if (e.key === "ArrowRight") $("next").click();
  else if (e.key === "ArrowLeft") $("prev").click();
  else if (e.key === "/") { e.preventDefault(); if (draft.kind !== "entity") choose("entity"); else $("q").focus(); }
  else if (e.key.toLowerCase() === "q") { e.preventDefault(); quote(); }
});

$("export").onclick = () => {
  const decisions = DATA.items.filter(it => store[key(it)]).map(it => ({sheet: it.sheet, item: it.item, ...store[key(it)]}));
  const counts = Object.fromEntries(Object.keys(DATA.sheets).map(s => [s, `${bySheet[s].filter(it => store[key(it)]).length}/${bySheet[s].length}`]));
  const blob = new Blob([JSON.stringify({tool: "convention_review v1", exported_at: new Date().toISOString(), counts, decisions}, null, 1)], {type: "application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "convention_review_decisions.json"; a.click();
  status(`Exported ${decisions.length} decisions (${Object.entries(counts).map(([s, c]) => s + " " + c).join(", ")}).`, true);
};
$("import").onclick = () => $("importfile").click();
$("importfile").onchange = async e => {
  const f = e.target.files[0]; if (!f) return;
  try {
    const data = JSON.parse(await f.text()); let n = 0;
    for (const d of data.decisions || []) { const {sheet: s, item, ...rest} = d; store[s + ":" + item] = rest; n++; }
    persist(); render(); status(`Imported ${n} decisions.`, true);
  } catch (err) { status("That file is not an export from this page."); }
  e.target.value = "";
};
idx = firstOpen(); render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main(sys.argv[1:])
