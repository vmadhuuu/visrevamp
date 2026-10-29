# Semantic Inconsistency Atlas: feasibility study (go/no-go)

**Question.** Do systematic semantic annotation inconsistencies exist in real entity-linking
benchmarks, and do they create analysis tasks that SQL, automated checks and a strong LLM cannot
handle, i.e. a reason for new visualization research?

**Answer.** See [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md): **NO-GO** for a EuroVis 2027 full
paper.

**Constraints followed.**
- No frontend, no visualization, no production VisRevamp code changed.
- Phase 1/2 code and data reused read-only; no previous result file edited.
- The Phase 2 `zairean` explanation is corrected *here* ([05](05_verification_report.md#knowledge-base-drift-t4)).

| Deliverable | Content |
|---|---|
| [01_related_work_and_gap.md](01_related_work_and_gap.md) | Closest prior work, what is already covered, real gaps. Full notes: [related_work_notes.md](related_work_notes.md) |
| [02_dataset_selection.md](02_dataset_selection.md) | AIDA, MammoTab 25 (10% sample), Tough Tables, BioDivTab: provenance, gold process, families, licences |
| [03_inconsistency_taxonomy.md](03_inconsistency_taxonomy.md) | T1–T6 operational definitions, decision order, verification tiers |
| [04_detection_methods.md](04_detection_methods.md) | Methods A (rules), B (context similarity), C (LLM); hygiene; held-out output |
| [05_verification_report.md](05_verification_report.md) | Reviewed sample, tiers, prevalence, patterns, KB-drift check, LLM–LLM agreement, human protocol |
| [06_baseline_comparison.md](06_baseline_comparison.md) | B1 SQL, B2 ranking, B3 LLM analyst, B4 LLM report; Phase 7 task table |
| [07_visualization_opportunity.md](07_visualization_opportunity.md) | Unresolved tasks; two concepts compared with prior art |
| [08_go_no_go_recommendation.md](08_go_no_go_recommendation.md) | Criteria 1–5 and the decision |
| `candidates.csv` | Every held-out key flagged by a detector (9,354), with scores, ranks, support and sampled labels |
| `verified_cases.csv` | The 213 sampled held-out cases: detectors, ranks, evidence summary, experimenter review, Method C, tier; human verification **pending** |
| `baseline_results.csv` | Detector and baseline precision, LLM-baseline grounding and coverage |
| `packets/` | Blind adjudication packets (213 held-out + `dev_sanity/` 11) and review-form template |
| `reviews/experimenter_claude.csv` | Experimenter review (Claude, an LLM; not blind; 164 cases; one correction recorded) |

**Code** (`src/`):

| Script | Role |
|---|---|
| `fcommon.py` | Paths, partition, answers, cost ledger |
| `build_units.py` | Unit tables |
| `detect.py` | Methods A and B; calibration and freezing |
| `evidence.py` | Wikidata/WDQS facts, relation typing, dated Wikipedia |
| `cases.py` | Context access |
| `ranking.py` | B1/B2 |
| `sample_cases.py` | Verification sample, dev sanity |
| `packets.py` | Blind packets |
| `llm.py`, `method_c.py`, `baseline_llm.py` | Paid steps |
| `evaluate.py`, `score_baselines.py`, `export_candidates.py` | Scoring and export |

**Tests:** `tests/test_feasibility.py`.

**Configs** (`configs/`):
- `model.json`;
- `detectors.json` (frozen; hash in `detectors.sha256`);
- `pattern_catalog.json`.

**Prompts** (`prompts/`): `method_c_v1.txt`, `analyst_b3_v1.txt`, `report_b4_v1.txt`.

**Outputs** (`outputs/`):
- `cost_ledger.jsonl` (every paid call);
- `runs/` (raw LLM outputs with traces, usage, model, prompt hash);
- candidates, rankings and similarities parquet files;
- `evaluation.json`.

**Model.**
- `gpt-6-astra`, medium reasoning, OpenAI Responses API.
- Prices as in Phase 1/2, with uncached input billed at the cache-write rate.
- **Spend: $14.12 of $15:**

| Step | Cost |
|---|---|
| Method C | $9.96 |
| B3 | $1.97 |
| B4 | $2.18 |

**Wikidata/Wikipedia.** Live APIs (WDQS, wbgetentities, enwiki revisions), disk-cached under
`data/cache/`.

**MammoTab.** Read from the backend's existing DuckDB ingest (`backend/data/mammotab25`).

## Reproduce

```bash
cd experiments/semantic_inconsistency_feasibility
PY="../../backend/.venv/bin/python -I"
$PY src/build_units.py && $PY src/detect.py calibrate && $PY src/detect.py run heldout && $PY src/detect.py run dev
$PY src/sample_cases.py && $PY src/sample_cases.py sanity && $PY src/packets.py && $PY src/packets.py dev_sanity_sample
$PY src/method_c.py run outputs/method_c_sample.csv && $PY src/method_c.py run outputs/dev_sanity_sample.csv   # paid
$PY src/baseline_llm.py keys && $PY src/baseline_llm.py b3 aida && $PY src/baseline_llm.py b3 mammotab             # paid
$PY src/baseline_llm.py b4 aida && $PY src/baseline_llm.py b4 mammotab                                              # paid
$PY src/evaluate.py && $PY src/score_baselines.py && $PY src/export_candidates.py
../../backend/.venv/bin/ruff check src tests && ../../backend/.venv/bin/pytest -q tests -p no:cacheprovider
```

## Known limitations

- **No human verification.** All labels are LLM judgements; the experimenter review is not blind.
- **Partial Method C coverage.** It covered 124 of 213 held-out cases. Tough Tables was skipped for
  budget; it is the negative control.
- **MammoTab is limited:**
  - a 10% table sample;
  - no source-page provenance, so independence between tables is approximated by identical rows;
  - its "annotations" are editors' hyperlinks.
- **A2 flaw found after freezing, not fixed.** The identical-context detector compares row content
  without the target's column. This produced BioDivTab false positives (month vs year columns of the
  same rows).
- **Provenance tool limitation.** It treats titles whose current page is a post-2010 redirect as
  "absent in 2010". No such row was counted as drift.
- **Ordering of the pattern catalog.** It was written after reading the AIDA Baseline 3 output and
  before the other LLM baseline outputs.
