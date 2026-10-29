# Can the authorization gates be calibrated better?

**Phase 43. Exploratory diagnostic, development only.** No production behaviour is changed. The
graph construction, reviewer evidence, repair mechanism and frozen `poisson_hybrid` operator are
unchanged. **The Phase 42 held-out set was not opened**, so every figure below is a development
estimate and the implementation proposal in §9 is conditional on a held-out confirmation that
has not yet been run.

## Question

Phase 42 showed that changing the propagation operator yields only marginal gains, and that of
939 recoverable-but-unrepaired cells, **none** is blocked by propagation alone while 44% are
blocked purely by `local_consistency` and `relative_support`. So:

> Can those two gates be calibrated more intelligently without increasing collateral damage?

## Answer

**Yes — but only through a structural rule, not through threshold tuning.**

Searching the threshold space finds large gains that **do not generalize**: of 26
cross-validated configurations that beat the frozen net benefit, **zero** stay within the frozen
harm rate across 10 fold assignments. The achievable exchange rate is about **7–11 extra net
repairs per extra broken cell** — a real trade, but not a free one.

A **parameter-free** rule does satisfy the objective outright:

> **Drop both gates when the reviewer's evidence is one-sided; keep the frozen gates when it is
> two-sided.**

| | Net | Δ | Broken | Harm rate | `rpi` repaired |
|---|---|---|---|---|---|
| Frozen Phase 36 | 1,749 | — | 72 | 0.0377 | 23 / 55 |
| **One-sided branch ungated** | **1,865** | **+116** | **74** | **0.0363** ✓ | **54 / 55** |

**+116 net repairs, 2 additional broken cells, and a harm rate *below* the frozen baseline.**
Nothing is fitted, so there is nothing to overfit.

---

## 1. Setup

555 Phase 42 development populations, 12,000 cells. Frozen gates are
`local_consistency ≥ 0.95` and `relative_support ≥ 0.94`; the structural gates (`base_include`,
connection, `has_neighbors`) are held fixed throughout, so only the two gates in question move.

Both swept quantities are independent of the thresholds being swept — `local_consistency`
derives from `base_include` and dominance, both fixed — so they were computed once and the whole
space explored by mask arithmetic, via a 2-D reverse cumulative sum over binned cells.

**Objective, held constant:** maximize net beneficial repairs subject to
**harm rate ≤ 0.0377**, the frozen baseline.

### The structural split that turns out to matter

**334 of 555 development populations use one-sided (clamped) evidence; 221 use two-sided
(Poisson).** This happens when the reviewer's second judgment agrees with the correction, so no
counterexample exists and `poisson_hybrid` falls back to clamped propagation.

`relative_support` is a cell's support divided by the population's peak support. Under Poisson
the support is already normalized by its own spread; under clamping it **decays with population
size**. One threshold cannot mean the same thing in both regimes. This was the hypothesis going
in, and it is what the data supports.

## 2. The threshold surface

| Configuration | Net | Δ | Broken | Harm rate |
|---|---|---|---|---|
| Frozen (0.95, 0.94) | 1,749 | — | 72 | 0.0377 |
| Best single global pair (0.55, 0.00) | 1,891 | +142 | 76 | 0.0363 |

The best global pair **discards `relative_support` entirely** and halves `local_consistency`.

![Authorization calibration](benchmarks/phase43-authorization/authorization-calibration.png)

## 3. Is one threshold pair enough? No — and the stratification is informative

In-sample optima under the global harm constraint:

| Policy | Net | Δ | Broken | Harm | Fitted thresholds |
|---|---|---|---|---|---|
| Single global pair | 1,891 | +142 | 76 | 0.0363 | (0.55, 0.00) |
| By evidence state | 1,931 | +182 | 82 | 0.0373 | one-sided (0.00, 0.00); two-sided (0.00, 0.98) |
| By population size | 1,916 | +167 | 74 | 0.0350 | large (0.00, 0.00); medium (0.94, 0.00); small (0.27, 0.99) |
| By evidence × size | 1,957 | +208 | 82 | 0.0364 | one-sided: all (0.00, 0.00) |

**Every stratified optimum independently sets the one-sided branch to (0.00, 0.00)** — drop both
gates. That convergence, across three different stratifications, is the strongest evidence in
this phase.

For the **two-sided** branch the fitted answer is different and stranger: drop
`local_consistency` but **tighten** `relative_support` to 0.98–0.99, *stricter* than frozen. That
is the part that fails to generalize.

