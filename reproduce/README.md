# Reproducing the VisRevamp HarmonyGNN corpus result

Self-contained reproduction of the final result in
[`docs/final-corpus-evaluation.md`](../docs/final-corpus-evaluation.md):

> **GRASP F1 0.756969 → VisRevamp F1 0.791937** (+0.034968 absolute, 14.39% of the baseline's
> 20,635 errors removed), from 3,185 repairs across 923 mention populations using 1,846
> simulated reviewer judgments.

Everything is regenerated from the project's source data. Nothing here depends on session
scratch files.

## Quick start

```bash
# torch environment for steps 2-3
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt

# run everything (~20-50 min on CPU, depending on machine load)
./run_all.sh /path/to/visrevamp/backend
```

To skip training and score with the checkpoint used for the published numbers:

```bash
/path/to/backend/.venv/bin/python step1_build_cache.py --backend /path/to/visrevamp/backend
./.venv/bin/python                  step3_evaluate.py  --backend /path/to/visrevamp/backend
```

`--artifacts` says where to load `harmony.pt` / `standardiser.pt` from; `--out` says where to
write results (defaults to `--artifacts`). To score without touching the shipped artifacts:

```bash
./.venv/bin/python step3_evaluate.py --cache /tmp/my_cache.pkl --out /tmp/my_results
```

`step3_evaluate.py` prints a reproduction check against the recorded result and says
`Exact reproduction.` when all six values match.

## Two interpreters, on purpose

| Step | Interpreter | Why |
|---|---|---|
| 1 — build cache (~10–25 min) | **backend venv** | Rebuilds the population graphs with VisRevamp's *own* graph construction (`app.boundary_graph.service.prepare_population`), so the graphs are identical to production. Needs sklearn, onnxruntime, tokenizers, duckdb, sqlalchemy. |
| 2 — train (~25 min) | `.venv` here | Needs PyTorch. |
| 3 — evaluate (~2 min) | `.venv` here | Needs PyTorch + pyarrow. |

The backend venv also has PyTorch now, because the live workspace runs the checkpoint itself
(decision 148); `torch==2.14.0` installs there without changing its NumPy. Steps 2 and 3 still use
this directory's `.venv`, so the published run stays reproducible on its own. `run_all.sh` handles
both interpreters; override with `BACKEND_PYTHON` and `PYTHON`.

## Files

| File | Purpose |
|---|---|
| `step1_build_cache.py` | Population graphs, reviewer evidence, node features, gold outcome flags → `artifacts/cache.pkl` |
| `step2_train_harmony.py` | Self-supervised HarmonyGNN training on development populations → `artifacts/harmony.pt` |
| `step3_evaluate.py` | Apply to all 923 populations, materialise 84,907 predictions, score, sanity-check |
| `harmony_gnn.py` | The model. Equation numbers refer to arXiv:2504.11699 |
| `visrevamp_repair.py` | Frozen repair mechanism: reference operator, Phase 36 gates, R1 policy, HarmonyGNN scoring path |
| `data.py` | Per-population tensor assembly |
| `export_backend_weights.py` | Copy the frozen checkpoint + standardiser byte for byte into the live backend and write their SHA-256 manifest |
| `sensitivity_thresholds.py` | Post-hoc sweep of the one-sided connection gate and τ (no retuning) → `docs/benchmarks/threshold-sensitivity/` |
| `backend/app/evaluation/agent_repair_context_pilot.py` | Tool-using LLM agent (gpt-6-astra) reviews GRASP annotations with and without verified source headers; stages `sample → payloads → dry-run → run → score`, $20 cap → `docs/benchmarks/agent-repair-context-pilot/` |
| `check_backend_parity.py` | Check the live backend's PyTorch model and R1 rule against this reference on all 923 populations |
| `split.json` | **Frozen** development/held-out assignment over the 923 populations |
| `artifacts/harmony.pt` | The checkpoint behind the published numbers |

## Frozen configuration — do not tune

