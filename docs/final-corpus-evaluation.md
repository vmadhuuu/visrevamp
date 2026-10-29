# Final end-to-end corpus evaluation

**Phase 47.** The system is frozen exactly as selected in Phase 46: HarmonyGNN backbone, the
Phase 46 checkpoint, τ = 0.9, the confirmed R1 authorization policy, existing graph
construction, reviewer simulation and repair semantics. **Nothing was tuned, retrained or
reselected.** The complete pipeline and the GRASP evaluator were executed end to end.

**Scope.** This evaluates the offline pipeline in [`reproduce/`](../reproduce/) over 923 simulated
sessions. Since 2026-09-29 the interactive workspace runs the same mechanism live (the same PyTorch
checkpoint, parity-verified; decisions 147-148), so View 5 shows HarmonyGNN + R1 proposals for one live session. It is
still not a visualization of this corpus result.

## Headline

| | |
|---|---|
| Corpus targets | **84,907** |
| GRASP correct / incorrect | 64,272 / 20,635 |
| **VisRevamp final correct / incorrect** | **67,241 / 17,666** |
| GRASP F1 | 0.756969 |
| **VisRevamp final F1** | **0.791937** |
| **Absolute improvement** | **+0.034968** |
| **Relative reduction in GRASP errors** | **14.39%** |
| Reviewer sessions / judgments | 923 / **1,846** |
| **Net corrections per judgment** | **1.608** |

Every target carries exactly one prediction; coverage is 1.0, so precision = recall = F1 =
accuracy under the same convention that scored the GRASP baseline.

## 1. Full results

| System | Repairs attempted | Wrong→correct | Correct→wrong | Net | Final correct | Precision | Recall | F1 | ΔF1 | Error reduction |
|---|---|---|---|---|---|---|---|---|---|---|
| GRASP baseline | — | — | — | — | 64,272 | 0.756969 | 0.756969 | 0.756969 | — | — |
| VisRevamp `poisson_hybrid` (pre-R1) | 3,039 | 2,904 | 101 | +2,803 | 67,075 | 0.789982 | 0.789982 | 0.789982 | +0.033013 | 13.58% |
| VisRevamp `poisson_hybrid` + R1 | 3,230 | 3,079 | 104 | **+2,975** | **67,247** | 0.792008 | 0.792008 | **0.792008** | +0.035038 | **14.42%** |
| **VisRevamp HarmonyGNN + R1 (final)** | 3,185 | 3,054 | **85** | +2,969 | 67,241 | 0.791937 | 0.791937 | 0.791937 | +0.034968 | 14.39% |

The executed result matches the sanity-check expectation exactly: **+2,969 net cells, F1 0.7919.**

### Net repairs by stratum — final system

| Cut | Group | Populations | Wrong→correct | Correct→wrong | Net |
|---|---|---|---|---|---|
| Split | development | 555 | 1,908 | 61 | 1,847 |
| | held-out | 368 | 1,146 | 24 | **1,122** |
| Structure | homogeneous | 445 | 2,040 | **0** | 2,040 |
| | heterogeneous | 478 | 1,014 | 85 | 929 |
| Evidence | one-sided | 550 | 2,670 | 80 | 2,590 |
| | two-sided | 373 | 384 | 5 | 379 |

**Homogeneous populations produce 2,040 corrections with zero damage.** All 85 broken cells are
in heterogeneous populations, and 80 of the 85 come from one-sided evidence — the branch R1
deliberately ungates.

## 2. Sanity checks — all pass

| Check | Result |
|---|---|
| Every target has exactly one prediction | ✓ 84,907 / 84,907, coverage 1.0 |
| No cell belongs to more than one population | ✓ **0** of 18,855 eligible cells |
| No repaired cell counted twice | ✓ 0 duplicate edits |
| Cells outside the 923 populations byte-identical to GRASP | ✓ **0** changed |
| Net arithmetic reconciles with final correct count | ✓ 64,272 + 2,969 = **67,241** |
| Evaluator and denominator identical to the GRASP baseline | ✓ total 84,907, submitted 84,907 |
| GRASP baseline reproduced before repair | ✓ 64,272, F1 0.7569694 |

18,855 of 84,907 targets (22.2%) lie in an eligible repair population; 3,185 of them were
repaired (3.8% of the corpus).