## 4. Does threshold tuning generalize? No

Every fitted policy was re-run over **10 independent fold assignments × 5 folds**, sweeping the
harm cap used for fitting from 0.30× to 1.20× the frozen rate.

| Policy | Fit cap | Out-of-fold net | Δ vs frozen | Out-of-fold harm | Seeds within cap |
|---|---|---|---|---|---|
| Evidence × size | 0.0414 | 1,939 | **+190** | 0.0442 | **0 / 10** |
| Evidence × size | 0.0358 | 1,931 | +182 | 0.0415 | 0 / 10 |
| By population size | 0.0452 | 1,927 | +178 | 0.0448 | 0 / 10 |
| Evidence × size | 0.0339 | 1,903 | +154 | 0.0389 | 2 / 10 |
| By evidence state | 0.0113 | 868 | −881 | 0.0271 | 10 / 10 |

**26 out-of-fold configurations beat the frozen net benefit. Not one of them stays within the
frozen harm rate in 10/10 seeds, or even 8/10.** Every configuration that is reliably feasible
is far *worse* than frozen.

The panel in the figure shows why: out-of-fold harm rises above the constraint line as soon as
the fit cap exceeds roughly 0.030, and the in-sample feasibility that the fitting enforces
simply does not transfer.

**This is the phase's main methodological finding. The frozen Phase 36 point is not leaving
free benefit on the table — it sits on a real benefit–damage frontier.**

### The exchange rate

Across all 26 improving out-of-fold configurations, the median trade is **7.3 additional net
repairs per additional broken cell**; the best-shaped options reach 9–11.5. The largest gain
available, +190 net, costs +20 broken cells.

Whether that is worth taking is a product decision about how VisRevamp values a wrong repair
against a right one, not something this diagnostic can settle.

## 5. Pre-specified rules, with nothing fitted

The generalization failure above comes from *searching* 10,201 threshold pairs. A rule specified
in advance has nothing to overfit, so its development number is its estimate.

| Rule | Net | Δ | Broken | Harm rate | Within frozen harm rate? | `rpi` |
|---|---|---|---|---|---|---|
| **R0** Frozen Phase 36 | 1,749 | — | 72 | 0.0377 | — | 23 / 55 |
| **R1** One-sided: drop both gates; two-sided frozen | **1,865** | **+116** | **74** | **0.0363** | **yes** | **54 / 55** |
| **R2** One-sided: drop `relative_support` only | 1,780 | +31 | 73 | 0.0375 | yes | 54 / 55 |
| **R3** Drop `relative_support` on both branches | 1,780 | +31 | 73 | 0.0375 | yes | 54 / 55 |
| **R4** Drop `local_consistency` on both branches | 1,898 | +149 | 103 | 0.0456 | no | 23 / 55 |
| **R5** Drop both gates on both branches | 1,935 | +186 | 110 | 0.0471 | no | 54 / 55 |

Three things fall out of this table.

**R2 and R3 are identical.** Dropping `relative_support` on the two-sided branch changes nothing
at all — **`relative_support` only ever binds under one-sided clamped evidence**, exactly as the
scale argument predicts. It is dead code in the Poisson regime.

**R4 and R5 show where the damage comes from.** Relaxing the *two-sided* branch is what pushes
harm from 0.0363 to 0.0456–0.0471. Every unacceptable rule is one that relaxes two-sided
populations.

**R1 is the only rule that gains substantially while lowering the harm rate.**

## 6. The named case: `rpi`

68 cells, all sharing one gold entity, 55 currently wrong, and the reviewer's correction is
accepted for all 68. One-sided evidence.

- Frozen gates repair **23 of 55**.
- Under R1, **54 of 55**, with **zero** broken cells.
- The 31 blocked cells all had `local_consistency` = **1.000** and `relative_support` between
  **0.853 and 0.900** — just under the 0.94 threshold, because clamped support decays across a
  68-cell population.

`rpi` was never a propagation failure. It was `relative_support` applied in a regime it was not
calibrated for.

## 7. Where the extra benefit and damage land

Relaxing to the best in-sample global pair, 33 populations gain (+155 net) and 5 newly break
cells (+8 broken):

