"""Freeze Phase 2 policy inputs from AIDA TRAIN only (before any evaluation run).

  policies/explicit_v1/<id>/v1.json   Condition C: statements written by the experimenter from the
                                      train statistics in outputs/dev_evidence (no testa/testb gold,
                                      no Phase 1 failure explanations in agent-visible text)
  policies/examples_v1.json           Condition D: corrected train examples, no rule text
  policies/inference_sample_v1.json   Condition B: bounded annotated train sample for inference
Example surfaces exclude every evaluation population key, except 'yugoslavia', which is the only
historical-state evidence in train (flagged as a seen surface in all analyses).
"""

from __future__ import annotations

import json
import random
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from policy import Policy, PolicyStore  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "outputs" / "dev_evidence"
POL = ROOT / "policies"
NOW = datetime.now(UTC).isoformat()
AUTHOR = "experimenter (from AIDA train evidence only)"
SEED = 20261027
EVAL_SURFACES: list[str] = []


def pattern(s: str) -> str:
    m = re.search(r"\[\[(.+?)\]\]", s)
    if not m:
        return "unknown"
    pre, post = s[: m.start()], s[m.end():]
    if re.search(r"\(\s*$", pre) and re.match(r"\s*\)", post):
        return "parenthetical"
    if re.match(r"\s*\d{4}-\d\d-\d\d", post) or re.search(r"[A-Z]{3,}\s*,\s*$", pre):
        return "dateline"
    if re.match(r"\s*\d+(\s|-)", post) or re.search(r"\d\s*$", pre):
        return "score"
    if re.match(r"\s*(beat|beats|drew|lost|won|defeated|overcame|thrashed|held|edged|routed)\b", post, re.I) or re.search(r"\b(against|v|vs|versus)\s*$", pre, re.I):
        return "match"
    if re.match(r"\s*(international|captain|coach|striker|full-back|midfielder|defender|goalkeeper|winger|forward|skipper|batsman|bowler|player)\b", post, re.I):
        return "affiliation"
    return "other"


_TA = None


