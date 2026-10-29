# GRASP with authentic headers: setup, conditions, and results

Pilot run on vialab-gpu2, 2026-10-23/24. Companion reports: [persistent_errors.md](persistent_errors.md),
[human_value_analysis.md](human_value_analysis.md). Scripts: [`scripts/`](scripts/). Data: [`data/`](data/).

## Bottom line

- **Headers change GRASP's answers, but barely move its accuracy.**
  - With authentic headers, 17.5% of the 1,158 pilot cells change correctness, against 9.8%
    between two identical baseline runs.
  - The net gain is **+1.9 points** (57.7% vs 55.8–55.9%). The 95% interval of −1.7 to +5.7
    (cluster bootstrap over 211 tables) includes zero.
- **The gains are real but narrow.** They come mostly from two election-history tables, where
  year headers identify surname-only MPs (+17.1 points [+4.0, +32.4]), and from one table of
  numeric labels whose header `-nn` led GRASP to stop linking them.
- **Losses are spread out.** Among cells the published run had right, headers broke 43 that both
  baselines had right and fixed 13 that both had wrong. Granularity cells moved the wrong way
  (−18.2 points, interval just crossing zero). Headers such as "Program", "Episode" and
  "Conference" pulled specific items to broader ones: the 1996 Olympics instead of its opening
  ceremony, and the recurring PBA Governors' Cup instead of its 2017 edition.
- **The largest error class does not move.** Event or season editions hidden behind a year or code
  (135 cells) are at 2.2% → 3.0%.
- **389 of the 1,158 cells are wrong in all three runs.** That is the persistent-error set analysed
  in [persistent_errors.md](persistent_errors.md).

So the advisor's concern is answered on this sample: giving GRASP the headers that humans would
see does not close the gap. Most remaining errors are not header-sensitive.

## 1. What GRASP received in the published run (verified)

AD Freiburg published the task inputs, configs, predictions and full traces at
`ad-publications.cs.uni-freiburg.de/grasp/semtab-2025/mammotab-cea/`.

| Aspect | Published run |
|---|---|
| Unit | One record per table row (36,950 records → 84,907 targets), with a window of up to ±10 rows and all columns |
| Headers | **Every header is the string `unknown`**, rendered as `Column i: unknown` |
| Caption / page context | None; GRASP's CEA input has no field for them |
| Model | Qwen3-Next-80B-A3B-Instruct, BF16, self-hosted vLLM; temperature 0.4, top_p 0.8, top_k 20, seed 22, `max_steps` 1024 |
| KG | `wikidata-semtab2025-multilingual`, a private SemTab 2025 snapshot with multilingual aliases |

Trace `id` equals the 0-based input line, and traces match the published predictions for 100% of
the 41,276 targets checked. Rescoring reproduces F1 **0.7570**.

## 2. Authentic metadata

Headers come from the full MammoTab DuckDB copy, through
`app.real_data.source_headers.verified_mammotab_headers`. A header is accepted only if the source
row indexes and width match, at least 80% of cells are equal overall, **and each column is at least
80% equal on its own**. No gold labels are read.

| | Count |
|---|---|
| Target cells whose column has a verified header | **67,188 of 84,907 (79.1%)** |
| Pilot records whose header changed | 248 of 280 |
| Verified tables with a caption | 45 (not tested: GRASP has no caption field) |

## 3. Conditions and sample

All conditions use the same 280 records and score the same **1,158 target cells** across 211 tables.

The sample is stratified with seed 20261022: 40 seed cells each for context-dependent repeats,
label-ambiguous mentions, reference-NIL/GRASP-linked, GRASP-NIL/reference-linked, wrong entity,
NIL correct and correct link. Each record re-annotates its whole row. The sample is deliberately
error-heavy (published accuracy 53.7%), so it is **not** an accuracy estimate for the corpus.

| | Input | Run |
|---|---|---|
| **P** published | AD Freiburg 2025 output | scored as published |
| **B** baseline re-run | original input lines, byte-identical | lab |
| **H** headers | same lines; only `table.header` changed (verified names; unverified columns keep `unknown`) | lab, in parallel with B |
| **B2** baseline repeat | same as B | lab, after B and H; measures run-to-run noise (temperature 0.4) |

**The header effect is H vs B and B2.** P is only a reference point, because the lab setup differs
from the published one (below).

