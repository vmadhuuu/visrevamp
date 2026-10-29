# 04: Detection methods

All code is in `src/`. Detection is offline and uses no paid model; Method C (the LLM) is the only
paid detector.

## Hygiene

- **Partition.** Every mention population (conservative key) goes to `dev` (1 in 4, by SHA-256 of
  the key) or `heldout`. Every population examined in Phase 1/2 or cited as an earlier VisRevamp
  example is **forced into dev** (`data/forced_dev_keys.json`). Examples: `yugoslavia`, `zairean`,
  `england`, `tunbridge wells`, `costa`, `dc-9-30`, plus all Phase 1/2 sampled populations.
- **Calibration and freezing.** Detector thresholds were calibrated on dev only
  (`detect.py calibrate`), then frozen in `configs/detectors.json`. The SHA-256 is in
  `configs/detectors.sha256` and asserted at run time.
  - One change was made on dev **before** freezing. The first rule (τ = median same-answer
    similarity) gave τ = 0 for MammoTab, which flags every pair. It was replaced by the 90th
    percentile, plus "header match and some shared row values" for tables.
  - No held-out result had been computed at that point.
- **Discovery claims** (05–06) use held-out populations only. Dev cases appear only as sanity checks
  (`outputs/dev_sanity_sample.csv`).
- **Excluded keys.** Numeric, date, punctuation, one-letter and placeholder keys are excluded by a
  frozen rule (`fcommon.is_generic`).

## Method A: deterministic (DuckDB/pandas)

| Detector | Rule | Notes |
|---|---|---|
| **A1_same_container** | Same key, same document (AIDA) or same table column (tables), incompatible answers | "One sense per discourse" violation. Legitimate in sports news (England the country vs England the team in one story). |
| **A2_identical_context** | Same key and identical normalized context, incompatible answers. AIDA: ±6 tokens, digits → 0, case-folded. Tables: all other cells of the row. | Provable self-contradiction when the two records are the same record. MammoTab A2 groups merge into one family by construction (tables with identical rows are treated as copies). |
| **A3_convention_split** | Same key and same role (AIDA: NER tag + news desk; tables: real header) where ≥ 2 incompatible answers are **each** supported by ≥ 2 independent families | Candidate *systematic* convention split, not a one-off. |

## Method B: context similarity

- **Pairs scored.** Cross-source pairs within a population with incompatible answers. Capped at 25
  units per answer and 400 pairs per key, seeded.
- **Similarity.**
  - **AIDA:** cosine of `all-MiniLM-L6-v2` (local ONNX, already in the backend) embeddings of the
    ±25-token window, mention masked as `[E]`.
  - **Tables:** 0.5·[same non-empty header] + 0.5·Jaccard(other row values).
- **Threshold (frozen on dev).** τ = 90th percentile of *same-answer* cross-source pair similarity.
  For tables it must also exceed 0.5, i.e. the header matches and some row values are shared.

  | Dataset | τ | Dev same-answer median | Dev share of cross-answer pairs flagged |
  |---|---|---|---|
  | AIDA | 0.674 | 0.297 | 2.9% |
  | MammoTab | 0.5625 | 0.000 | 2.2% |
  | Tough Tables | 0.5001 | 0.167 | 0.4% |
  | BioDivTab | 0.941 | 0.885 | 0% |

- **Surface similarity is not semantic equivalence.** Measured on reviewed held-out cases flagged by
  B, from `baseline_results.csv`; see 05:
  - **AIDA:** 41 reviewed, 30 genuine (73%); the other 11 were legitimate variation or unsure.
  - **MammoTab:** 28 reviewed, only 6 genuine (21%).
  - **Tough Tables:** 14 reviewed, 0 genuine.

  B's high-similarity cross-answer pairs are mostly formulaic text: sports results and standings,
  datelines, cattle-market templates. There, team vs city vs country is decided by a token or two
  (e.g. "In Detroit ," = venue vs "Detroit 13 3" = team).

## Method C: LLM-assisted diagnosis

- **Model and limits.** `gpt-6-astra`, medium reasoning; at most 8 tool calls and 10 requests per
  case.
