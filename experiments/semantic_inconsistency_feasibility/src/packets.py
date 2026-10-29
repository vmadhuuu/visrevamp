"""Blind adjudication packets and review forms (no model calls; live Wikidata/Wikipedia, cached).

For every sampled case: the members shown (balanced across answers, as in Method C), the context of
each, every reference answer's entity card, the Wikidata relation between the two largest answers and,
for AIDA, the 2010 and current status of each gold Wikipedia title.

Packets never show which detector flagged the case, its score, the stratum, or any LLM output.

Outputs:
  packets/<case_id>.md                 one blind packet per case
  packets/review_form_template.csv     one row per case for each reviewer (copy per reviewer)
  outputs/case_evidence.jsonl          the same evidence in machine-readable form
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cases
from evidence import Evidence
from fcommon import OUT, ROOT, write_jsonl
from method_c import members

PACKETS = ROOT / "packets"
FORM_COLUMNS = ["case_id", "reviewer", "primary_category", "inconsistency_present", "questionable_unit_ids", "coherent_policy_explains",
                "confidence", "notes"]


def case_evidence(row: Any, ev: Evidence) -> dict[str, Any]:
    frame = cases.units(row.dataset)
    ids = json.loads(row.unit_ids)
    shown = members(row.dataset, ids)
    counts = frame.loc[ids].answer.value_counts()
    singles = [a.split("|")[0] if a != "NIL" else "NIL" for a in counts.index]
    ev.facts([q for a in counts.index for q in a.split("|") if q != "NIL"])
    relation = ev.relation(singles[0], singles[1]) if len(singles) > 1 else ("single_answer", "")
    titles = []
    if row.dataset == "aida":
        for raw in sorted({frame.loc[u].gold_raw for u in ids if frame.loc[u].gold_raw}):
            then, now = ev.wikipedia_at(raw), ev.wikipedia_now(raw)
            titles.append({"gold_title_2010": raw, "existed_2010": then.get("exists"), "redirect_2010": then.get("redirect_to"),
                           "resolves_now": now.get("resolves_to"), "qid_now": now.get("qid")})
    answers_all = sorted({q for a in counts.index for q in a.split("|")})
    return {
        "case_id": row.case_id, "dataset": row.dataset, "mention": row.mention, "key": row.key, "n_units": len(ids),
        "answer_counts": counts.to_dict(),
        "families_per_answer": {a: int(frame.loc[ids][frame.loc[ids].answer == a].family_id.nunique()) for a in counts.index},
        "members_shown": [cases.member(row.dataset, u) for u in shown],
        "answer_cards": [ev.card(q) for q in answers_all],
        "relation_top2": {"pair": singles[:2], "relation": relation[0], "why": relation[1]},
        "gold_title_history": titles,
    }


def render(e: dict[str, Any]) -> str:
    lines = [f"# Case {e['case_id']} ({e['dataset']})", "", f"**Mention:** `{e['mention']}`", "",
             f"Units in case: {e['n_units']}. Reference answers (units / independent source families):", ""]
    for a, n in e["answer_counts"].items():
        lines.append(f"- `{a}`: {n} units / {e['families_per_answer'][a]} families")
    lines += ["", "## Reference answers", "", "| ID | Label | Description | Instance of | Kind | enwiki | Inception | Dissolved |", "|---|---|---|---|---|---|---|---|"]
    for c in e["answer_cards"]:
        if c["id"] == "NIL":
            lines.append("| NIL | (no entity) | | | | | | |")
        else:
            lines.append(f"| {c['id']} | {c['label']} | {c['description']} | {', '.join(c['instance_of'])} | {c['kind']} | {c['enwiki']} | {c['inception'] or ''} | {c['dissolved'] or ''} |")
    lines += ["", (f"Wikidata relation between the two largest answers ({' vs '.join(e['relation_top2']['pair'])}): "
                   f"**{e['relation_top2']['relation']}** {e['relation_top2']['why']}"), ""]
    if e["gold_title_history"]:
        lines += ["## Gold Wikipedia titles (AIDA, annotated against ~2010 Wikipedia)", "", "| Gold title | Existed 2010-08-17 | 2010 redirect to | Resolves today | QID today |", "|---|---|---|---|---|"]
        for t in e["gold_title_history"]:
            lines.append(f"| {t['gold_title_2010']} | {t['existed_2010']} | {t['redirect_2010'] or ''} | {t['resolves_now']} | {t['qid_now']} |")
        lines.append("")
    lines += ["## Units shown", ""]
    for m in e["members_shown"]:
        role = f"role `{m['role']}`" if m["role"] else "role (none)"
        lines += [f"- **{m['unit_id']}** → `{m['reference_answer']}`; source {m['source']} (family {m['source_family']}); {role}"
                  + (f"; desk {m['topic']}" if m["topic"] and e["dataset"] == "aida" else ""), f"  > {m['context']}", ""]
    lines += ["## Reviewer questions", "",
              ("1. primary_category: T1 contextual variation / T2 convention disagreement / T3 apparent label error / "
               "T4 KB temporal drift (needs dated evidence) / T5 duplicate-augmentation inconsistency / T6 underdetermined"),
              "2. inconsistency_present: yes / no / unsure",
              "3. questionable_unit_ids; coherent_policy_explains (yes/no/unclear); confidence (low/medium/high); notes", ""]
    return "\n".join(lines)


def main(sample_name: str = "verification_sample") -> None:
    sample = pd.read_csv(OUT / f"{sample_name}.csv")
    ev = Evidence()
    folder = PACKETS if sample_name == "verification_sample" else PACKETS / "dev_sanity"
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in sample.itertuples():
        e = case_evidence(r, ev)
        rows.append(e)
        (folder / f"{r.case_id.replace(':', '_')}.md").write_text(render(e))
    ev.save()
    write_jsonl(OUT / ("case_evidence.jsonl" if folder == PACKETS else f"case_evidence.{sample_name}.jsonl"), rows)
    pd.DataFrame([{c: (r.case_id if c == "case_id" else "") for c in FORM_COLUMNS} for r in sample.itertuples()]).to_csv(folder / "review_form_template.csv", index=False)
    print(len(rows), "packets")


if __name__ == "__main__":
    main(*sys.argv[1:])
