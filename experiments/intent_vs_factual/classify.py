"""Classify every audited mention as factual (A) or intent-governed (B), with explicit rules.

Evaluation-only. Rules read Wikidata types and labels of the AI's link and the gold (outputs/
wikidata.json, filled by audit.py); they never feed an agent.

B (convention): the AI's link and the gold are both defensible referents of the same cell or
  mention, differing by an annotation convention:
  - B:season      club/league/series vs one season of it (either direction)
  - B:event       a sport vs "<sport> at the <Games>" (the edition is mostly NOT in the visible table:
                  MAmmoTab keeps no page title, and captions are empty, so this is convention plus
                  missing source context)
  - B:metonymy    a country vs its national team; a venue/state vs an event held there
  - B:role        an office vs its holder
  - B:subteam     a university's athletics umbrella vs one sport's team
A (factual): the context and KG determine one target
  - A:candidates  gold already among the case's candidates (ranking / NIL threshold)
  - A:retrievable gold found by a context-only search
  - A:missing     not retrieved by either (missing retrieval or candidate generation)
noise: gold is a disambiguation page or otherwise unusable.
Also: for club-like cells, whether gold links seasons or clubs per population (is the convention
uniform within a kind of table?).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = json.loads((HERE / "outputs" / "audit.json").read_text())
wd = json.loads((HERE / "outputs" / "wikidata.json").read_text())["entities"]

SEASON = re.compile(r"\b(season|^\d{4}(–\d{2,4})? )", re.IGNORECASE)
EVENT = re.compile(r"\bat the \d{4}\b", re.IGNORECASE)
DISAMBIGUATION = "Q4167410"
NATIONAL_TEAM = re.compile(r"national (association )?football team|national team", re.IGNORECASE)
COUNTRY = re.compile(r"\bcountry\b|sovereign state", re.IGNORECASE)


def entity(key: str) -> dict:
    return wd.get(key.split(":", 1)[1], {}) if key.startswith("entity:") else {}


def classify(r: dict) -> str:
    ai = entity(r["ai"])
    golds = [entity(g) for g in r["gold"]]
    gold = golds[0] if golds else {}
    g_label, a_label = gold.get("label", ""), ai.get("label", "")
    g_desc, a_desc = gold.get("description", ""), ai.get("description", "")
    if DISAMBIGUATION in gold.get("p31", []):
        return "noise"
    if ai:
        related = r.get("related")
        if (SEASON.search(g_label) or "season" in g_desc.lower()) and (related or a_label.lower() in g_label.lower()):
            return "B:season"
        if (SEASON.search(a_label) or "season" in a_desc.lower()) and (related or g_label.lower() in a_label.lower()):
            return "B:season"
        if EVENT.search(g_label) and (a_label.lower() in g_label.lower() or related):
            return "B:event"
        if NATIONAL_TEAM.search(a_desc + a_label) and COUNTRY.search(g_desc):
            return "B:metonymy"
        if "race" in g_desc.lower() and r["surface"].lower() in g_desc.lower():
            return "B:metonymy"
        if "pope" in a_desc.lower() and "head of" in g_desc.lower():
            return "B:role"
        if "intercollegiate sports teams" in a_desc.lower() and "team of the university" in g_desc.lower():
            return "B:subteam"
    if r["in_candidates"]:
        return "A:candidates"
    if r.get("retrievable"):
        return "A:retrievable"
    return "A:missing"


def main() -> None:
    errors = [r for r in rows if not r["correct"]]
    for r in errors:
        r["class"] = classify(r)
    by_pop = defaultdict(Counter)
    for r in errors:
        by_pop[r["population"]][r["class"]] += 1
    totals = Counter(r["class"] for r in errors)
    lines = ["# Factual (A) vs intent-governed (B) errors in the held-out populations", "",
             f"{len(errors)} AI links not in gold, of {len(rows)} gold-labelled mentions.", "",
             "| class | mentions | retrievable by context search |", "|---|---|---|"]
    for cls in sorted(totals):
        lines.append(f"| {cls} | {totals[cls]} | {sum(r.get('retrievable', False) for r in errors if r['class'] == cls)} |")
    lines += ["", "| population | medium | errors | classes |", "|---|---|---|---|"]
    mediums = {r["population"]: r["medium"] for r in rows}
    for pop, counts in sorted(by_pop.items(), key=lambda kv: -sum(kv[1].values())):
        lines.append(f"| {pop} | {mediums[pop]} | {sum(counts.values())} | "
                     + ", ".join(f"{k} {v}" for k, v in counts.most_common()) + " |")
    # Is the club-vs-season choice uniform? For club-like cells, count gold seasons vs gold clubs.
    seasons, clubs = Counter(), Counter()
    for r in rows:
        gold = entity(r["gold"][0]) if r["gold"] else {}
        text = (gold.get("label", "") + " " + gold.get("description", "")).lower()
        if "season" in text and ("baseball" in text or "league" in text):
            seasons[r["population"]] += 1
        elif r["correct"] and re.search(r"baseball team|football club|basketball team|ice hockey team", entity(r["ai"]).get("description", "").lower()):
            clubs[r["population"]] += 1
    note = ("Club-like cells whose gold is a season vs a club, per population (MLB division tables link seasons "
            "throughout; the J2 League cells show the reverse, league over season, in another kind of table):")
    lines += ["", note, ""]
    for pop in sorted(set(seasons) | set(clubs)):
        lines.append(f"- {pop}: gold season {seasons[pop]}, gold club {clubs[pop]}")
    (HERE / "outputs" / "classes.md").write_text("\n".join(lines) + "\n")
    (HERE / "outputs" / "classes.json").write_text(json.dumps([{k: r[k] for k in ("population", "medium", "id", "surface", "ai", "gold",
                                                                                 "class", "retrievable", "ai_label", "gold_label")}
                                                              for r in errors], indent=1))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
