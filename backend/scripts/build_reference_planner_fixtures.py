"""Build the reference-planner development stress tests from recorded AIDA experiment data.

The cases are development stress tests for a dataset-agnostic interface, not special cases of it, and
not the AIDA dataset a reviewer opens: they were hand-picked where the two expert references disagree,
so they live in their own development-fixture manifest (`aida-stress-tests`, unlisted in the dataset
selector). The AIDA dataset itself is built label-blind like MSNBC and Reddit, with both references
withheld (build_aida_text_fixtures.py, docs/decisions.md 302). The stress tests are:
OSCE (NIL / reference disagreement), Wall Street (tutorial), World Cup (granularity ambiguity),
England (multi-target interpretation) and Washington (ordinary corrections with ONE AI source and
no reference: the working annotation is ReFinED's output and there is nothing to compare it with
but its own candidates).

Every value is copied from files produced by experiments/annotation_repair_feasibility; nothing is
written by hand:
- mentions, document titles and source context: data/corpus/aida_rf/mentions.parquet (AIDA CoNLL)
- reference labels: data/gold/aida_rf (original AIDA) and data/gold/aidaclean_rf (CleanCoNLL)
- AI predictions: data/cache/refined/aida.parquet (ReFinED, aida_model) and data/corpus/aida
  (the experiment's context-free prior linker)
- entity titles: data/cache/refined/types.parquet (ReFinED's Wikidata titles)

Only DEV-split mentions are used (the held-out test split is never read for labels); the two
test-split "Wall Street" mentions are therefore excluded. Reference-usage counts (how often a
reference links the same entity elsewhere) use train + dev for AIDA and dev only for CleanCoNLL,
whose re-annotation our copy aligns only for dev/test (its train labels are AIDA's).

Run (backend venv, from the repository root):
    backend/.venv/bin/python -I backend/scripts/build_reference_planner_fixtures.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments" / "annotation_repair_feasibility" / "data"
OUT = ROOT / "backend" / "app" / "reference_planner" / "fixtures"
CONTEXT_CHARS = 140
AIDA_REFS = {
    "aida": "AIDA CoNLL-YAGO original expert annotation (Hoffart et al., 2011)",
    "cleanconll": "CleanCoNLL expert re-annotation (Rücker & Akbik, EMNLP 2023)",
}
CASES = {
    "osce": {
        "key": "osce",
        "title": "OSCE: linked or NIL?",
        "description": "ReFinED links every OSCE mention; original AIDA leaves all of them NIL; "
        "CleanCoNLL links most but leaves some NIL, including inside a document where it links others.",
    },
    "wall-street": {
        "key": "wall street",
        "title": "Wall Street: the street or the exchange?",
        "description": "The two references assign Wall Street and the New York Stock Exchange "
        "differently across, and within, documents; ReFinED mostly predicts the street.",
    },
    "world-cup": {
        "key": "world cup",
        "title": "World Cup: which competition, and which edition?",
        "description": "Mentions of a World Cup across sports reports; sources differ on the competition "
        "and on edition vs series.",
    },
    "england": {
        "key": "england",
        "title": "England: the country or a national team?",
        "description": "England across cricket, soccer, golf and news reports; the same text names the "
        "country or a sport's national team depending on context.",
    },
    "washington": {
        "key": "washington",
        "title": "Washington: AI links under review",
        "description": "ReFinED's links for Washington, reviewed without any reference annotation; "
        "corrections come from the linker's own candidates.",
        "working": "refined",
        "references": {"refined": "ReFinED (aida_model) links: the AI annotation under repair"},
        "predictions": ["refined"],
    },
}
DATASET = {
    "id": "aida-stress-tests",
    "name": "AIDA reference stress tests",
    "modality": "text",
    "task": "entity linking in news text",
    "split": "dev",
    "status": "prototype",
    "status_note": "Hand-picked development-split mentions where the AIDA and CleanCoNLL references disagree: "
                   "development stress tests for the planner, not a discovered review queue.",
    "annotation_versions": [
        {"source": "aida", "kind": "reference", "label": "AIDA", "description": AIDA_REFS["aida"]},
        {"source": "cleanconll", "kind": "reference", "label": "CleanCoNLL", "description": AIDA_REFS["cleanconll"]},
        {"source": "refined", "kind": "prediction", "label": "ReFinED", "description": "AI entity linker (ReFinED, aida_model)"},
        {"source": "prior_linker", "kind": "prediction", "label": "Prior linker", "description": "context-free baseline linker (feasibility experiment)"},
    ],
    "cases": sorted(CASES),
}
LICENSE_NOTE = (
    "Context snippets are short excerpts of Reuters RCV1 text via AIDA CoNLL-YAGO, which is licensed; "
    "keep this repository private or strip the context fields before publishing."
)
# Workspace identity (region_bridge): AIDA keeps the dataset id its regions were first created with.
DATASET |= {"workspace_dataset_id": "reference-planner-aida-dev",
            "document_source": "AIDA CoNLL dev document (Reuters); one row per mention",
            "license_note": LICENSE_NOTE,
            # Nothing is withheld: AIDA (under repair) and CleanCoNLL are both published expert
            # annotations, shown as competing references; these cases measure no repair accuracy.
            "evaluation_withheld": [],
            "provider_inference": {
                "allowed": False,
                "reason": "Reuters RCV1 text (licensed): not sent to an external provider without explicit "
                          "authorization (REFERENCE_PROVIDER_AUTHORIZED_DATASETS).",
            }}


def desk_classes(m: pd.DataFrame, min_docs: int = 5) -> pd.Series:
    """Label-free context class per mention: the headline prefix before a dash ("SOCCER -",
    "ALPINE SKIING-") when it recurs in at least `min_docs` documents; otherwise "NEWS". It reads
    document titles only, never a label."""
    prefix = m.doc_title.str.extract(r"^([A-Z][A-Z .'&/]{1,30}?)\s*-")[0].str.strip()
    counts = prefix.groupby(m.doc_id).first().value_counts()
    recurring = set(counts[counts >= min_docs].index)
    return pd.Series(prefix.where(prefix.isin(recurring)).fillna("NEWS").to_numpy(), index=m.mention_id)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> None:
    files = {
        "mentions": EXP / "corpus" / "aida_rf" / "mentions.parquet",
        "prior_linker": EXP / "corpus" / "aida" / "mentions.parquet",
        "aida_gold": EXP / "gold" / "aida_rf" / "gold.parquet",
        "cleanconll_gold": EXP / "gold" / "aidaclean_rf" / "gold.parquet",
        "refined": EXP / "cache" / "refined" / "aida.parquet",
        "types": EXP / "cache" / "refined" / "types.parquet",
    }
    m = pd.read_parquet(files["mentions"])
    prior = pd.read_parquet(files["prior_linker"]).set_index("mention_id")
    gold = {
        "aida": pd.read_parquet(files["aida_gold"]).set_index("mention_id").gold,
        "cleanconll": pd.read_parquet(files["cleanconll_gold"]).set_index("mention_id").gold,
    }
    refined = pd.read_parquet(files["refined"]).set_index("mention_id")
    desks = desk_classes(m)
    titles = pd.read_parquet(files["types"]).set_index("qid").title.to_dict()
    # train + dev only: mentions of the test split never contribute evidence
    test_ids = set(m[m.split == "test"].mention_id)
    dev_ids = set(m[m.split == "dev"].mention_id)

    def label(value: str | None) -> dict:
        if value is None or value == "NIL" or (isinstance(value, float)):
            return {"kind": "nil"}
        return {"kind": "entity", "id": value, "title": titles.get(value) or value}

    OUT.mkdir(parents=True, exist_ok=True)
    for case_id, spec in CASES.items():
        rows = m[(m.key == spec["key"]) & (m.split == "dev")].sort_values(["doc_id", "row"])
        occurrences, entities = [], set()
        for r in rows.itertuples():
            rf = refined.loc[r.mention_id]
            top_k = [{"label": label(q), "score": round(float(s), 4)} for q, _t, s in json.loads(rf.top_k) if q]
            working = spec.get("working", "aida")
            refs = ({name: label(g.get(r.mention_id)) for name, g in gold.items()} if working == "aida"
                    else {working: label(r.initial)})
            entities |= {lab["id"] for lab in refs.values() if lab["kind"] == "entity"}
            preds = [
                {"source": "refined", "label": label(r.initial), "score": round(float(rf.score), 4),
                 "margin": round(float(r.initial_margin), 4), "candidates": top_k,
                 "provenance": {"model": "ReFinED aida_model", "entity_set": "wikipedia"}},
                {"source": "prior_linker", "label": label(prior.initial.get(r.mention_id)), "score": None,
                 "margin": round(float(prior.initial_margin.get(r.mention_id, 0.0)), 4), "candidates": [],
                 "provenance": {"model": "context-free prior linker (feasibility experiment)"}},
            ]
            preds = [p for p in preds if p["source"] in spec.get("predictions", ["refined", "prior_linker"])]
            entities |= {p["label"]["id"] for p in preds if p["label"]["kind"] == "entity"}
            occurrences.append({
                "id": r.mention_id,
                "document_id": r.doc_id,
                "document_title": r.doc_title,
                "surface": r.mention,
                "context": {"left": r.left_context[-CONTEXT_CHARS:], "right": r.right_context[:CONTEXT_CHARS]},
                "features": {"ner": r.type_tag, "desk": desks[r.mention_id], "split": r.split},
                "references": refs,
                "predictions": preds,
            })
        usage = []
        for name, g in (gold.items() if spec.get("working", "aida") == "aida" else []):
            # CleanCoNLL re-annotated (and our copy aligns) only dev/test; its train labels are AIDA's.
            scope = "train+dev" if name == "aida" else "dev"
            allowed = g[g.index.isin(dev_ids) | (scope == "train+dev") & ~g.index.isin(test_ids | dev_ids)]
            for entity in sorted(entities):
                usage.append({"reference": name, "entity_id": entity, "title": titles.get(entity, entity),
                              "counted_over": scope, "linked_mentions": int((allowed == entity).sum())})
        payload = {
            "id": case_id,
            "title": spec["title"],
            "description": spec["description"],
            "working_reference": spec.get("working", "aida"),
            "references": spec.get("references", AIDA_REFS),
            "occurrences": occurrences,
            "reference_usage": usage,
            "provenance": {
                "generator": "backend/scripts/build_reference_planner_fixtures.py",
                "split_policy": "dev mentions only; test-split mentions and labels are never read for this case",
                "excluded_test_mentions": int(((m.key == spec["key"]) & (m.split == "test")).sum()),
                "sources": {k: {"path": str(p.relative_to(ROOT)), "sha256_16": _digest(p)} for k, p in files.items()},
                "license_note": LICENSE_NOTE,
            },
        }
        (OUT / f"{case_id}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
        print(case_id, len(occurrences), "occurrences,", rows.doc_id.nunique(), "documents")
    # The corpus the cases come from, kept beside them (not inside: case digests stay unchanged).
    (OUT / "datasets").mkdir(exist_ok=True)
    (OUT / "datasets" / f"{DATASET['id']}.json").write_text(json.dumps(DATASET, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