def centred(occ_id: str, width: int = 320) -> str:
    """The full sentence, cropped to a window centred on the [[mention]] (v1 truncated at 260 chars
    from the sentence start, which dropped the mention from some long results tables)."""
    global _TA
    import pandas as pd
    if _TA is None:
        P1 = ROOT.parent / "general_entity_link_repair"
        sys.path.insert(0, str(P1 / "src"))
        from adapters import TextAdapter
        _TA = (TextAdapter("aida"), pd.read_parquet(P1 / "data/corpus/aida/occurrences.parquet").set_index("occ_id", drop=False))
    ta, occ = _TA
    s = ta.render(occ.loc[occ_id], "compact")["sentence_with_mention_marked"]
    i = s.index("[[")
    lo = max(0, i - width // 2)
    return ("…" if lo else "") + s[lo:lo + width] + ("…" if lo + width < len(s) else "")


def pick(rel: str, want, n: int, exclude: set[str], rng: random.Random) -> list[dict]:
    items = json.loads((EV / f"{rel}.json").read_text())
    pool = [(it["key"], e) for it in items if it["key"] not in exclude for e in it["examples"] if want(it["key"], e)]
    # v3: also drop examples whose context mentions any evaluation surface (incidental co-mentions)
    surf = [re.compile(r"\b" + re.escape(k) + r"\b", re.I) for k in EVAL_SURFACES]
    pool = [(k, e) for k, e in pool if not any(r.search(centred(e["occ_id"])) for r in surf)]
    rng.shuffle(pool)
    out, seen = [], set()
    for key, e in pool:
        if key in seen:
            continue
        seen.add(key)
        out.append({"occ_id": e["occ_id"], "mention": key, "context": centred(e["occ_id"]), "target": e["gold"], "target_label": e.get("gold_label"),
                    "split": "train", "topic": e["topic"], "kind": e["gold_kind"]})
        if len(out) == n:
            break
    return out


def main() -> None:
    eval_pops = json.loads((ROOT / "outputs/eval/populations.json").read_text())["populations"]
    exclude = {p["population_key"] for p in eval_pops} - {"yugoslavia"}
    EVAL_SURFACES[:] = sorted(exclude)
    rng = random.Random(SEED)
    # --- supporting examples (train) per sub-rule
    team_score = pick("place_vs_team", lambda k, e: e["gold_kind"] == "team" and pattern(e["sentence"]) == "score" and e["topic"] != "NONE", 2, exclude, rng)
    team_match = pick("place_vs_team", lambda k, e: e["gold_kind"] == "team" and pattern(e["sentence"]) == "match" and e["topic"] != "NONE", 2, exclude, rng)
    place_dateline = pick("place_vs_team", lambda k, e: e["gold_kind"] == "place" and pattern(e["sentence"]) == "dateline" and e["topic"] != "NONE", 1, exclude, rng)
    place_paren = pick("place_vs_team", lambda k, e: e["gold_kind"] == "place" and pattern(e["sentence"]) == "parenthetical", 2, exclude, rng)
    demonym_country = pick("nil_vs_linked", lambda k, e: k in {"italian", "american", "british", "russian", "australian"} and e["gold_kind"] == "place", 2, exclude, rng)
    demonym_nil = pick("nil_vs_linked", lambda k, e: k in {"russian", "american", "australian"} and e["gold"] == "NIL", 1, exclude, rng)
    historical = pick("historical_state", lambda k, e: k == "yugoslavia" and e["gold_kind"] == "historical_state", 1, set(), rng)
    nil_person = pick("nil_vs_linked", lambda k, e: k in {"yeltsin", "johnson", "lewis", "david", "brady"} and e["gold"] == "NIL", 2, exclude, rng)

    def ex(items):
        return [{k: v for k, v in i.items() if k in ("occ_id", "mention", "context", "target", "target_label", "split")} for i in items]

    store = PolicyStore(POL / "explicit_v3_unused")
    policies = [
        Policy(policy_id="sports-metonymy", version=1, category="metonymy", source="explicit", approval_state="approved", rule_type="dataset_convention",
               statement="In sports reporting, a place name (country, county, state or city) that names a competing side denotes that side's team: link the team item for the sport and level the context indicates (the national team in that sport, the county cricket club, the city's club in the league concerned).",
               target_relation={"from_kind": "place", "to_kind": "sports team", "relation": "place name used for the team representing it"},
               applicable_context=["sports articles, results, standings, fixtures and scorecards", "the mention is a side in a match (subject or object of beat/drew/lost/won, follows 'v' or 'against')", "the mention is a row or entry in standings or score listings", "the mention names a squad or side"],
               exceptions=["datelines such as 'SYDNEY 1996-08-22' denote the place", "nationality designations of individual competitors, e.g. 'Name ( Country )' or 'Name of Country', denote the country", "venues and locations ('in Sydney', 'at the stadium in Moscow') denote the place", "non-sports news denotes the place"],
               unresolved_choices=["'Country <role>' modifiers such as 'Country captain X' or 'Country striker X': training evidence is split (26 team vs 13 country); prefer the team, with low confidence"],
               conflict_resolution="If the specific team item for that sport and level cannot be identified with the tools, keep the current link rather than relinking to a different or generic team.",
               evidence={"derived_from_split": "aida-train", "strength": "strong", "statistics": {"populations": 136, "occurrences": 3428, "dateline_place": "340/341", "parenthetical_place": "106/117 (sports)", "score_team": "251/278 (sports)", "match_team": "87/106 (sports)", "affiliation_team": "26/39 (sports)", "non_sports_place": "593/616"}},
               supporting_examples=ex(team_score + team_match + place_dateline + place_paren), provenance={"created_at": NOW, "author": AUTHOR}),
        Policy(policy_id="demonym-nationality", version=1, category="metonymy", source="explicit", approval_state="approved", rule_type="dataset_convention",
               statement="A nationality adjective or demonym (e.g. 'Italian', 'Dutchman', 'Rwandan') that refers to a country's government, people, institutions or things links to the country item, not to the language or the ethnic group.",
               target_relation={"from_kind": "language or people", "to_kind": "country", "relation": "demonym for its country"},
               applicable_context=["adjectival or nominal demonyms in news text"],
               exceptions=["a demonym used as a noun for one specific unnamed individual ('the Russian clocked 2:28') is NIL", "explicit references to the language itself ('speaks Turkish') link the language"],
               conflict_resolution="If the country cannot be identified unambiguously, keep the current link.",
               evidence={"derived_from_split": "aida-train", "strength": "moderate", "statistics": {"russian": "Russia 89, NIL 4 (unnamed athlete)", "british": "United Kingdom 133", "italian": "Italy 31", "american": "United States 36"}},
               supporting_examples=ex(demonym_country + demonym_nil), provenance={"created_at": NOW, "author": AUTHOR}),
        Policy(policy_id="geopolitical-name-resolution", version=1, category="historical_entity", source="explicit", approval_state="approved", rule_type="dataset_convention",
               statement="Link a political or geographic name to the item for the English Wikipedia article that the name itself resolves to; do not pick a period-specific state item because of the article's date. If the name redirects on English Wikipedia to a successor state's article, link the successor.",
               target_relation={"from_kind": "period-specific state", "to_kind": "entity of the Wikipedia article the name resolves to", "relation": "naming convention"},
               applicable_context=["names and adjectives of countries, states and political entities, including dissolved or renamed ones"],
               exceptions=["explicitly historical references to a clearly delimited period entity, when that entity has its own article under that name"],
               conflict_resolution="If unsure which article the name resolves to, keep the current link.",
               evidence={"derived_from_split": "aida-train", "strength": "weak", "statistics": {"yugoslavia_1996_reporting": "Yugoslavia (Q36704) 15 of 16", "train_populations": 2}},
               supporting_examples=ex(historical), provenance={"created_at": NOW, "author": AUTHOR, "note": "Only 2 train populations; weak evidence."}),
        Policy(policy_id="nil-reference-kb", version=1, category="nil_convention", source="explicit", approval_state="approved", rule_type="dataset_convention",
               statement="NIL means the entity is absent from the reference knowledge base (English Wikipedia as of about 2010), not absent from today's Wikidata. Link only to items that have an English Wikipedia article (check enwiki_title with inspect_entity); otherwise use NIL.",
               target_relation={"from_kind": "current Wikidata item", "to_kind": "NIL", "relation": "reference-KB membership"},
               applicable_context=["any mention whose best candidate is obscure or lacks an English Wikipedia article", "people referred to only by a title and surname whose identity the text does not establish ('Mrs Yeltsin')"],
               exceptions=["well-known entities that clearly had an English Wikipedia article by 2010 stay linked"],
               conflict_resolution="If you cannot tell whether the entity was in the reference knowledge base, keep the current link.",
               evidence={"derived_from_split": "aida-train", "strength": "moderate", "statistics": {"nil_share_train": "about 20% of mentions", "nil_vs_linked_populations": 112}},
               supporting_examples=ex(nil_person), provenance={"created_at": NOW, "author": AUTHOR}),
    ]
    for p in policies:
        store.save(p)
    unresolved = Policy(policy_id="event-edition-granularity", version=1, category="granularity", source="explicit", approval_state="unresolved", rule_type="unresolved",
                        statement="No convention established for a recurring event versus a specific edition (e.g. 'World Cup' linked to the 1998 edition in 8 train cases and to the tournament series in 3; 'Olympic' to the series 20 times and to the 1996 Games 9 times).",
                        applicable_context=["recurring sports events and their editions"], conflict_resolution="Not given to agents; recorded as an unresolved dataset choice.",
                        evidence={"derived_from_split": "aida-train", "strength": "none", "statistics": {"populations": 7}}, provenance={"created_at": NOW, "author": AUTHOR})
    PolicyStore(POL / "unresolved_v3_unused").save(unresolved)
    # Condition D: corrected examples only (same examples as C's supporting examples, no rule text)
    examples = team_score + team_match + place_dateline + place_paren + demonym_country + demonym_nil + historical + nil_person
    (POL / "examples_v3.json").write_text(json.dumps([{k: e[k] for k in ("occ_id", "mention", "context", "target", "target_label", "topic")} for e in examples], indent=1, ensure_ascii=False))
    # Condition B: bounded annotated train sample, stratified by relation type, label-blind w.r.t. evaluation
    sample = []
    for rel, n in (("place_vs_team", 24), ("nil_vs_linked", 18), ("event_edition", 8), ("historical_state", 4)):
        sample += pick(rel, lambda k, e: True, n, exclude, rng)
    (POL / "inference_sample_v3_unused.json").write_text(json.dumps(sample, indent=1, ensure_ascii=False))
    print("policies", [p.policy_id for p in policies], "examples", len(examples), "inference sample", len(sample))
    for e in examples:
        print(f"  D {e['mention']:12} -> {e['target_label'] or 'NIL'} | {e['context'][:110]}")


if __name__ == "__main__":
    main()