### Lab setup and deviations (apply to B, H and B2 alike)

The full log is in `lab_results/extracted/NOTES.md` and `versions.txt`. The checks that passed:

- The system and user prompts are byte-identical to a published trace for the same record.
- That check run picked the same three entities as the published trace.
- Every record completed in all three conditions: 0 aborted, 0 errored after retries, and 0
  endpoint failures reaching the model.

| Deviation | Why |
|---|---|
| Model `Qwen3-Next-80B-A3B-Instruct-FP8` (revision c5f5f263), served on 2 GPUs (tensor-parallel 2). The GPU lacks native FP8, so weights are FP8 and compute is BF16. | Fit the 2 GPUs available |
| vLLM 0.32.0+cu129; GRASP `b5695c8` with faiss-gpu 1.11.0 and dependencies pinned before 2025-10-13 | Host driver and dependency conflicts |
| KG index: GRASP's public 2026 Wikidata index, converted to `b5695c8`'s format with `b5695c8`'s own `grasp index`. **English-only labels and aliases.** | The SemTab 2025 index is private |
| SPARQL: public QLever Wikidata behind a local proxy on the published endpoint address | Keeps the config and prompt unchanged |
| The proxy retries genuine outages (429/5xx without a QLever error body) within 25 s and returns 502 if they persist, so GRASP's `--retry-failed` re-runs the record. QLever query errors and slow queries pass through unchanged, as they would have in the published run. | Keeps outages out of the results without resampling records whose queries are expensive |
| B and H records 0–111 ran under an earlier proxy version. For the 6 affected requests GRASP saw only its own 30 s timeout, identical to the final proxy's behavior. | A bug was found and fixed mid-run; resumed rather than restarted |

Endpoint noise: 12 outage 502s in total, 11 of them during B2. All hit description lookups, which
GRASP only logs, so none reached the model. Separately, QLever memory errors affected 1–2
lookups per run.

## 4. Results (1,158 pilot cells)

### Accuracy (= CEA F1: every target receives an answer)

| P published | B | B2 | **H headers** |
|---|---|---|---|
| 53.7% | 55.9% | 55.8% | **57.7%** |

| Paired difference | Points | 95% CI (cluster bootstrap, 5,000 resamples) |
|---|---|---|
| H − mean(B, B2) | **+1.9** | −1.7 to +5.7 |
| H − B | +1.8 | −2.8 to +6.8 |
| B2 − B (noise) | −0.1 | −3.8 to +3.9 |

B is 2 points above P on this sample, despite FP8 and the English-only index.

### Fixed, broken, persistent

| | Fixed | Broken | Net | Cells changing |
|---|---|---|---|---|
| H vs B | 112 | 91 | +21 | 17.5% |
| H vs B2 | 94 | 72 | +22 | 14.3% |
| **B2 vs B (noise floor)** | 56 | 57 | −1 | **9.8%** |

**Robust view** (correctness agrees in B and B2):

| | Cells |
|---|---|
| Fixed by headers | 66 |
| Broken by headers | 62 |
| Wrong in all three runs (persistent) | **389** |
| Right in all three runs | 528 |
| Baseline unstable (B ≠ B2) | 113 |

**Negative control.** 18 records (73 cells) have no verified header, so their H input equals B.
Their H-vs-B flip rate is 11%, consistent with the noise floor.

### By published outcome

| Published outcome | Cells | B | B2 | H | Robust fixed / broken |
|---|---|---|---|---|---|
| Correct link | 503 | 91.5 | 90.1 | 88.9 | 9 / 31 |
| Wrong entity | 247 | 17.8 | 10.5 | 13.8 | 18 / 13 |
| GRASP NIL, reference linked | 198 | 19.7 | 25.8 | 30.8 | 14 / 2 |
| Reference NIL, GRASP linked | 91 | 13.2 | 15.4 | 34.1 | 21 / 4 |
| NIL correct | 119 | 77.3 | 85.7 | 79.8 | 4 / 12 |

On the 210 reference-NIL cells, GRASP answers NIL in 104 (B), 116 (B2) and 126 (H). Its overall NIL
rate is not shifted: 26.0%, 24.1% and 25.3%.

### By the published error pattern

From [persistent_errors.md](persistent_errors.md). The CI is for H − mean(B, B2), resampling tables.