- **Prompt and input.** Prompt `prompts/method_c_v1.txt`. Input: up to 12 members balanced across
  answers, with context and reference answer, plus entity cards.
- **Tools:**
  - `inspect_entity` (Wikidata via WDQS);
  - `search_wikidata`;
  - `get_context` (wider text, or full row and neighbouring rows);
  - `wikipedia_at` (dated enwiki revision);
  - `wikipedia_now`;
  - `population` (all occurrences grouped by answer and role).
- **Output.** Category T1–T6, subtype, whether a coherent policy explains the split, questionable
  units, explanation, evidence, abstain, and an *uncalibrated* self-reported strength.
- **Scope.**
  - Run on the 124-case Method C subset: all 72 AIDA, 2 BioDivTab, and a seeded 50 of 99 MammoTab
    cases. Tough Tables was dropped to stay under the $15 cap (05 explains why it is the negative
    control).
  - Also run on the 11 dev sanity cases.
  - Raw traces: `outputs/runs/method_c.*.jsonl`. Every paid call: `outputs/cost_ledger.jsonl`.

## Evidence attached to candidates (`src/evidence.py`)

- **Wikidata facts via WDQS:** P31, P279, P361, P527, P131, P150, P17, P171, P1365/P1366/P155/P156,
  P460, P576, P571, P641, P118, plus labels, enwiki title and item redirects.
- **Coarse kind** from instance-of labels.
- **Typed relation** between the two largest answers (03).
- **AIDA gold titles:** their 2010-08-17 revision status and current resolution.
- **Known limitation of the provenance tool.** It looks up the *current* page at a title. If a title
  was later moved and now hosts a redirect created after 2010, it reports "did not exist in 2010"
  (e.g. `Kurdish_people`, `Arab_people`). Such rows are **not** evidence of drift and were not
  counted as T4.

## Held-out detection output (`outputs/candidates_heldout.parquet`; `candidates.csv`)

| Dataset | Heterogeneous keys (non-generic) | Keys flagged by any detector | A1 keys | A2 keys | A3 keys | B keys | Keys flagged by ≥ 3 detectors |
|---|---|---|---|---|---|---|---|
| AIDA | 412 | 181 | 110 | 14 | 73 | 92 | 31 |
| MammoTab (10%) | 37,854 | 8,212 | 2,928 | 2,258 | 2,720 | 3,174 | 690 |
| Tough Tables | 1,155 | 959 | 949 | 11 | 2 | 40 | 3 |
| BioDivTab | 2 | 2 | 0 | 2 | 0 | 0 | 0 |

- **A3 support.** The median A3 group has 7 (AIDA) and 9 (MammoTab) independent families on its
  larger side.
- **Tough Tables A1.** 949 of 1,155 keys are A1 hits: the same string in one column with different
  entities. This is by design: 2T's "tough" tables put homonymous cities and people in one column,
  with disambiguating state or birth-date columns.
- **Dev (sanity) run.** Every known earlier case was flagged by at least one detector:

  | Case | Detectors |
  |---|---|
  | BioDivTab `dc-9-30` | A1 |
  | AIDA `yugoslavia` | A1, B |
  | AIDA `england` | all four |
  | AIDA `zairean` | B |
  | AIDA `costa` | A1 |
  | AIDA `tunbridge wells` | A3, B |

## Reproduce

```bash
PY="../../backend/.venv/bin/python -I"
$PY src/build_units.py                 # unit tables (MammoTab sample from the local DuckDB, ~10 min)
$PY src/detect.py calibrate            # dev only -> configs/detectors.json (+ .sha256)
$PY src/detect.py run heldout          # frozen; ~20 min (MammoTab pair scoring)
$PY src/sample_cases.py                # rankings + stratified verification sample
$PY src/sample_cases.py sanity
$PY src/packets.py                     # blind packets (live Wikidata/Wikipedia, cached)
$PY src/method_c.py run outputs/method_c_sample.csv           # paid
$PY src/baseline_llm.py keys; $PY src/baseline_llm.py b3 aida  # paid; also mammotab, b4
$PY src/evaluate.py; $PY src/score_baselines.py; $PY src/export_candidates.py
```
