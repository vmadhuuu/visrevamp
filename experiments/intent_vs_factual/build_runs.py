"""Render every planned run's exact inputs to outputs/runs.jsonl (no API call is made).

Part 1, diagnostic: the 20 pilot cases, no policy (C0).
Part 2, counterfactual intent: 12 contexts (10 of them from Part 1, whose C0 run is shared, plus the
AIDA England soccer mention and a Los Angeles city cell), each under both conventions of its pair.

Inputs never contain gold, hyperlinks or the audit class: the case is built from the agent-visible
fields only (select_pilot.visible), the AIDA mention's current link is ReFinED's prediction, entity
labels are read from Wikidata by QID, and a final check rejects any run whose text names a
benchmark, gold or Wikipedia.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from audit import cache, entities
from select_pilot import visible

PROMPTS = HERE / "prompts"
SYSTEM = (PROMPTS / "system.txt").read_text().strip()
TOOLS = json.loads((PROMPTS / "tools.json").read_text())
CARDS = {"granularity": ("granularity_general", "granularity_period"), "place": ("place_literal", "place_body"),
         "role": ("role_office", "role_holder")}
FORBIDDEN = re.compile(r"benchmark|\bgold\b|ground truth|wikipedia|https?://|mammotab|semtab|\[\[", re.IGNORECASE)


def label(item: dict) -> str:
    """An entity as "<Wikidata label> (QID)". Labels come from Wikidata by QID, not from the fixtures:
    the text fixtures give every ReFinED candidate its top prediction's title (a builder bug)."""
    if item.get("kind") != "entity":
        return "none (NIL)"
    return f"{cache['entities'].get(item['id'], {}).get('label') or item.get('title') or item['id']} ({item['id']})"


def render(case: dict, policy: str) -> str:
    candidates = "; ".join(label(c) for c in case["candidates"]) or "(none)"
    if case["medium"] == "table":
        rows = "\n".join(f"{'→' if i == case['row_of_cell'] else ' '} {' | '.join(row)}" for i, row in enumerate(case["rows"]))
        headers = " | ".join(h or "(no header)" for h in case["headers"])
        return (PROMPTS / "user_table.txt").read_text().format(
            policy=policy, title=case["document_title"], caption=case["caption"] or "(none)", headers=headers, rows=rows,
            surface=case["surface"], column=case["headers"][case["column_of_cell"]], current=label(case["current_link"]),
            candidates=candidates).strip()
    return (PROMPTS / "user_text.txt").read_text().format(
        policy=policy, title=case["document_title"], before=case["before"], after=case["after"], surface=case["surface"],
        current=label(case["current_link"]), candidates=candidates).strip()


def extra_cases() -> dict[str, dict]:
    england = json.loads((ROOT / "backend/app/reference_planner/fixtures/england.json").read_text())
    o = next(o for o in england["occurrences"] if o["id"] == "aida:1078:16")
    refined = next(p for p in o["predictions"] if p["source"] == "refined")
    mention = {**o, "predictions": [refined]}  # the AI's link under review; AIDA's own label is the benchmark here
    la = json.loads((ROOT / "backend/app/reference_planner/fixtures/mammotab-los-angeles.json").read_text())
    city = next(c for c in la["occurrences"] if c["id"] == "mammotab:2YJWEWJG:30:1")
    return {"england": {"case": "england", **visible(mention)}, "la-city": {"case": "la-city", **visible(city)}}


def main() -> None:
    cases = {json.loads(line)["case"]: json.loads(line) for line in (HERE / "outputs" / "pilot_inputs.jsonl").read_text().splitlines()}
    cases |= extra_cases()
    entities({i["id"] for c in cases.values() for i in [c["current_link"], *c["candidates"]] if i.get("kind") == "entity"})
    none = (PROMPTS / "policy_none.txt").read_text().strip()
    expected = json.loads((HERE / "outputs" / "expected.json").read_text())
    pairs = {e["context"]: e["pair"] for e in expected}
    runs = [{"run": f"{c}|C0", "part": 1 if c in cases and c.startswith("p") else 2, "context": c, "condition": "none",
             "system": SYSTEM, "user": render(cases[c], none)} for c in cases if c.startswith("p") or c in pairs]
    for context, pair in pairs.items():
        for card in CARDS[pair]:
            policy = (PROMPTS / "cards" / f"{card}.txt").read_text().strip()
            runs.append({"run": f"{context}|{card}", "part": 2, "context": context, "condition": card,
                         "system": SYSTEM, "user": render(cases[context], policy)})
    for run in runs:
        bad = FORBIDDEN.search(run["system"] + run["user"])
        if bad:
            raise SystemExit(f"{run['run']}: forbidden text {bad.group(0)!r} in the agent input")
    (HERE / "outputs" / "runs.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in runs))
    tools_chars = len(json.dumps(TOOLS))
    sizes = [len(r["system"]) + len(r["user"]) + tools_chars for r in runs]
    print(f"runs: {len(runs)} (part 1 C0: {sum(r['condition'] == 'none' and r['context'].startswith('p') for r in runs)}, "
          f"extra C0: {sum(r['condition'] == 'none' and not r['context'].startswith('p') for r in runs)}, "
          f"convention runs: {sum(r['condition'] != 'none' for r in runs)})")
    print(f"first-turn input characters: min {min(sizes)}, mean {sum(sizes) / len(sizes):.0f}, max {max(sizes)}")


if __name__ == "__main__":
    main()
