"""Author adjudication of every held-out B1 error and every changed-but-not-gold-correct B2 outcome.

These labels are the experimenter's judgment after reading the source context and Wikidata, not
gold and not observed reviewer behaviour. They separate gold-label matching from policy compliance:
`agent_defensible` = the agent's answer is a reasonable reading under some explicit policy.

Output: outputs/eval/adjudication.csv and adjudication_summary.json
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORPUS, OUT, write_json  # noqa: E402

CONV, GOLD_Q, NIL_DRIFT, DISAMB, RETRIEVAL, MISSING, KG = (
    "unspecified_semantic_convention", "potential_reference_label_problem", "nil_confusion_kb_time",
    "factual_disambiguation_error", "candidate_retrieval_failure", "missing_evidence", "kg_drift_or_synonym")

# (dataset, mention) -> (category, agent_defensible, fixable_by, note)
LABELS = {
    ("biodivtab", "Spayed Female"): (CONV, True, "reviewer convention", "gold links the head concept of compound cells (female); agent: not one entity"),
    ("biodivtab", "Unknown bird - medium"): (CONV, True, "reviewer convention", "gold links 'bird'"),
    ("biodivtab", "Isoleucine"): (GOLD_Q, True, "gold correction", "gold says L-methionine"),
    ("biodivtab", "Osmia bicornis"): (KG, True, "policy: accepted-name vs synonym", "gold uses synonym Osmia rufa item"),
    ("biodivtab", "1999/July"): (CONV, True, "reviewer convention", "gold splits into month + year; agent picks 'July 1999'"),
    ("biodivtab", "Threonine"): (GOLD_Q, True, "gold correction", "gold says L-asparagine"),
    ("biodivtab", "Chihuahua Shorthair Mix"): (CONV, True, "reviewer convention", "agent deferred; gold links the head breed"),
    ("biodivtab", "BUSINESS"): (GOLD_Q, True, "domain knowledge", "FAA strike data: 'BUSINESS' = business aviation, gold says Business Air"),
    ("biodivtab", "BUSINESS,GROTON-NEW LONDON AR"): (GOLD_Q, True, "domain knowledge", "multi-value cell; gold lists two items"),
    ("biodivtab", "16S ribosomal RNA"): (KG, True, "policy: specificity", "gold uses a sequence-specific item that is now unlabeled"),
    ("biodivtab", "Brown Tabby/White"): (CONV, True, "reviewer convention", "gold links component colours"),
    ("biodivtab", "Kanawha"): (CONV, True, "reviewer convention", "hydrologic-unit column: agent drainage basin, gold river"),
    ("biodivtab", "Allegheny"): (CONV, True, "reviewer convention", "same as Kanawha"),
    ("biodivtab", "Orange Tabby"): (CONV, True, "reviewer convention", "agent deferred; gold links 'orange'"),
    ("biodivtab", "Neutered Male Dog"): (CONV, True, "reviewer convention", "gold links dog/male components"),
    ("biodivtab", "Jul-2000"): (CONV, True, "reviewer convention", "gold month + year split"),
    ("biodivtab", "Susquehanna"): (CONV, True, "reviewer convention", "same as Kanawha"),
    ("biodivtab", "Intact Female"): (GOLD_Q, True, "gold correction", "gold says male"),
    ("toughtables", "Feo grig"): (MISSING, True, "more source context", "corrupted bank name; agent deferred, gold NIL"),
    ("aida", "Downing Street"): (CONV, True, "reviewer convention", "metonymy: gold 10 Downing Street"),
    ("aida", "Dan Crowley"): (DISAMB, False, "better retrieval/prompting", "wrong namesake in a rugby line-up (kept REL's link)"),
    ("aida", "CONNECTICUT"): (NIL_DRIFT, True, "policy: NIL definition", "gold NIL for an obvious in-KB state in a bond notice"),
    ("aida", "Zairean"): (CONV, True, "reviewer convention", "historical state Zaire vs gold DR Congo (Wikipedia redirect)"),
    ("aida", "Lang"): (NIL_DRIFT, True, "policy: NIL definition", "Ian Lang (UK trade secretary) in an OFT story; gold NIL"),
    ("aida", "EU"): (NIL_DRIFT, True, "policy: NIL definition", "gold NIL for European Union"),
    ("aida", "Ulker Spor"): (NIL_DRIFT, True, "policy: NIL definition", "club absent from 2010-era KB, present in Wikidata now"),
    ("aida", "Simec"): (MISSING, True, "candidate retrieval", "agent deferred; gold NIL"),
    ("aida", "Internet"): (GOLD_Q, True, "gold correction", "gold World Wide Web"),
    ("aida", "Gong Zichao"): (NIL_DRIFT, True, "policy: NIL definition", "misspelled badminton player found in Wikidata; gold NIL"),
    ("aida", "Carlsberg"): (CONV, True, "reviewer convention", "beer brand vs company granularity"),
    ("aida", "New Zealand"): (CONV, True, "reviewer convention", "country vs national team in a sports line-up (AIDA is inconsistent)"),
    ("aida", "Kinshasa"): (CONV, True, "reviewer convention", "capital-for-government metonymy; gold city"),
    # B2 changed-but-not-gold-correct outcomes
    ("toughtables", "Voicee"): (CONV, True, "reviewer convention", "agent 'human voice as musical instrument'; gold accepts 9 other items"),
    ("biodivtab", "Delaware"): (CONV, True, "reviewer convention", "agent drainage basin, gold river; boundary vs state column correct"),
    ("aida", "COSTA"): (NIL_DRIFT, True, "policy: NIL definition", "headline mention of footballer Costa; gold NIL"),
    ("aida", "England"): (CONV, True, "reviewer convention", "'England under-21 striker': agent U21 team, gold country"),
    ("aida", "St Louis"): (CONV, True, "reviewer convention", "NFL standings row; gold NIL"),
    ("aida", "ST LOUIS"): (CONV, True, "reviewer convention", "NFL standings row; gold NIL"),
}


def main() -> None:
    rows = []
    for ds in ("biodivtab", "toughtables", "aida"):
        occ = pd.read_parquet(CORPUS / ds / "occurrences.parquet").set_index("occ_id")
        link = pd.read_csv(OUT / "eval" / f"{ds}_link_heldout.csv")
        for r in link[~link.correct].itertuples():
            m = occ.loc[r.occ_id].mention
            cat, ok, fix, note = LABELS.get((ds, m), ("UNLABELED", None, None, None))
            rows.append({"dataset": ds, "experiment": "B1_link", "occ_id": r.occ_id, "mention": m, "agent": r.pred if isinstance(r.pred, str) else r.decision,
                         "gold": r.gold, "category": cat, "agent_defensible": ok, "fixable_by": fix, "note": note})
        rep = pd.read_csv(OUT / "eval" / f"{ds}_repair_heldout.csv")
        for r in rep[rep.changed & ~rep.after].itertuples():
            m = occ.loc[r.occ_id].mention
            cat, ok, fix, note = LABELS.get((ds, m), ("UNLABELED", None, None, None))
            rows.append({"dataset": ds, "experiment": "B2_repair_" + ("broken" if r.before else "wrong_to_wrong"), "occ_id": r.occ_id, "mention": m,
                         "agent": r.final if isinstance(r.final, str) else "NIL", "gold": r.gold, "category": cat, "agent_defensible": ok, "fixable_by": fix, "note": note})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "eval" / "adjudication.csv", index=False)
    summary = {f"{ds}|{exp}": dict(Counter(g.category)) | {"n": len(g), "agent_defensible": int(g.agent_defensible.fillna(False).sum())}
               for (ds, exp), g in df.groupby(["dataset", "experiment"])}
    write_json(OUT / "eval" / "adjudication_summary.json", summary)
    print(json.dumps(summary, indent=1))
    print("unlabeled:", df[df.category == "UNLABELED"][["dataset", "experiment", "mention", "agent", "gold"]].to_string())


if __name__ == "__main__":
    main()
