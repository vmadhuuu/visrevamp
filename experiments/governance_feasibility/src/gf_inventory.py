"""Task 1: what is on disk for each candidate dataset (checked, not assumed).

For each dataset it records whether the source records, model predictions, reference annotations
and context exist locally, how many annotations they cover, and which completed experiment reports
use them. A dataset counts as evaluated at scale only if full predictions and references are both
present for a whole evaluation split.

Run: python -I src/gf_inventory.py -> outputs/inventory.json
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gf_common import ARF, DERIVED, GELR, M25_BENCH, M25_GRASP, OUT, REPO, write_json


def rows(path: Path) -> int | None:
    return pq.ParquetFile(path).metadata.num_rows if path.exists() else None


def main() -> None:
    gelr = GELR / "data"
    tt_links = pd.read_parquet(gelr / "corpus/toughtables/initial_links_lookup.parquet")
    bd_links = pd.read_parquet(gelr / "corpus/biodivtab/initial_links_lookup.parquet")
    inv = {
        "MAmmoTab25": {
            "source_records": rows(M25_BENCH / "targets.parquet"), "reference": rows(M25_BENCH / "ground_truth/cea.parquet"),
            "predictions": {"GRASP (Qwen3-Next-80B, published SemTab 2025)": rows(M25_GRASP)},
            "candidates_or_scores": "none published (empty candidate lists, no confidence)",
            "context": "table rows; headers anonymised (col0..), no captions or source pages",
            "second_reference": None,
            "reports": ["docs/final-corpus-evaluation.md", "docs/research-log/repair-ceiling-error-decomposition.md",
                        "experiments/semantic_inconsistency_feasibility/EXECUTIVE_SUMMARY.md",
                        "docs/research-log/cross-dataset-transfer-v1/cross_dataset_transfer_report.md"],
        },
        "Tough Tables": {
            "source_records": rows(gelr / "corpus/toughtables/occurrences.parquet"), "reference": rows(gelr / "gold/toughtables/gold.parquet"),
            "predictions": {"context-free Wikidata lookup (pilot sample only)": len(tt_links),
                            "DreamTeam submission bundled with the benchmark": 7},
            "candidates_or_scores": "none at scale", "context": "real rows; headers anonymised, recovered for 124/180 tables",
            "second_reference": None,
            "reports": ["experiments/general_entity_link_repair/research_recommendation.md",
                        "experiments/semantic_inconsistency_feasibility/08_go_no_go_recommendation.md"],
        },
        "BioDivTab": {
            "source_records": rows(gelr / "corpus/biodivtab/occurrences.parquet"), "reference": rows(gelr / "gold/biodivtab/gold.parquet"),
            "predictions": {"context-free Wikidata lookup (pilot sample only)": len(bd_links),
                            "interactive Codex session (not reproducible)": 211},
            "candidates_or_scores": "stored for the 211 interactive predictions only", "context": "real headers; 13 source tables, 37 augmented copies",
            "second_reference": None,
            "reports": ["experiments/general_entity_link_repair/research_recommendation.md",
                        "docs/research-log/biodivtab-scenario-qualification/README.md"],
        },
        "S2abEL": {
            "source_records": rows(ARF / "data/corpus/s2abel/mentions.parquet"), "reference": rows(ARF / "data/gold/s2abel/gold.parquet"),
            "predictions": {"context-free prior linker (frozen)": rows(ARF / "data/corpus/s2abel/mentions.parquet")},
            "candidates_or_scores": "prior-linker candidates; no strong linker run (PwC KB, not Wikipedia)",
            "context": "table cells, headers; no paper text", "second_reference": None,
            "reports": ["experiments/annotation_repair_feasibility/research_decision.md", "experiments/annotation_repair_feasibility/w1a_selection.md"],
        },
        "AIDA CoNLL-YAGO": {
            "source_records": rows(ARF / "data/corpus/aida_rf/mentions.parquet"), "reference": rows(ARF / "data/gold/aida_rf/gold.parquet"),
            "predictions": {"ReFinED aida_model": rows(ARF / "data/corpus/aida_rf/mentions.parquet"),
                            "context-free prior linker": rows(ARF / "data/corpus/aida/mentions.parquet"),
                            "REL (pilot documents)": rows(GELR / "data/corpus/aida/initial_links_rel.parquet")},
            "candidates_or_scores": "ReFinED top-k with scores; Wikipedia anchor prior", "context": "full Reuters articles (licensed)",
            "second_reference": "CleanCoNLL (dev+test aligned)",
            "reports": ["experiments/annotation_repair_feasibility/track_a_human_knowledge.md", "experiments/annotation_repair_feasibility/w1b_refined.md",
                        "experiments/policy_repair_phase2/visrevamp_reframing_recommendation.md"],
        },
        "CleanCoNLL": {
            "note": "a second reference for the AIDA mentions, not an independent dataset",
            "reference": rows(ARF / "data/gold/aidaclean_rf/gold.parquet"),
            "aligned_mentions": int((pd.read_parquet(ARF / "data/gold/aidaclean_rf/gold.parquet").gold_trust == "cleanconll").sum())
            if "gold_trust" in pq.ParquetFile(ARF / "data/gold/aidaclean_rf/gold.parquet").schema.names else None,
            "reports": ["experiments/annotation_repair_feasibility/dataset_feasibility.md#3b"],
        },
        "WNED-CWEB": {
            "source_records": rows(ARF / "data/corpus/cweb_rf/mentions.parquet"), "reference": rows(ARF / "data/gold/cweb_rf/gold.parquet"),
            "predictions": {"ReFinED aida_model (general model not run: disk)": rows(ARF / "data/corpus/cweb_rf/mentions.parquet")},
            "candidates_or_scores": "ReFinED top-k; Wikipedia prior", "context": "ClueWeb page text (licensed)",
            "second_reference": None, "reports": ["experiments/annotation_repair_feasibility/track_a_human_knowledge.md"],
        },
        "WNED-WIKI": {
            "source_records": rows(ARF / "data/corpus/wnedwiki_rf/mentions.parquet"), "reference": rows(ARF / "data/gold/wnedwiki_rf/gold.parquet"),
            "predictions": {"ReFinED aida_model": rows(ARF / "data/corpus/wnedwiki_rf/mentions.parquet")},
            "candidates_or_scores": "ReFinED top-k; Wikipedia prior", "context": "Wikipedia article text",
            "second_reference": None, "reports": ["experiments/annotation_repair_feasibility/track_a_human_knowledge.md"],
        },
        "MedMentions": {
            "source_records": rows(DERIVED / "medmentions.parquet"), "reference": rows(DERIVED / "medmentions.parquet"),
            "predictions": {"context-free prior linker (built here)": rows(DERIVED / "medmentions.parquet")},
            "candidates_or_scores": "none; no biomedical linker run (needs UMLS-derived indexes)",
            "context": "PubMed abstracts", "second_reference": "full vs st21pv: one team's annotations under two policies",
            "reports": ["experiments/governance_feasibility (this study; first look)"],
        },
    }
    for item in inv.values():
        for r in item.get("reports", []):
            item.setdefault("reports_present", {})[r] = (REPO / r.split("#")[0].split(" (")[0]).exists()
    write_json(OUT / "inventory.json", inv)
    print({k: {kk: v.get(kk) for kk in ("source_records", "reference", "predictions")} for k, v in inv.items()})


if __name__ == "__main__":
    main()
