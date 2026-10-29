# General entity-link repair: autonomous-AI baselines

Research experiment, isolated from the VisRevamp application (no production code is imported
except the backend's API-key loader). Question: given a corpus of existing entity links of unknown
quality, can an autonomous agent find wrong links, correct them, and decide where each correction
should propagate — and how does that compare with blanket propagation and a simple context filter?

Results: [research_recommendation.md](research_recommendation.md) (start here),
[dataset_repairability_audit.md](dataset_repairability_audit.md),
[ai_linking_baseline_results.md](ai_linking_baseline_results.md),
[ai_repair_baseline_results.md](ai_repair_baseline_results.md),
[boundary_comparison.md](boundary_comparison.md), [failure_cases.md](failure_cases.md),
[generalization_assessment.md](generalization_assessment.md).

## Layout

```
configs/model.json          evaluated model, reasoning effort, prices, $20 cap
prompts/*_v1.txt            versioned system prompts (link, repair, boundary)
src/common.py               paths, normalization, Wikidata client (disk-cached), cost ledger
src/import_datasets.py      2T / BioDivTab / AIDA -> shared occurrence schema; label-blind families
src/validate_aida_mapping.py  checks AIDA title->QID mapping against live Wikipedia
src/audit.py                offline repairability audit (reads gold)
src/make_inventory.py       dataset_inventory.csv
src/select_samples.py       pilot samples + task files (reads gold only to stratify / pick oracle seeds)
src/initial_links.py        frozen initial links: REL (AIDA), Wikidata top-1 lookup (tables)
src/adapters.py             container adapters (table / text): render, attributes, context_group
src/agent.py                tool-using agent: B1 link, B2 repair, B3 boundary judge; budget guard
src/evaluate.py             scoring incl. B4 blanket and B5 context-filter (reads gold)
tests/test_pipeline.py      offline tests (gold isolation, metrics, repair application)
data/corpus/<ds>/           agent-visible: occurrences, tables.json/docs, initial_links_*.parquet
data/gold/<ds>/             evaluation-only gold (never opened by agent-side code)
data/cache/                 Wikidata/Wikipedia/REL responses (makes reruns reproducible)
outputs/audit|samples|tasks|runs|eval   results; outputs/cost_ledger.jsonl = every paid call
```

## Reproduce

Python: the backend venv (`../../backend/.venv`). Run from this directory. All scripts are run with
`python -I` (downloaded data are untrusted).

```bash
PY="../../backend/.venv/bin/python -I"
# 1. data (2T and BioDivTab already live in data/manifests/external)
mkdir -p data/raw/aida_wikidata_hf && for s in train validation test; do curl -sSL -o data/raw/aida_wikidata_hf/$s.parquet \
  https://huggingface.co/datasets/cyanic-selkie/aida-conll-yago-wikidata/resolve/577cd1ae3d4de3c3115c68f047319b39933792a0/$s.parquet; done
git clone -q --depth 1 --filter=blob:none --sparse https://github.com/vcutrona/tough-tables.git data/raw/tt_source \
  && git -C data/raw/tt_source sparse-checkout set control tough          # commit d5162336
$PY src/import_datasets.py biodivtab aida toughtables
$PY src/validate_aida_mapping.py 400
# 2. offline audit (free)
$PY src/audit.py && $PY src/make_inventory.py
# 3. samples, frozen initial links, tasks (free; network)
$PY src/select_samples.py sample aida toughtables biodivtab
$PY src/initial_links.py rel aida outputs/samples/aida_occ_ids.txt
$PY src/initial_links.py lookup toughtables outputs/samples/toughtables_occ_ids.txt
$PY src/initial_links.py lookup biodivtab outputs/samples/biodivtab_occ_ids.txt
$PY src/select_samples.py tasks aida toughtables biodivtab
# 4. paid runs (cost estimate first; every run checks the ledger against the $20 cap)
$PY src/agent.py dry-run outputs/tasks/aida_repair_heldout.jsonl
for ds in aida toughtables biodivtab; do for t in link repair boundary_oracle; do
  $PY src/agent.py run outputs/tasks/${ds}_${t}_heldout.jsonl; done; done
# 5. score
$PY src/evaluate.py aida toughtables biodivtab
../../backend/.venv/bin/pytest -q tests -p no:cacheprovider
```

Reruns are cached for Wikidata/REL; the agent itself is non-deterministic (one run per task).
Live Wikidata differs from the benchmarks' KG snapshots; redirects are resolved on both sides when
scoring.
