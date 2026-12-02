# Convera EuroVis final study

This is the final quantitative evaluation and the case studies for Section 6. There was **no user study**.

- Every model answer and every Wikidata answer the results depend on is recorded under `recordings/`, so every number
  can be recomputed offline.
- **Independent human reference labels have not been collected yet.** Every result that needs them is reported as
  **BLOCKED**. The sheets, the scorer, the scoring code and the simulation are ready to run once they exist.
- The earlier packages (`../`, `../revision1/`, `../final-corrections/`) are unchanged.

## Contents

| Path | What it holds |
|---|---|
| `AUDIT.md` | Phase A: case lineage, baselines, candidate sources, references, licensing, the state of P3 |
| `protocol.json` | Frozen before inference: code digests, model, prompts, population rules, conditions, metrics, reference design, oracle policy, case-study rule, amendments 1–2 |
| `case_selection.json` | The population: every case with its builder rank, occurrences, documents/threads/tables, the source-level exclusions, and the thread-shared items behind the sensitivity analysis |
| `dataset_manifest.json` | Datasets, licences, baselines, snapshot provenance, and counts |
| `conventions.json` | The 34 instantiated conventions, frozen before the first model call |
| `baseline_definitions.md` | B0, B1, B2, and the terms used |
| `oracle_policy.md` | The 6.2 simulation: S1, S2, S3, S3_no_reason, and the authorization policy |
| `recordings/` | `readings/` (frozen intent + P1 + fidelity per case), `contextual/` (P2 answers by dependency key), `kg/` (Wikidata snapshots with `retrieved_at`), `usage/infer-log.json` (per-call stage, tokens and seconds, timestamps, host), `ui-kg/` and `ui-casestudy/` (browser replay, plus the case-study P3 answers) |
| `raw/` | `predictions_{B0,B1,B2}.jsonl` (per occurrence: baseline, action, proposal, resulting annotation, trace); `api_checks.json`; `benchmark_references.json` (written post hoc by `benchmark_fs.py`); `oracle_steps_*.jsonl` once the simulation can run |
| `references/` | Blank sheets for two independent reviewers (`reviewer_A/`, `reviewer_B/`), their instructions (`README.md`), `sample_design.json`, `keys/` (not for reviewers), `resolution/` and `resolved/` (empty until the reviewers finish) |
| `summary/` | `replay.json`, `reference_independent.json`, `benchmark_agreement.json`, `verification.json`, `layout_recheck.json`, `reference_agreement.json`, `table1_semantic_repair_quality.json`, `oracle_status.json` |
| `figures/` | Figure 2 (annotated case-study screens). Figure 1 is drawn only from simulation output, so it does not exist yet |
| `case-studies/` | `candidates.json` (the rule applied), `PLAN.json` (cases and challenges, fixed before capture), `observed.json`, `screenshots/`, `README.md` |
| `RESULTS.md`, `SECTION6_DRAFT.md`, `LIMITATIONS.md` | The written deliverables |

## Reproducing

Run from `backend/`. The scripts are in `scripts/eurovis/final_study/`. Only step 2 is live.

```bash
P=scripts/eurovis/final_study

# 1. Population: label-blind builder ranks, source-level split
.venv/bin/python -I $P/build_population.py

# 2. LIVE, once (done). Re-running asks only for what is not yet recorded
.venv/bin/python -I $P/infer_fs.py

# 3. Offline replay: B2 twice, which must be byte-identical; then B1 and B0
.venv/bin/python -I $P/replay_fs.py

# 4. Measures that need no reference
.venv/bin/python -I $P/summarize_fs.py

# 5. Blinded reviewer sheets: all text, plus the stratified table sample
.venv/bin/python -I $P/build_reference_sheets.py

# 6. API compile = replay; authorized = preview; previews write nothing
.venv/bin/python -I $P/api_checks_fs.py

# 7. POST HOC: agreement with the benchmarks (secondary only)
.venv/bin/python -I $P/benchmark_fs.py

# 8. Case-study rule, applied to B2's plans
.venv/bin/python -I $P/select_case_studies.py

# 9. Browser replay recordings
.venv/bin/python -I $P/make_ui_replay.py
(cd ../frontend && npx playwright test -c playwright.eurovis-study.config.ts)

# --- references: SINGLE-AUTHOR mode (amendment SA-1, decision 311; the mode in use) ---
.venv/bin/python -I $P/single_author.py receive ~/Downloads/R1_text_referents_review.csv ~/Downloads/R2_table_referents_review.csv  # done
.venv/bin/python -I $P/single_author.py audit      # summary/reference_audit_single_author.json
.venv/bin/python -I $P/single_author.py prepare    # author_confirmation/ sheets (never overwrites author entries)
#   the author fills single-author-references/author_confirmation/*.csv (see its README.md)
.venv/bin/python -I $P/single_author.py resolve    # resolved/ (complete only when every row has an author decision)
.venv/bin/python -I $P/single_author.py score      # Table 1 -> summary/table1_single_author.json, figures/table1_semantic_repair_quality.{md,tex}
.venv/bin/python -I $P/harness_accept.py           # S3 accept/reject mechanics, synthetic and sandboxed (done; summary/harness_accept_S3_synthetic.json)
.venv/bin/python -I $P/single_author.py simulate   # 6.2, ONCE; S3 asks P3 live only for unrecorded keys (provider key needed)
.venv/bin/python -I $P/single_author.py plot       # Figure 1 -> figures/fig1_accuracy_vs_budget.{pdf,png}

# --- references: the original two-reviewer protocol (not in use; packages in distribution/) ---
.venv/bin/python -I $P/score_references.py   # kappa, disagreements, resolved/
.venv/bin/python -I $P/score_fs.py           # Table 1
.venv/bin/python -I $P/oracle_sim.py         # 6.2; S3 asks P3 live only for unrecorded keys
.venv/bin/python -I $P/plot_fig1.py          # Figure 1
```

In the single-author mode, no step reads an AI suggestion as a reference. `score`, `simulate` and `plot` report
BLOCKED until `resolve` reports the relevant sheet `complete`.

The tests are `backend/tests/test_oracle_simulation.py`, `backend/tests/test_final_study_scoring.py` and
`backend/tests/test_single_author_scoring.py`. They use
synthetic data, with no model and no benchmark data.

## Separation of data

| | Who reads it |
|---|---|
| Development data (every earlier case) | Nobody in this study |
| Evaluation population | Inference and replay, which never import `app.evaluation.reference_gold`; this is asserted in every inference and replay process |
| Oracle-visible judgments | Only the simulation, one queried occurrence at a time |
| Held-out scoring references | Only `score_fs.py`, `score_references.py`, `single_author.py` and `benchmark_fs.py`, after inference |
| AI reference suggestions (`single-author-references/received/`) | Only `single_author.py`, and only to show them to the author; never used as references or oracle answers |