## 3. A discrepancy the paper must carry

**On the full corpus, the previous `poisson_hybrid` + R1 backbone is marginally ahead of the
adopted HarmonyGNN + R1: +2,975 against +2,969, F1 0.792008 against 0.791937.**

Decomposed by split:

| | `poisson_hybrid` + R1 | HarmonyGNN + R1 | Δ |
|---|---|---|---|
| Development (555) | 1,865 | 1,847 | **−18** |
| Held-out (368) | 1,110 | 1,122 | **+12** |
| **Total** | **2,975** | **2,969** | **−6** |

Phase 46 adopted HarmonyGNN on the held-out comparison, which was the methodologically correct
basis — held-out was the unbiased set and the decision was made once, without retuning. The
full-corpus number does not confirm a performance advantage.

**The honest reading is that the two backbones are statistically indistinguishable.** Phase 46's
held-out gain was +12 with a 95% CI of [−3, +34], arising from 4 of 368 populations. The
development result moves the other way by a similar amount. HarmonyGNN's self-supervised encoder
was fit on the development populations, so if the gain were real one would expect it to be at
least as strong there; it is not.

**What does hold up consistently is damage.** HarmonyGNN attempts fewer repairs (3,185 vs 3,230)
and breaks fewer cells (**85 vs 104, −18%**), at a higher repair precision (95.9% vs 95.3%). It
is a slightly more conservative operating point that reaches the same F1 to four decimal places.

So the case for shipping HarmonyGNN rests on **lower collateral damage and methodological fit
with a current self-supervised architecture**, not on corpus accuracy. If the paper prefers the
simplest defensible system, `poisson_hybrid` + R1 is equally supportable on these numbers and
carries no PyTorch dependency. Both claims are honest; the choice is editorial.

## 4. Paper-ready result summary

> Applied to the AD Freiburg GRASP SemTab 2025 MammoTab CEA submission, VisRevamp repairs 3,185
> of 84,907 cell annotations using 1,846 simulated reviewer judgments across 923 mention
> populations. 3,054 previously incorrect cells become correct and 85 previously correct cells
> are broken, a net gain of 2,969 correct annotations. Corpus F1 rises from 0.7570 to 0.7919
> (+0.0350 absolute), a 14.4% reduction in the baseline's 20,635 errors, at 1.61 net corrections
> per reviewer judgment. Cells outside the repaired populations are byte-identical to the
> baseline, and scoring uses the identical evaluator, denominator and coverage convention.

## 5. Caveats

1. **Oracle-reviewer simulation throughout** (`docs/decisions.md` entry 120). Each session
   assumes a reviewer who supplies the correct gold entity immediately and judges a second case
   correctly. This is an upper bound on the human contribution, not a measurement of it. The
   corpus F1 figure inherits that assumption in full.
2. **Development populations are in-sample for the HarmonyGNN encoder.** Its self-supervised
   training used no labels, but it saw those graphs. 555 of the 923 populations in the
   full-corpus number are therefore not an out-of-sample measurement for that backbone. The
   held-out subtotal (+1,122) is the clean figure.
3. **Populations with fewer than 5 occurrences are excluded**, as in every prior phase — 66,052
   of 84,907 targets were never eligible for repair.
4. **One repair region per population.** Multi-repair remains out of scope; Phase 45A measured
   its reachable ceiling separately.
5. **F1 = precision = recall = accuracy** here only because coverage is 1.0. The repair pipeline
   never abstains and never writes an empty prediction, so this identity is preserved from the
   baseline by construction.

## Reproducing this result

```bash
cd reproduce && ./.venv/bin/python step3_evaluate.py
```

Two minutes with the shipped checkpoint; `reproduce/README.md` covers rebuilding the cache and
retraining. The script re-runs the sanity checks above and prints a pass/fail against every
number in this document.

## Artifacts

- `docs/benchmarks/phase47-final/final-predictions.parquet` — all 84,907 targets with the GRASP
  prediction, the VisRevamp prediction and a repaired flag
- `docs/benchmarks/phase47-final/results.json` — evaluator output, per-variant reconciliation,
  sanity checks, per-population records
- `docs/benchmarks/phase47-final/scripts/phase47_final.py` — the executed pipeline and evaluator
