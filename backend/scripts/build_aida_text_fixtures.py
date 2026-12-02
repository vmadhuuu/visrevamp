"""AIDA CoNLL-YAGO (dev) as a text dataset like MSNBC and Reddit (docs/decisions.md 302).

AIDA has no stage-1 bundle: its mentions, ReFinED links and both expert annotations are the recorded
outputs of experiments/annotation_repair_feasibility. This adapter reads them into occurrences of the
bundle pipeline's shape and hands them to `build_text_dataset_fixtures.emit`, so AIDA gets exactly the
same treatment:

- Working annotation: ReFinED (aida_model) on every dev mention.
- AIDA and CleanCoNLL are evaluation gold, withheld from the review case
  (app/evaluation/gold/reference_planner/<case>.json); a reviewer sees neither.
- Opportunities: the same label-blind rule (inconsistent, low-confidence and NIL links of the AI run on a
  repeated surface, weighted by documents); no reference label ranks a surface.
- Features: the CoNLL NER tag and the label-free headline desk (as the stress-test fixtures).
- Gold isolation: a mention that a reviewer-visible fixture shows WITH its references (the hand-picked
  stress tests: England, OSCE, Wall Street, World Cup) is left out before selection, so no reviewer can
  read the withheld gold of an AIDA case there. Which mentions leave depends on fixture membership only.
- The withheld sources are labelled "AIDA original annotation" and "CleanCoNLL re-annotation", so a
  leak check can tell them from the corpus name.

Only DEV-split mentions are read; test-split mentions and labels never are. The five hand-picked
development stress tests (build_reference_planner_fixtures.py) are a separate, unlisted manifest.

Run (backend venv, from the repository root):
    backend/.venv/bin/python -I backend/scripts/build_aida_text_fixtures.py [--limit N]
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS.parent))
sys.path.insert(0, str(SCRIPTS))

from build_reference_planner_fixtures import AIDA_REFS, LICENSE_NOTE, desk_classes  # noqa: E402
from build_text_dataset_fixtures import (  # noqa: E402
    LIMIT,
    WINDOW,
    WORKING,
    candidate_label,
    emit,
    sha16,
)

from app.real_data.entity_labels import label_store  # noqa: E402

ROOT = SCRIPTS.parents[1]
EXP = ROOT / "experiments" / "annotation_repair_feasibility" / "data"
FILES = {
    "mentions": EXP / "corpus" / "aida_rf" / "mentions.parquet",
    "refined": EXP / "cache" / "refined" / "aida.parquet",
    "types": EXP / "cache" / "refined" / "types.parquet",
    "aida_gold": EXP / "gold" / "aida_rf" / "gold.parquet",
    "cleanconll_gold": EXP / "gold" / "aidaclean_rf" / "gold.parquet",
}
META = {
    "id": "aida-conll-yago",
    "name": "AIDA CoNLL-YAGO",
    "modality": "text",
    "task": "entity linking in news text",
    "split": "dev",
    "status": "prototype",
    "status_note": "Development-split Reuters mentions; AI links on the dataset's mention spans. "
                   "AIDA and CleanCoNLL are withheld as evaluation gold.",
    "source": {"corpus": "AIDA CoNLL-YAGO (Hoffart et al., 2011) via experiments/annotation_repair_feasibility"},
    "references": {
        "aida": {"label": "AIDA original annotation", "description": AIDA_REFS["aida"]},
        "cleanconll": {"label": "CleanCoNLL re-annotation", "description": AIDA_REFS["cleanconll"]},
    },
    "annotator_panel": None,
    "document_source": "AIDA CoNLL dev document (Reuters); one row per mention",
    "license_note": LICENSE_NOTE,
    "provider_inference": {
        "allowed": False,
        "reason": "Reuters RCV1 text (licensed): not sent to an external provider without explicit authorization "
                  "(REFERENCE_PROVIDER_AUTHORIZED_DATASETS).",
    },
}


def clip(left: str, right: str) -> dict[str, str]:
    """The bundle pipeline's context window (WINDOW characters, whole words) from AIDA's stored context."""
    if len(left) > WINDOW:
        left = left[-WINDOW:].split(" ", 1)[-1]
    if len(right) > WINDOW:
        right = right[:WINDOW].rsplit(" ", 1)[0]
    return {"left": re.sub(r"\s+", " ", left), "right": re.sub(r"\s+", " ", right)}


def shown_with_references() -> set[str]:
    """Mentions some reviewer-visible case shows with a label of a source this dataset withholds (the stress tests)."""
    from app.reference_planner.cases import case_ids, dataset_of, load_case

    return {o.id for case_id in case_ids() if dataset_of(case_id) != META["id"]
            for o in load_case(case_id).occurrences if set(o.references) & set(META["references"])}


def items() -> list[dict]:
    exposed = shown_with_references()
    m = pd.read_parquet(FILES["mentions"])
    desks = desk_classes(m)  # label-free; computed over the whole corpus like the stress-test fixtures
    m = m[m.split == "dev"].sort_values(["doc_id", "row"])
    refined = pd.read_parquet(FILES["refined"]).set_index("mention_id")
    titles = pd.read_parquet(FILES["types"]).set_index("qid").title.to_dict()
    gold = {"aida": pd.read_parquet(FILES["aida_gold"]).set_index("mention_id").gold,
            "cleanconll": pd.read_parquet(FILES["cleanconll_gold"]).set_index("mention_id").gold}
    store = label_store()

    def label(qid: object, title: object = None) -> dict:
        if not isinstance(qid, str) or not qid or qid == "NIL":
            return {"kind": "nil"}
        return {"kind": "entity", "id": qid, "title": titles.get(qid) or (title if isinstance(title, str) and title else qid)}

    out = []
    for r in m.itertuples():
        if r.mention_id not in refined.index:
            continue  # not linked: no working annotation to review
        if r.mention_id in exposed:
            continue  # its gold is reviewer-visible in a stress-test fixture
        link = refined.loc[r.mention_id]
        working = label(link.qid, link.title)
        candidates = [{"label": candidate_label(qid, working, store), "score": score}
                      for qid, _title, score in json.loads(link.top_k) if qid]
        out.append({
            "id": r.mention_id, "document_id": r.doc_id, "document_title": r.doc_title, "surface": r.mention,
            "context": clip(r.left_context or "", r.right_context or ""),
            "features": {"ner": r.type_tag, "desk": desks[r.mention_id]},
            "references": {name: label(g.get(r.mention_id)) for name, g in gold.items()},
            "predictions": [{"source": WORKING, "label": working, "score": float(link.score), "margin": None,
                             "candidates": candidates,
                             "provenance": {"model": "ReFinED aida_model, wikipedia entity set", "inference": "local"}}],
        })
    return out


def main(limit: int) -> None:
    inputs = {
        "dataset_source": META["source"],
        "inputs": {name: sha16(path) for name, path in FILES.items()},
        "working_annotation": "ReFinED (aida_model, wikipedia entity set) linking the dataset's mention spans, local inference "
                              "(recorded by experiments/annotation_repair_feasibility)",
        "split_policy": "dev mentions only; test-split mentions and labels are never read",
    }
    emit(META, items(), inputs, limit)


if __name__ == "__main__":
    args = sys.argv[1:]
    main(int(args[args.index("--limit") + 1]) if "--limit" in args else LIMIT)