| | |
|---|---|
| Backbone | HarmonyGNN, C = 128, 4 heads |
| τ (one-sided model-dominance gate) | **0.9** |
| Authorization | **R1** — `local_consistency` and `relative_support` apply only to two-sided evidence |
| Two-sided gates | `local_consistency ≥ 0.95`, `relative_support ≥ 0.94`, `include_connection ≥ 0.75` |
| One-sided connection gate | `≥ 0.85` |
| SSL | 60 epochs, 10 warm-up, mask ratio R = 0.5, exploitation r = 0.5, EMA α = 0.996, lr 1e-3 |
| Session protocol | 2 judgments per population; seed correction + one teaching judgment |
| Eligibility | normalised mention with ≥ 5 occurrences |

## What step 3 verifies

| Check | Meaning |
|---|---|
| `one_prediction_per_target` | All 84,907 targets present, coverage 1.0 |
| `no_cell_in_two_populations` | Populations are disjoint; no cell repaired twice |
| `no_changes_outside_eligible` | Cells outside the 923 populations are byte-identical to GRASP |
| `arithmetic_reconciles` | 64,272 + net = final correct, exactly |
| `denominator_matches_baseline` | Same evaluator and denominator as the published GRASP score |

## Expected output

```
GRASP baseline: correct=64272 F1=0.756969 coverage=1.0000
populations: 923  tau=0.9

SANITY CHECKS
  one_prediction_per_target          PASS
  no_cell_in_two_populations         PASS
  no_changes_outside_eligible        PASS
  arithmetic_reconciles              PASS
  denominator_matches_baseline       PASS

                            correct    net         F1       dF1  err.red
GRASP baseline                64272      0   0.756969  0.000000    0.00%
VisRevamp HarmonyGNN+R1       67241   2969   0.791937 +0.034968   14.39%

repairs 3185  wrong->correct 3054  correct->wrong 85  sessions 923  judgments 1846  net/judgment 1.608
```

## If your numbers differ

**Do not retune anything.** Diagnose instead.

- **Step 3 with the shipped `artifacts/harmony.pt` should be exact.** If it is not, the cache
  differs — check that step 1 reported 923 populations.
- **After retraining in step 2, small differences are expected.** Self-supervised training is
  sensitive to the BLAS/torch build; the encoder is the only stochastic component. The frozen
  checkpoint is what produced the published numbers.
- **If step 1 reports fewer than 923 populations**, the MammoTab data or the GRASP baseline
  parquet is not the one used throughout the project. Step 3 asserts the baseline reproduces
  64,272 before doing anything else.

## Verification status

This package was run end to end before being committed:

- `step1_build_cache.py` rebuilt the cache from source data → **923 populations**
  (skipped: 1,731 with no error to correct, 184 with a NIL correction).
- `step3_evaluate.py` scored that from-scratch cache → **exact reproduction**, all five sanity
  checks PASS, all six recorded values MATCH.

`step2_train_harmony.py` was verified during Phase 46 (loss 80.85 → 6.42 over 60 epochs); the
shipped `artifacts/harmony.pt` is that run's checkpoint.

## Honest notes

1. **Oracle-reviewer simulation.** Every session assumes a reviewer who supplies the correct
   gold entity immediately and judges a second case correctly. This is an upper bound on the
   human contribution, not a measurement of it, and the corpus F1 inherits that assumption.
   Gold is used only to decide what the simulated reviewer answers and to score outcomes — never
   as a graph feature, an SSL target, or an inference-time input.
2. **555 of the 923 populations are in-sample for the encoder.** Its self-supervised training
   used no labels but did see those graphs. The clean out-of-sample subtotal is the held-out
   **+1,122**, in `artifacts/results.json` under `breakdown.split`.
3. **The backbone choice is not a corpus-accuracy claim.** On the full corpus the previous
   `poisson_hybrid` + R1 mechanism yields +2,975 against HarmonyGNN's +2,969. The two are
   statistically indistinguishable; HarmonyGNN breaks fewer cells (85 vs 104). See
   `docs/final-corpus-evaluation.md` §3.