| Pattern | Cells (tables) | Baseline | H | Difference [95% CI] | Robust fixed / broken |
|---|---|---|---|---|---|
| Published correct | 622 (182) | 89.0 | 87.1 | −1.9 [−7.7, +4.1] | 13 / 43 |
| Event/season edition behind year/code | 135 (34) | 2.2 | 3.0 | +0.7 [−2.6, +5.3] | 3 / 0 |
| Surname only | 108 (11) | 13.4 | 30.6 | **+17.1 [+4.0, +32.4]** | 15 / 0 |
| Reference NIL, GRASP linked | 91 (43) | 14.3 | 34.1 | +19.8 [−7.1, +50.0] | 21 / 4 |
| Reference shares no word with mention | 62 (27) | 18.5 | 16.1 | −2.4 [−14.3, +8.6] | 3 / 3 |
| Granularity | 33 (17) | 36.4 | 18.2 | −18.2 [−37.5, +1.9] | 1 / 7 |
| Execution failure | 29 (13) | 50.0 | 65.5 | +15.5 [0.0, +34.2] | 4 / 0 |
| Same-name item | 12 (9) | 37.5 | 25.0 | −12.5 [−36.7, +22.2] | 1 / 2 |

**Where the effects come from:**

- **Reference NIL:** 20 of the 21 robust fixes are one table, BU29XGFD (`-10`, `-40` … under the
  header `-nn`). With the header, GRASP stopped linking these to years BC and French
  départements. The same table also accounts for 10 of the 43 broken previously-correct cells.
- **Surname:** the fixes come from two election-history tables. In 58YUMDJU the headers are
  2010–2024; in VEFX3OFM they are 1906, Jan 1910 and Dec 1910. The year header supplies the
  election that the surname needs.
- **Breaks:** these are spread over many tables. Some are misleading headers:
  - `2010` under "In constituency since" became the calendar year 2010;
  - `Governors'` under "Conference" became the recurring cup rather than the 2017 edition;
  - `Centennial Olympic Games: Opening Ceremonies` under "Program" and "Episode" became the 1996
    Olympics.

  Others are previously correct links now left empty (`Michael Collins` under "Role", `John Hunt`),
  or cells whose own column has no header changing anyway. Three Australian-rules state-team cells
  in XFWCEHAH are an example.

All robust fixes and breaks, with predictions, are in [`data/lab_analysis.json`](data/lab_analysis.json).
Per-cell results for every condition are in
[`data/grasp_header_comparison_cells.csv`](data/grasp_header_comparison_cells.csv).

### Caveats

- This is one run per condition. B2 gives the noise floor, but H was run once.
- 280 records in 211 tables; several effects are concentrated in one to three tables.
- The sample is stratified toward errors; corpus-level accuracy changes would be smaller.
- The lab setup (FP8 weights, English-only 2026 index) differs from the published run in the same
  way for all conditions. It does not bias H vs B, but the absolute numbers are not the published
  system's.

## 5. Reproduce

Run from `backend/`:

```bash
S=../docs/benchmarks/grasp-header-comparison/scripts
# published inputs and traces: see the header of $S/extract_grasp_traces.py (curl, resumable)
.venv/bin/python $S/build_cells.py           # cells, verified headers, inputs_headers.jsonl
.venv/bin/python $S/sample_and_features.py   # trace features, execution index, sample
$S/fetch_wikidata.sh                         # Wikidata evidence for error analysis
.venv/bin/python $S/error_taxonomy.py        # sample_cells.csv, covered_errors.csv, counts
.venv/bin/python $S/header_by_category.py
.venv/bin/python $S/propagation_scope.py
.venv/bin/python $S/prepare_pilot.py         # pilot inputs + cost estimate
.venv/bin/python $S/build_lab_bundle.py      # bundle for the lab server; follow its LAB_PROMPT.md there
# copy the lab's runs/{baseline_rerun,headers,baseline_rerun_2}.jsonl to
#   backend/data/mammotab25/analysis/grasp-header-comparison-v1/runs/
.venv/bin/python $S/compare_conditions.py    # per-cell scoring of P, B, H, B2
.venv/bin/python $S/analyze_lab_results.py   # bootstrap CIs, robust transitions, breakdowns
```

Lab results archive: `backend/data/mammotab25/analysis/grasp-header-comparison-v1/lab_results/results.tar.gz`
(sha256 `2cca431c…641c6`). That folder is git-ignored, and the published predictions are never modified.
