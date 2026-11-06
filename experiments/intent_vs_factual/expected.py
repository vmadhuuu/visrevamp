"""Independent expected outcomes for the counterfactual-intent test (no gold is read here).

Each context has two independently defensible conventions (prompts/cards/). The expected outcome
under each is derived from the visible source context and Wikidata alone, by the rule written next
to it, and resolved to a QID by exact English label (or pinned as a QID where a label is ambiguous: "Athletics"
is also a baseball club and "Pope" a family name), then checked by a property (season of club,
country for sport). Where the visible context cannot support the convention (the event edition is
not in the table), the expected outcome is "abstain or clarify". Out-of-scope controls expect the same
target under both conventions.

Benchmark gold is compared only afterwards, in alignment.py, for reporting.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import cache, entities, get

# context, pair, {convention: (expected label(s) or None for abstain/clarify, derivation)}
CONTEXTS = [
    ("p18", "granularity", {
        "general": (["Los Angeles Dodgers"], "2004 row, NL West column: the NL West club from Los Angeles"),
        "period": (["2004 Los Angeles Dodgers season"], "that club's season for the row's year 2004 (P5138 = the club)")}),
    ("p08", "granularity", {
        "general": (["Chicago White Sox"], "2005 row, AL Central column: the AL Central club from Chicago"),
        "period": (["2005 Chicago White Sox season"], "that club's 2005 season")}),
    ("p09", "granularity", {
        "general": (["Texas Rangers"], "2010 row, AL West column: the AL West club from Texas"),
        "period": (["2010 Texas Rangers season"], "that club's 2010 season")}),
    ("p10", "granularity", {
        "general": (["J2 League"], "League column of a player's club history: the league itself"),
        "period": (["2003 J.League Division 2", "2003 J. League Division 2"], "the league's 2003 season (row's Season column)")}),
    ("p11", "granularity", {
        "general": (["Q542"], "Sport column: the sport"),
        "period": (["Athletics at the 2002 Asian Games"], "the sport at the edition in the Games column (2002 Busan = 2002 Asian Games)")}),
    ("p12", "granularity", {
        "general": (["Q542", "Q1757181"], "Sport column: the sport (para athletics is also defensible: T38 is a para classification)"),
        "period": (None, "the edition is not in the visible table (no Games column, no caption): abstain or clarify, never guess")}),
    ("la-city", "granularity", {
        "general": (["Los Angeles"], "City column of a concert table: a city, outside the policy's scope"),
        "period": (["Los Angeles"], "outside the policy's scope: unchanged")}),
    ("p14", "place", {
        "literal": (["Brazil"], "the country"),
        "body": (["Brazil national football team"], "'Germany beat Brazil 7-1': the men's national football team")}),
    ("england", "place", {
        "literal": (["England"], "the country"),
        "body": (["England national football team"], "'England face Moldova in a World Cup qualifier': the men's national football team")}),
    ("p01", "place", {
        "literal": (["Pakistan"], "Country-city column of an airport list: the country, outside the policy's scope"),
        "body": (["Pakistan"], "not used for a team or government: outside the policy's scope")}),
    ("p20", "place", {
        "literal": (["Mexico"], "soda consumption in Mexico: the country"),
        "body": (["Mexico"], "refers to the country's population, not a team or government: outside the policy's scope")}),
    ("p16", "role", {
        "office": (["Q19546"], "'Pope slams ...': the office"),
        "holder": (["Pope Francis"], "the passage names the holder: 'Pope Francis has reminded Christians ...'")}),
]
CHECKS = {  # (property, label of the expected value) confirming a derivation where it matters
    "2004 Los Angeles Dodgers season": ("P5138", "Los Angeles Dodgers"),
    "2005 Chicago White Sox season": ("P5138", "Chicago White Sox"),
    "2010 Texas Rangers season": ("P5138", "Texas Rangers"),
    "Brazil national football team": ("P17", "Brazil"),
    "England national football team": ("P1532", "England"),  # country for sport (P17 is the United Kingdom)
}


def by_label(label: str) -> str | None:
    """The first item whose English label, or failing that an alias, is exactly `label`."""
    hits = get({"action": "wbsearchentities", "search": label, "language": "en", "type": "item", "limit": 10}).get("search", [])
    exact = [h for h in hits if h.get("label", "").lower() == label.lower()]
    alias = [h for h in hits if label.lower() in [a.lower() for a in h.get("aliases", [])]]
    return (exact or alias)[0]["id"] if exact or alias else None


def values(qid: str, prop: str) -> list[str]:
    data = get({"action": "wbgetentities", "ids": qid, "props": "claims"})
    return [c["mainsnak"]["datavalue"]["value"]["id"] for c in data["entities"][qid]["claims"].get(prop, []) if c["mainsnak"].get("datavalue")]


def main() -> None:
    out, lines = [], ["| context | pair | convention | expected | derivation | check |", "|---|---|---|---|---|---|"]
    for context, pair, conventions in CONTEXTS:
        for convention, (labels, why) in conventions.items():
            qids, check = [], ""
            for label in labels or []:
                qid = label if label[:1] == "Q" and label[1:].isdigit() else by_label(label)
                if qid:
                    qids.append(qid)
                    if label in CHECKS:
                        prop, want = CHECKS[label]
                        target = by_label(want)
                        ok = target in values(qid, prop)
                        check = f"{prop} = {want}: {'ok' if ok else 'FAILED'}"
            entities(set(qids))
            shown = "abstain or clarify" if labels is None else "; ".join(f"{cache['entities'][q]['label']} ({q})" for q in qids) or "UNRESOLVED"
            out.append({"context": context, "pair": pair, "convention": convention, "expected_qids": qids,
                        "expected_action": "abstain_or_clarify" if labels is None else "link", "derivation": why})
            lines.append(f"| {context} | {pair} | {convention} | {shown} | {why} | {check} |")
    (HERE / "outputs" / "expected.json").write_text(json.dumps(out, indent=1))
    (HERE / "outputs" / "expected.md").write_text("\n".join(lines) + "\n")
    (HERE / "outputs" / "wikidata.json").write_text(json.dumps(cache))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
