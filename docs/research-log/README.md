# Research log — completed experiments

Phases that are **finished and not part of the shipped system**. Kept because they are the
evidence base for the paper's design decisions, and because several are negative results that
explain why the final system looks the way it does.

Nothing here is required to run, build or reproduce VisRevamp. The shipped system is documented
in `docs/`, and the headline result in `docs/final-corpus-evaluation.md`.

## What each one concluded

| Document | Question | Conclusion | Shipped? |
|---|---|---|---|
| `propagation-baseline.md` | Baseline propagation behaviour | Established the starting point | — |
| `phase2-boundary-graph.md` | Contextual k-NN graph construction | Five-channel graph, k=15 | **Yes** — still the graph |
| `phase3-boundary-inference.md` | Discounted clamped propagation | Worked, but degenerate at low label rates | Superseded |
| `phase35-boundary-refinement.md` | Authorization gates and operating point | Produced the Phase 36 frozen point | **Yes** — via `docs/benchmarks/phase36-authorization` |
| `boundary-mechanism-experiments.md` | Six controlled mechanism experiments | Poisson operator replaced hard clamping; fixed harmonic degeneracy | **Yes** — the operator |
| `end-to-end-repair-evaluation.md` | First full-corpus scoring | +2,803 net, F1 0.7900 | Superseded by `final-corpus-evaluation.md` |
| `repair-ceiling-error-decomposition.md` | Is the remaining gap algorithm or scope? | **Scope.** Ceiling 1 → 2 gap (+0.0535 F1) is the action space | Diagnostic |
| `multi-repair-region-diagnostic.md` | Would multiple repairs per population help? | Large oracle headroom; k=2 recovers 21.8% of it | Not implemented |
| `selector-prereview-ranking.md` | Can a non-gold selector pick better populations? | Detection is easy (AUC 0.906), magnitude is not (ρ 0.410). Indistinguishable from random at k=3 | **No** |
| `adaptive-feedback-selection.md` | Does reviewer feedback improve the next choice? | Yes for 1–2 decisions, harmful when applied persistently | **No** |
| `modern-propagation-operators.md` | Do gated / heterophily-aware operators beat Poisson? | Marginal. **Propagation is never the sole blocker** — this motivated R1 | Diagnostic → led to R1 |
| `phase45a-candidate-audit.md` | Can secondary entity modes be proposed? | Candidate recall on residual cells is **4.6%**. Retrieval, not ranking, is the bottleneck | **No** — phase stopped |

## Earlier studies, moved here during cleanup

These predate the phase numbering above and were referenced by nothing in `docs/`, `AGENTS.md`,
`README.md` or the application code. **Moved on judgement, not on instruction — pull them back
if they belong at top level.**

| Folder | What it is | Status as stated in its own text |
|---|---|---|
| `cross-dataset-transfer-v1/` | Frozen cross-dataset CEA risk-and-repair taxonomy over MammoTab25, BioDivTab and Tough Tables (222 frozen evaluated predictions) | "development analysis frozen; automatic qualitative coding is **not human validated**" |
| `external-calibration-study-v1/` | Prospective external calibration protocol, dataset shortlist, leakage checklist, cost plan | "supporting methods document; **not executed**" |

Both are about external validity / generalisation, so they may matter for the paper's
limitations discussion even though no current document cites them.

## Benchmark data

`benchmarks/` holds the raw outputs, figures and scripts for the phases above. The benchmark
folders for the *shipped* system stayed in `docs/benchmarks/`:

| Kept in `docs/benchmarks/` | Why |
|---|---|
| `phase36-authorization/` | The frozen operating point the current gates derive from |
| `phase43-authorization/` | Evidence for R1, which ships |
| `phase44-teaching/` | The R1 held-out confirmation |
| `phase46-backbone/` | The HarmonyGNN backbone comparison |
| `phase47-final/` | The final corpus result |

## Also here

`README-old-full.md` — the original 473-line repository README, superseded 2026-09-26. It holds
the phase-by-phase narrative and the complete annotation-pipeline command set as they stood when
each phase landed. The current README keeps the commands that still matter.

## Reading order, if you want the narrative

1. `phase2-boundary-graph.md` → the graph
2. `boundary-mechanism-experiments.md` → why Poisson replaced clamping
3. `repair-ceiling-error-decomposition.md` → where the remaining headroom is
4. `modern-propagation-operators.md` → why the operator was not the problem
5. `docs/authorization-calibration.md` → R1, the fix that followed
6. `docs/modern-graph-backbone.md` → the final backbone
7. `docs/final-corpus-evaluation.md` → the result
