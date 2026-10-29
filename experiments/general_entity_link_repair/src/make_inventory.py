"""Write outputs/audit/dataset_inventory.csv: provenance facts plus counts from the import summaries."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CORPUS, OUT  # noqa: E402

FACTS = [
    {"dataset": "toughtables", "name": "Tough Tables (2T) WD", "status": "loaded", "source": "https://zenodo.org/records/7419275 (v3.0, 2021-06-30)",
     "local_copy": "data/manifests/external/ToughTables-WD_v3 (pre-existing in repo)", "license": "CC BY 4.0 (component sources listed on Zenodo)",
     "target_kb": "Wikidata 20220521 snapshot", "gold_format": "table,row,col -> space-separated acceptable QIDs (many alternatives per cell)",
     "nil_convention": "cells without QID (0.55% of targets)", "context": "benchmark headers anonymized (col0..); real headers + file titles recovered for 124/180 tables by label-blind content matching to the 2T GitHub source CSVs (URI columns discarded)",
     "augmentation": "41 tables are tough/misspelled synthetic-noise copies; 60 label-blind source families; 22 families span the official Valid/Test split",
     "existing_links": "C: only reference annotations (bundled DreamTeam submission is a 7-row example)", "initial_links_used": "context-free Wikidata wbsearchentities top-1 (lookup)"},
    {"dataset": "biodivtab", "name": "BioDivTab (SemTab 2021 R3)", "status": "loaded", "source": "https://github.com/fusion-jena/BiodivTab (Zenodo 10.5281/zenodo.6461556), v0.2",
     "local_copy": "data/manifests/external/BiodivTab (pre-existing in repo)", "license": "CC BY 4.0 (data), Apache-2.0 (code)",
     "target_kb": "Wikidata (2021)", "gold_format": "GT (table,col,raw_row) vs targets (table,raw_row,col); raw row 0 is the header and header cells are targets; some cells accept 'NIL,Q...'",
     "nil_convention": "'NIL' tokens; 0.05% of non-header targets", "context": "authentic column headers in all tables; no titles/captions",
     "augmentation": "13 collected tables + 37 augmented derivatives; label-blind clustering recovers exactly 13 families",
     "existing_links": "B (weak): 211 predictions from an interactive Codex session in backend/data/visrevamp.db; not reproducible, not used", "initial_links_used": "context-free Wikidata wbsearchentities top-1 (lookup)"},
    {"dataset": "aida", "name": "AIDA CoNLL-YAGO (Wikidata mapping)", "status": "loaded (derivative)", "source": "official annotations: mpi-inf.mpg.de AIDA downloads (zip returns HTTP 403 to scripted download); text+QIDs: huggingface.co/datasets/cyanic-selkie/aida-conll-yago-wikidata rev 577cd1ae",
     "local_copy": "experiments/general_entity_link_repair/data/raw/aida_wikidata_hf", "license": "annotations CC BY-SA 3.0; underlying CoNLL-2003 Reuters text is under the Reuters RCV1 agreement and is redistributed by the HF derivative (licensing caveat)",
     "target_kb": "Wikidata QIDs generated from Wikipedia titles (2023-03 dumps); 400/400 sampled distinct entities re-verified against live enwiki pageprops",
     "gold_format": "byte spans + qid/pageid/title per mention", "nil_convention": "qid null (20.4% of mentions); NIL and unmappable titles are not distinguishable in the derivative (0 title-without-qid rows)",
     "context": "full news article text, headline, CoNLL NER tags", "augmentation": "1 duplicated-text document group; repetition driven by sports results/listings",
     "existing_links": "C: only reference annotations", "initial_links_used": "REL public API (wiki-2019 ED models, trained on AIDA train) on the dataset's mention spans"},
    {"dataset": "wikiwiki", "name": "WikiWiki (amazon-science)", "status": "BLOCKED", "source": "https://github.com/amazon-science/wikiwiki-dataset; data at s3://wiki-wiki",
     "local_copy": "none", "license": "CC BY-SA 4.0 (docs); data license unstated", "target_kb": "Wikidata QIDs from Wikipedia hyperlinks + heuristic expansion",
     "gold_format": "paragraph context + mention->QID map; no character offsets documented", "nil_convention": "none documented", "context": "paragraph only",
     "augmentation": "n/a", "existing_links": "links are Wikipedia hyperlinks (not independently verified)",
     "initial_links_used": "n/a: every S3 object returns 403 AccessDenied (2026-10-26); GitHub issue #1 (2024-04-02) reports the same; no mirror found"},
    {"dataset": "wikipedia_disambig_retargeting", "name": "Wikipedia disambiguation-link fixes (optional)", "status": "feasibility only", "source": "enwiki edit tag 'disambiguator-link-added' (2,732,141 tagged edits)",
     "local_copy": "none", "license": "CC BY-SA 4.0", "target_kb": "Wikipedia titles -> QIDs via pageprops", "gold_format": "would require diffing tagged revisions against later retargeting edits",
     "nil_convention": "n/a", "context": "full article", "augmentation": "n/a", "existing_links": "A (naturally occurring erroneous links + human fixes) if mined", "initial_links_used": "not built"},
]


def main() -> None:
    rows = []
    for fact in FACTS:
        path = CORPUS / fact["dataset"] / "import_summary.json"
        summary = json.loads(path.read_text()) if path.exists() else {}
        rows.append({**fact, "containers": summary.get("documents"), "occurrences": summary.get("occurrences"), "families": summary.get("families"),
                     "split_sizes": json.dumps(summary.get("splits")) if summary else None})
    (OUT / "audit").mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "audit" / "dataset_inventory.csv", index=False)
    print(pd.DataFrame(rows)[["dataset", "status", "containers", "occurrences", "families"]].to_string())


if __name__ == "__main__":
    main()