| Stratum | Net | Newly correct | Newly broken |
|---|---|---|---|
| **One-sided (clamped)** | **+115** | +117 | **+2** |
| Two-sided (Poisson) | +32 | +38 | +6 |
| Small (<20) | +108 | +113 | +5 |
| Medium (20–99) | +29 | +32 | +3 |
| Large (100+) | +10 | +10 | +0 |
| Homogeneous *[oracle]* | +39 | +39 | +0 |
| Heterogeneous *[oracle]* | +108 | +116 | +8 |

The one-sided branch yields **58 net repairs per broken cell**; the two-sided branch yields
**5**. That ratio is the whole argument for R1.

Largest gains: `rpi` (+31), `roe` (+10), `indianapolis` (+10), `2018` (+10). New damage is
concentrated in small heterogeneous populations: `hamlet` (5 cells, 4 gold entities, +2 broken),
`croydon south` (+2), `1992` (+2).

## 8. Conclusions

1. **Authorization calibration is genuinely the next source of headroom, but not via threshold
   search.** Tuning gains +142 to +208 in-sample and none of it survives cross-validation
   within the harm constraint.
2. **The frozen Phase 36 point is well calibrated for its harm rate.** Every reliably feasible
   alternative is worse. It is on the frontier, not behind it.
3. **The available trade is roughly 7–11 net repairs per extra broken cell.** A decision, not a
   bug.
4. **`relative_support` is miscalibrated in one specific, identifiable regime.** It only ever
   binds under one-sided clamped evidence, where support decays with population size, and there
   it blocks correct repairs — 31 of them in `rpi` alone.
5. **One threshold pair is not enough, and the factor that matters is evidence state, not
   population size or homogeneity.** All three stratifications independently converge on
   ungating the one-sided branch.
6. **A parameter-free structural rule satisfies the stated objective**: +116 net repairs, +2
   broken, harm rate 0.0363 < 0.0377.

## 9. Proposed implementation change — not yet made

**Proposal.** In `decision_masks`, apply `local_consistency` and `relative_support` only when
`evidence_state` is two-sided. When the reviewer supplied no counterexample and propagation fell
back to clamping, authorize on the structural gates alone (`base_include`, the stricter one-sided
connection threshold of 0.85, and `has_neighbors`).

**Why this is defensible rather than threshold-fitting.** Both gates are scale-normalizations
designed against Poisson support. Under clamping one of them (`relative_support`) measures a
quantity that shrinks with population size, and the other (`local_consistency`) is largely
redundant with the one-sided connection gate, which is already stricter at 0.85.

**Required before implementing, in order:**

1. **Confirm R1 on the Phase 42 held-out 368 populations**, once, without retuning. This phase
   deliberately did not open it.
2. Check that the harm rate stays at or below the frozen rate on held-out, not just development.
3. Add propagation-boundary tests covering the one-sided branch, per `AGENTS.md`.
4. Record the change in `docs/decisions.md` with the evidence-state rationale.

**Do not implement R4, R5, or any fitted threshold pair.** All of them raise the harm rate, and
the fitted ones do not generalize.

## 10. Caveats

1. **Development only.** Held-out was not opened. Every number here is a development estimate.
2. **R1 was selected from six pre-specified rules**, which is still selection, though over six
   interpretable options rather than 10,201 threshold pairs. Its margin (0.0363 against a 0.0377
   cap) is comfortable but not large.
3. **Oracle-reviewer simulation throughout** (`docs/decisions.md` entry 120).
4. **Gold homogeneity is not observable at runtime** and is used only as a labelled diagnostic
   stratification. Evidence state and population size are observable.
5. **The 2-judgment reviewer evidence is fixed.** A different teaching budget would change which
   populations are one-sided and therefore how much R1 is worth.
6. **`rpi` is a single population** contributing 31 of the +116. The rule is not built on it —
   33 populations gain — but it is a large single contributor.
7. Populations with fewer than 5 occurrences and multi-repair scenarios remain excluded.

## Artifacts

- `docs/benchmarks/phase43-authorization/authorization-calibration.{png,svg,pdf}`
- `docs/benchmarks/phase43-authorization/threshold-surface.json` — the full net/harm surface
- `docs/benchmarks/phase43-authorization/stability.json` — 10 seeds × 5 folds × 19 harm caps
- `docs/benchmarks/phase43-authorization/fixed-rules.json` — the six pre-specified rules
- `docs/benchmarks/phase43-authorization/decomposition.json` — per-population gains and damage
- `docs/benchmarks/phase43-authorization/exchange-rate.json` — improving points and their cost
- `docs/benchmarks/phase43-authorization/scripts/`
