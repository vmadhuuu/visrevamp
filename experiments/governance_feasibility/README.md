# Cross-dataset governance feasibility

An isolated research assessment. It imports the frozen experiments' code read-only and changes no
application, planner, frontend or HarmonyGNN code. No paid model calls were made.

**Start with [governance_feasibility_report.md](governance_feasibility_report.md).**

**Question.** How often do human decisions about repair scope, exceptions, annotation policy,
reference authority or missing targets improve annotation repair beyond ordinary corrections and
strong automated baselines?

**Evidentiary status.**
- Human feedback is **simulated** from reference labels, as in every earlier phase. No human
  judged, adjudicated or timed anything.
- Need classes are heuristic and reference-relative.
- AIDA and CleanCoNLL are two references for one corpus, not two datasets.

## Layout

```
src/gf_common.py         paths; puts ../annotation_repair_feasibility/src on the path (read-only)
src/gf_inventory.py      task 1: what is on disk per dataset -> outputs/inventory.json
src/gf_medmentions.py    MedMentions st21pv/full -> shared schema + frozen prior linker (train only)
src/gf_m25_lookups.py    MAmmoTab25 entity types and Wikipedia priors from ReFinED's local files
src/gf_opportunities.py  tasks 2-3: needs, prevalence at three levels -> outputs/opportunities.json
src/gf_multitarget.py    MAmmoTab25 Labor/Liberal: single-target vs context-conditioned (multi-target)
                         rules on the frozen Phase 40 split -> outputs/multitarget.json
src/gf_cases.py          case selection: label-free petals (document, AIDA desk) and A/B pairs over
                         AIDA/CleanCoNLL, CWEB, WNED-WIKI, S2abEL -> outputs/cases_{dev,pooled}.json
                         (report: case_selection_report.md)
src/gf_interventions.py  tasks 4-6: B / D0 / D1n decomposition by need, authority cross-scoring,
                         a one-decision NIL policy, MAmmoTab KB drift, preview break-even
                         -> outputs/interventions.json, outputs/interventions_runs.csv
tests/                   offline tests of the opportunity and need rules
data/raw/medmentions/    downloads (untrusted; parsed only); data/derived/ built tables (git-ignored)
```

## Reproduce

Run from this directory. Downloads are only parsed, with `python -I`.

```bash
PY="../../backend/.venv/bin/python -I"
C=14578232bb6cdf290fea9dd7fee60a3e01ee6fd5     # MedMentions commit (CC0)
mkdir -p data/raw/medmentions && cd data/raw/medmentions
for f in st21pv/data/corpus_pubtator.txt.gz full/data/corpus_pubtator.txt.gz \
         full/data/corpus_pubtator_pmids_{trng,dev,test}.txt; do
  curl -sSL -o "$(echo $f | tr / _)" https://raw.githubusercontent.com/chanzuckerberg/MedMentions/$C/$f; done
cd ../../..
$PY src/gf_medmentions.py
../annotation_repair_feasibility/.venv-refined/bin/python -I src/gf_m25_lookups.py
$PY src/gf_inventory.py
$PY src/gf_opportunities.py
$PY src/gf_interventions.py all        # about 5-15 minutes
$PY src/gf_multitarget.py              # about 15 seconds
$PY src/gf_cases.py dev && $PY src/gf_cases.py pooled
../../backend/.venv/bin/pytest -q tests -p no:cacheprovider
../../backend/.venv/bin/ruff check src tests --line-length 140
```

SHA-256 of the MedMentions files used: `st21pv` corpus `66c89275…c271`, `full` corpus
`95bebda2…158b1ce`, split lists `ab037fc5…` (train), `d03508c7…` (dev), `fece5bcb…` (test).

**Inputs it reads.**
- `../annotation_repair_feasibility/` corpora, references, Track A classifications and
  `outputs/human_knowledge/convention_constraints.csv`.
- `../general_entity_link_repair/` Tough Tables and BioDivTab tables.
- `../../backend/data/mammotab25/` (SemTab 2025 targets, gold, published GRASP predictions).

**Licensing.** Outputs contain ids, counts and short surface strings, never source sentences.
AIDA (Reuters) and CWEB (ClueWeb) text stays in the git-ignored data folders.
