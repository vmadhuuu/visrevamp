# Boundary mechanism experiments — consolidated record

Six completed experiments on the repair-boundary inference mechanism, plus the held-out
confirmation. Experiments 1-6 are on the **frozen development split**
(`docs/research-log/benchmarks/phase35/split.json`), 453 scenarios / 42,081 evaluated cases, using the gated
two-layer pipeline (`infer_boundary` → `decision_masks`). Held-out was untouched throughout all six
experiments and was opened exactly once afterwards, on the already-frozen mechanism — see
*Held-Out Confirmation*. **The mechanism evaluation is closed; thresholds must not be retuned.**

## Baseline lineage (read this first)

"Arm A" below is **not** the originally released configuration. Three configurations exist:

| configuration | nonteacher precision | recall | damage | net benefit |
|---|---|---|---|---|
| Margin heuristic baseline | 0.602 | 0.174 | 105 | 1085 |
| Originally released graph config | 0.744 | 0.253 | 57 | 920 |
| **Arm A** (absolute support gates removed) | 0.570 | 0.403 | 493 | 1060 |
| **Arm C** (Arm A + Poisson operator) | **0.619** | **0.431** | **388** | **1274** |

The originally released config had high precision but was effectively inert on realistic
population sizes: propagated support scales down with population size (~0.94 on a 4-case graph,
~0.26 on a 100-case component), while three separate gates were set at 0.30–0.60. On a live
557-case region it proposed exactly **1** changed case. Removing those size-dependent absolute
gates produced Arm A, which trades precision for coverage. Arm C is measured against Arm A.

---

## 1. Propagation operator

**Problem.** Hard-clamped harmonic propagation degenerates at low label rates on near-uniform
graphs. The graph is scoped to a single normalized mention, so nodes are near-identical: in one
557-case region all 10,784 edges have weight ≥ 0.75, median **0.999**. Consequence: with one
positive and one negative seed in the same component, every unlabeled node received *exactly*
equal support from both — dominance 0.5000 at min and max, balance 0.0000. The clamped operator
collapsed a 557-case population to **2 distinct scores**.

**Hypothesis.** The tie is a mathematical property of clamping, not of edge weighting. Replacing
clamping with mean-zero sources (`L u = Σ(yⱼ − ȳ)δⱼ`, Calder et al., *Poisson Learning*, ICML 2020)
should yield a signed, non-constant solution whose scale comes from the sources rather than the
population size.

**Setup.** Arm A = `operator: clamped` (current). Arm C = `operator: poisson_hybrid` — Poisson when
both teaching classes exist, clamped when one-sided. The hybrid is required: Poisson is exactly
degenerate with a single seed (`max|u| = 0`), because centering one label gives a zero source.
Everything else held constant.

**Canonical gated results (production code path).**

| | Arm A all | Arm C all | Arm A nonteacher | Arm C nonteacher |
|---|---|---|---|---|
| precision | 0.6386 | **0.6804** | 0.5697 | **0.6185** |
| recall | 0.4736 | **0.4985** | 0.4026 | **0.4309** |
| benefit | 2073 | **2182** | 1553 | **1662** |
| damage | 493 | **388** | 493 | **388** |
| net benefit | 1580 | **1794** | 1060 | **1274** |

Arm C improves every axis simultaneously: net benefit +20%, damage −21%.

**Two-sided teaching — the mechanistic result.**

| evidence state (nonteacher) | Arm A | Arm C |
|---|---|---|
| supporting only | net +1074 | net +1074 (path unchanged) |
| **two-sided** | prec 0.214, damage 112, **net −14** | prec 0.453, damage 7, **net +201** |

Under the clamped operator, two-sided teaching was **net harmful** — a counterexample destroyed
more value than it created. Poisson turns it into a net positive. This is the clearest evidence
that the operator change addresses a real mechanism rather than shifting thresholds.

**Population size (nonteacher).**

| size | Arm A precision | Arm C precision | Arm A damage | Arm C damage | Arm A net | Arm C net |
|---|---|---|---|---|---|---|
| small | 0.888 | 0.888 | 3 | 3 | 148 | 148 |
| medium | 0.717 | 0.705 | 67 | 70 | 772 | 746 |
| large | 0.406 | **0.497** | 423 | **315** | 140 | **381** |

Large populations improve most (net benefit 2.7×) yet remain the weak region at ~0.50 precision
and 315 of 388 total damage units (81%).

**Teaching-budget curve (nonteacher, paired nested cohort).**

| k | Arm A precision | Arm C precision | Arm A net | Arm C net |
|---|---|---|---|---|
| 1 | 0.439 | 0.439 | 249 | 249 |
| 2 | 0.653 | **0.798** | 435 | **529** |
| 3 | 0.746 | 0.744 | 376 | 497 |

Net benefit peaks at **k = 2** in both arms and declines at k = 3. Verified programmatically:
the k strata are the *same* 151 scenarios with *nested* teacher sets, so this is a paired
marginal-value measurement rather than differing subsets.

**Accounting verification.** 70/70 assertions pass: every stratum (size, k, evidence-state) sums
exactly to its total for both `all` and `nonteacher` in both arms; `all.damage == nonteacher.damage`
in both arms (teachers are clamped to correct labels and cannot be damaged).

**Conclusion.** The clamped operator has a specific, diagnosable mathematical failure at low label
rates, and mean-zero source propagation fixes it. The gain is concentrated exactly where the theory
predicts — the two-sided case — and is Pareto-improving overall.

**Decision.** Arm C checkpointed behind `InferenceConfig.operator`, **default `clamped`**; Arm A
preserved unchanged as the shipped path and reference. Six tests added, including one that pins the
degeneracy itself (clamped propagation must tie on a uniform graph) so a regression fails loudly.
229 backend tests pass. Held-out untouched.

Against the project's own `choose_operating_point` feasibility rule, Arm C satisfies **1 of 3**
constraints (nonteacher precision 0.6185 ≥ 0.602 passes; `all` precision 0.6804 < 0.7287 and
damage 388 > 105 fail). It is a scientific improvement, not yet a shippable operating point.

---

## 2. Row-context gate

**Motivation.** The fused similarity saturates near 1.0, so contextual exceptions may be dragged
into CHANGE by mention/schema/candidate agreement even when the surrounding row contradicts the
repair. Canonical example: `J2 League` in a 2001 Ventforet Kofu row versus a 2016 Rosso Kumamoto
row — identical mention, identical schema, different situation. Hypothesis: row-context
compatibility used as an **independent gate** (not another fused term) should suppress those cases.

**Method.** Row-context compatibility = Jaccard overlap of normalized tokens from
`surrounding_pairs` (the row's other cells), taken as the maximum against the taught positive
examples. Measured over all Arm C affected cases. The standalone loop reproduced Arm C's
benefit = 1662 and damage = 388 exactly, confirming the measurement matches the production pipeline.

**Distributions.**

| affected cases | n | mean | median | % below 0.10 |
|---|---|---|---|---|
| benefit | 1662 | 0.251 | 0.200 | 35.8% |
| damage | 388 | **0.062** | **0.000** | **89.4%** |
| repairable but not affected | 2195 | 0.216 | 0.000 | 59.1% |

The signal discriminates in aggregate: damaged cases overwhelmingly have near-zero row overlap.

**Threshold sweep (gate removes cases below τ).**

| τ | damage removed | benefit removed | net cases |
|---|---|---|---|
| 0.05 | 87.4% | 27.9% | **−124** |
| 0.10 | 89.4% | 35.8% | −248 |
| 0.15 | 91.0% | 44.0% | −379 |
| 0.20 | 91.2% | 49.8% | −474 |
| 0.30 | 92.0% | 64.5% | −715 |
| 0.40 | 94.3% | 75.6% | −890 |

Every threshold is net-negative under equal benefit/damage weighting.

**Population-size failure mode.**

| size | benefit mean | damage mean |
|---|---|---|
| small | 0.552 | 0.028 (n = 3) |
| **medium** | 0.282 | **0.336** ← inverted |
| large | 0.150 (54.2% < 0.10) | 0.001 (99.0% < 0.10) |

Two independent failures. In **medium** populations the signal is *reversed* — damaged cases have
higher row compatibility than beneficial ones — so a global gate would harm the stratum that
currently contributes the most net benefit (746). In **large** populations the signal looks
excellent against damage, but 54% of *beneficial* large-population repairs are also
context-disjoint, so gating there reduces large net benefit from 381 to ~316.

**Conclusion.** Row context carries real signal about damage but cannot serve as a hard gate: it is
anti-correlated in one stratum and absent for roughly half of beneficial repairs in another.
Re-weighting the fusion cannot repair a signal that points the wrong way.

**Decision.** Rejected as a default propagation/eligibility gate. Retained as a possible
**conservative risk–coverage control**: at τ = 0.05 it trades 464 benefit for 339 damage, which is
favourable when damage is weighted above benefit — break-even at a damage:benefit cost ratio of
approximately **1.37 : 1**. Not implemented.

---

## 3. Teach Next at equal human cost

**Design.** Maximally controlled paired comparison. The same 151 scenarios, the same first teaching
example (the scenario seed), the same Arm C operator, the same gating configuration, and the same
evaluation pipeline. **Only the choice of the second teaching example varies.** The second example's
label is supplied by gold in both arms (simulated oracle reviewer). Metrics are computed at exactly
two human judgments.

- **Baseline:** `pool[0]` — the harness's existing deterministic hash-ordered choice.
- **Teach Next:** `rank_queries(...)` recommendation computed on the k=1 boundary.

145 of 151 scenarios produced genuinely different picks; 6 were identical; 2 returned no
recommendation and fell back to the baseline pick. S² was not included as an arm: it requires
oppositely labelled vertices to define a bisection query, which do not exist at k = 1.

**Aggregate (nonteacher, exactly two judgments).**

| | baseline | Teach Next |
|---|---|---|
| precision | **0.7977** | 0.5869 |
| recall | 0.4320 | **0.4534** |
| benefit | 556 | **584** |
| damage | **27** | 226 |
| **net benefit** | **529** | **358** |
| unresolved fraction | 0.8654 | 0.7799 |

Teach Next finds 28 more repairs and pays 8.4× more damage for them.

**Population size.**

| size | baseline net | Teach Next net | baseline damage | Teach Next damage |
|---|---|---|---|---|
| small | 54 | 51 | 1 | 1 |
| medium | 277 | **300** | 14 | 56 |
| large | **198** | **7** | 12 | **169** |

**Paired per-scenario deltas (Teach Next − baseline).**

| cohort | n | mean | median | wins | losses | ties | total |
|---|---|---|---|---|---|---|---|
| all scenarios | 151 | −1.132 | 0 | 20 | 13 | 118 | **−171** |
| picks differ | 145 | −1.179 | 0 | 20 | 13 | 112 | −171 |

Wins outnumber losses and the median delta is zero; the aggregate loss is driven by a small number
of catastrophic large-population scenarios (worst single scenario: −77).

**Selected-teacher failure modes.**

| Teach Next picked | n | total net delta | extra damage vs baseline |
|---|---|---|---|
| positive | 50 | −14 | **+150** |
| negative | 101 | **−157** | +49 |

A high-influence *positive* example floods CHANGE and adds damage. A high-influence *negative*
example floods KEEP and suppresses correct repairs. The label distribution is essentially identical
between arms (50/101 vs 51/100), so the scorer is not preferentially discovering the opposite class.

**Degree / influence diagnosis.**

| size | Teach Next mean degree of pick | baseline mean degree | net delta |
|---|---|---|---|
| small | 10.90 | 10.57 | −3 |
| medium | 33.24 | 18.65 | +23 |
| large | **52.70** | 19.86 | **−191** |

In large populations the scorer selects cases with 2.7× the connectivity of an arbitrary case. This
is the `influence` term (weight 0.35) behaving as specified: `impact = adjacency @ (uncertainty *
untaught)` rewards cases adjacent to many uncertain untaught cases, i.e. hubs. Seven of the eight
worst scenarios have `influence ≥ 0.83`, most at 1.00. Two of the worst picked a node with
`positive_connection = 0.0` — a hub in a different graph component entirely, which the `diversity`
term (1 − max connection) actively rewards.

**Conclusion.** The selection score maximizes how much the boundary *moves*, regardless of direction.
That is the correct objective for reducing uncertainty and the wrong objective for maximizing safe
repair gain: it amplifies correct and incorrect propagation alike, and in large populations — where
precision is ~0.50 — the amplification is net-harmful.

**Decision.** Do not bank the current Teach Next scorer. No change made to `teaching.py`.

---

## 4. Correctness-signal pre-check (read-only diagnostic)

**Motivation.** A risk-aware Teach Next objective of the form `E[benefit] − λ·E[damage]` requires a
per-case estimate of **P(the current prediction is wrong)** — benefit accrues from changing a wrong
annotation, damage from changing a correct one, and the two differ only by ground truth. Gold may
evaluate a selection but must never feed it. This diagnostic asked whether any inference-time signal
supports such an estimate. No model was fitted; go/no-go only.

**Target and unit.** `wrong_before = 1` when the current prediction is not in the gold accepted set.
**8,085 unique cases** across the development populations, base rate **0.3795**. (The harness's
42,081 figure counts each case once per scenario; this counts each case once.) AUROC is oriented so
that > 0.5 means the signal predicts *wrong*.

**`risk_signals` are unavailable on the evaluation population.**

| | |
|---|---|
| evaluation cases | 8,085 |
| of those existing as DB records | 418 (5.2%) |
| DB records anywhere with non-empty `risk_signals` | 3,092 |

`load_population_cases()` constructs the evaluation population from parquet and never populates
`risk_signals`, so `risk_priority`, `risk_score` and `stored_model_score` have **0% coverage** over
the population a global scorer must serve. Not sparse — absent.

**Discrimination.**

| signal | coverage | AUROC | PR-AUC | note |
|---|---|---|---|---|
| `ranker_margin_top1_top2` | 0.979 | **0.653** | 0.477 | top1 − top2 ranker score; best available |
| `prediction_is_nil` | 1.000 | 0.611 | 0.486 | binary |
| `prediction_absent` | 1.000 | 0.596 | 0.444 | prediction absent from candidate list |
| `predicted_retrieval_score` | 0.720 | 0.545 | 0.333 | ~chance |
| `candidate_count` | 1.000 | 0.536 | 0.398 | ~chance |
| `top_ranker_score` | 0.995 | 0.485 | 0.402 | direction opposite to assumed |
| `predicted_ranker_score` | 0.720 | 0.433 | 0.293 | direction opposite to assumed |
| `predicted_rank` | 0.720 | 0.424 | 0.298 | direction opposite to assumed |
| `typed_candidate_fraction` | 0.995 | n/a | n/a | fewer than two distinct values |

**Stratum stability (AUROC).**

| signal | small | medium | large |
|---|---|---|---|
| `ranker_margin_top1_top2` | 0.731 | 0.670 | 0.640 |
| `prediction_is_nil` | 0.594 | 0.590 | 0.621 |
| `predicted_ranker_score` | 0.305 | **0.708** | **0.252** |
| `top_ranker_score` | 0.497 | **0.707** | **0.326** |
| `predicted_rank` | 0.630 | 0.551 | 0.354 |

The ranker-confidence signals **invert between strata** — `predicted_ranker_score` reaches 0.708 in
medium populations and 0.252 in large ones. Only `ranker_margin_top1_top2` and `prediction_is_nil`
hold their direction across all three.

**Calibration** (treating `P(wrong) = 1 − score`).

| signal | Brier | base-rate Brier |
|---|---|---|
| `predicted_ranker_score` | 0.3035 | 0.2163 |
| `top_ranker_score` | 0.3140 | 0.2357 |
| `predicted_retrieval_score` | 0.3033 | 0.2163 |

All are **worse than predicting the base rate**, and reliability bins are non-monotonic: for
`predicted_ranker_score`, bins [0.0,0.2), [0.4,0.6) and [0.6,0.8) give observed wrong rates of
0.361, **0.018** and 0.351.

**Conclusion.** No broad-coverage inference-time signal supports a usable per-case `P(wrong)`
estimate. The best available (`ranker_margin_top1_top2`, AUROC 0.653) is weak; nothing is
calibrated; three signals reverse direction across strata; the purpose-built risk fields do not
exist on the evaluation population. Because benefit and damage are distinguished *solely* by
correctness, an estimator this weak reduces `E[benefit] − λ·E[damage]` to approximately "count of
cases that would change" — the quantity the influence score already maximizes, and which
Experiment 3 showed to be harmful.

**Decision.** Branch closed. Do not build a per-case `P(wrong)` model, and do not found the Teach
Next objective on estimated benefit/damage. Teach Next must be reformulated around a gold-free
boundary objective. Recorded for later use: `ranker_margin_top1_top2` is the one stable,
broad-coverage risk signal available (0.640–0.731 across strata) should a secondary risk modifier
ever be wanted; λ ≈ 1.4 remains only a sensitivity anchor from the Experiment 2 break-even, not a
justified cost ratio.

---

## 5. Selective authorization — risk–coverage frontier and frozen operating point

**Motivation.** Arm C is a scientific improvement but satisfies only 1 of 3 `choose_operating_point`
constraints, so it is not shippable. This experiment asked whether a *selective* authorization
layer — using only scale-free inference-time quantities Arm C already produces — can reach a
feasible operating point while still delivering materially more repair coverage than the originally
released configuration.

**Method.** Gates applied on top of the existing `decision_masks` include mask, swept on the frozen
development split. All quantities are inference-time; gold evaluated operating points only and was
never a feature. No new graph features and no learned correctness model.

- `positive_connection ≥ c` — path-product connection, scale-free
- `positive_local ≥ l` — neighbourhood consistency, already a fraction
- `relative_support ≥ r` — **support divided by that population's own peak among untaught reachable
  cases**, the scale-free form of the support gate whose absolute form was the original defect
- optionally require two-sided evidence

A broad sweep (72 points) located the feasible region; a narrow refinement (50 points) around
`c ∈ [0.75, 0.85]`, `l ≈ 0.95`, `r ∈ [0.90, 0.98]` selected the frozen point.

**Relative support is the decisive lever.** At fixed `c = 0.75, l = 0.95`:

| `r` | benefit | damage | precision |
|---|---|---|---|
| 0.00 | 1547 | 381 | 0.653 |
| 0.90 | 1290 | 102 | 0.742 |
| 0.92 | 1230 | 89 | 0.752 |
| **0.94** | **1142** | **70** | **0.764** |
| 0.96 | 969 | 57 | 0.778 |
| 0.98 | 694 | 32 | 0.790 |

Moving `r` from 0 to 0.94 removes **82% of damage for 26% of benefit**. Requiring two-sided evidence
proved a poor lever — it *lowers* precision (0.495 at `c = 0.75`), because two-sided scenarios are
the intrinsically harder ones.

**Frozen operating point: `connection ≥ 0.75, local ≥ 0.95, relative support ≥ 0.94`, Arm C
operator.** Verified through the production code path.

| | all | nonteacher |
|---|---|---|
| precision | 0.8252 | 0.7644 |
| recall | 0.3797 | 0.2961 |
| benefit | 1662 | 1142 |
| damage | 70 | 70 |
| net benefit | 1592 | 1072 |
| unresolved fraction | 0.9033 | 0.9231 |

Feasibility — **all three constraints satisfied**, with margin:

| constraint | required | achieved |
|---|---|---|
| all precision | ≥ 0.7287 | 0.8252 ✓ |
| nonteacher precision | ≥ 0.6020 | 0.7644 ✓ |
| all damage | ≤ 105 | **70** ✓ (33% margin) |

Against the originally released configuration, the frozen point is better on **precision and
coverage simultaneously**:

| nonteacher | released | frozen |
|---|---|---|
| precision | 0.7441 | **0.7644** |
| recall | 0.2533 | **0.2961 (+17%)** |
| benefit | 977 | **1142 (+17%)** |
| damage | 57 | 70 |

**Population size (nonteacher).**

| size | precision | recall | benefit | damage | coverage |
|---|---|---|---|---|---|
| small | 0.9864 | 0.6250 | 145 | 2 | 0.2385 |
| medium | 0.8255 | 0.3841 | 686 | 47 | 0.1473 |
| large | 0.6027 | 0.1691 | 311 | 21 | 0.0251 |

Large populations retain useful coverage at 0.60 precision with 21 damage units, versus 0.497
precision and 315 damage under unrestricted Arm C.

**A measurement correction found during verification.** The sweep's `all`-group figures understated
benefit (1381 vs 1662) because the sweep applied the authorization gates to teacher cases, while
`decision_masks` force-includes teachers via `include |= evidence.supporting` *after* gating. The
teacher contribution is 520 in both the unrestricted and frozen runs, confirming the cause. The
`nonteacher` figures — the primary selection metric — were identical under both, including all three
size strata. Values recorded here come from the production code path.

**Conclusion.** A feasible selective operating point exists. Population-relative support is the key
scale-free authorization signal: the original design's instinct to gate on support was correct, and
the defect was that the gate was absolute and therefore drifted with population size.

**Decision.** Operating point frozen and recorded at
`docs/benchmarks/phase36-authorization/frozen-operating-point.json`, pinned by tests.
`minimum_relative_support` was added to `DecisionConfig` with default **0.0 (disabled)**, so shipped
behaviour is unchanged and the frozen point must be applied explicitly; 232 backend tests pass. The
rule is frozen **before** held-out is opened and must not be re-tuned afterwards, or held-out becomes
part of model selection.

---

## 6. Final Teach Next — safe-boundary selection at a fixed human budget

**Question.** With the mechanism frozen (`operator = poisson_hybrid`, connection ≥ 0.75,
local ≥ 0.95, relative support ≥ 0.94), can strategic selection of the **second** teaching example
expand safely authorizable repair coverage at the same two-judgment budget?

**Design.** The same paired k=1→k=2 development scenarios, the same first teaching example, the
same frozen operator and authorization rule, the same evaluation. **Only the second example's
selection varies.** Its label is supplied by gold in all arms (simulated oracle reviewer). Gold is
used only after selection.

1. **hash** — `pool[0]`, the harness's deterministic choice.
2. **teachnext** — the existing influence/uncertainty `rank_queries()` scorer.
3. **safe** — new gold-free selector: candidates restricted to the connected repair region
   (`positive_connection > 0`); for each candidate both answers are simulated (INCLUDE and
   EXCLUDE); Arm C plus the frozen rule is rerun for each branch; the number of nonteacher cases
   **safely authorized for CHANGE** is measured against the k=1 authorized set; candidates are
   ranked by the **worst case across the two answers**. Nothing rewards degree, influence, cases
   moved, or cases resolved. The only inputs are the boundary, the frozen rule, and the reviewer's
   own stated correction.

151 scenarios; the safe selector chose differently from hash in **138** and from teachnext in 147,
examining 2,714 candidates (≈18 per scenario under a cap of 20).

**Results (nonteacher, exactly two judgments, frozen rule).**

| | hash | teachnext | safe |
|---|---|---|---|
| precision | **0.8792** | 0.6995 | 0.7143 |
| recall | 0.3279 | **0.3525** | 0.3181 |
| benefit | 422 | **454** | 405 |
| damage | **17** | 96 | 67 |
| **net benefit** | **405** | 358 | 338 |
| authorized-CHANGE coverage | 0.0350 | 0.0473 | 0.0413 |
| unresolved fraction | 0.9167 | 0.8463 | 0.9121 |

These hash figures differ from Experiment 3's because that experiment ran at *unrestricted* Arm C;
the frozen rule is more selective, so benefit falls and precision rises.

**Population size.**

| size | hash net | teachnext net | safe net | hash prec | teachnext prec | safe prec |
|---|---|---|---|---|---|---|
| small | 51 | 51 | **56** | 0.9811 | 0.9811 | 0.9828 |
| medium | 257 | **275** | 211 | 0.9639 | 0.8099 | 0.8185 |
| large | **97** | 32 | 71 | 0.6867 | 0.3874 | 0.5023 |

**Paired per-scenario net deltas versus hash.**

| selector | n | mean | median | wins | losses | ties | total | worst |
|---|---|---|---|---|---|---|---|---|
| teachnext | 151 | −0.311 | 0 | 16 | 12 | 123 | **−47** | −37 |
| safe | 151 | −0.444 | 0 | 12 | 20 | 119 | **−67** | −34 |

Large-population subset: teachnext total **−65** with 3 scenarios worse than −10; safe total
**−26** with 2.

**The safe selector achieved its narrow goal.** Restricting candidates to the connected region
halved large-population damage relative to the influence scorer (large precision 0.5023 vs 0.3874,
large net 71 vs 32) and removed the cross-component failures of Experiment 3. It also wins outright
in small populations. It was not enough to beat an arbitrary in-region pick.

**Why every expansion objective loses at this operating point.** Both selectors *increase*
authorized-CHANGE coverage (0.0350 → 0.0473 and → 0.0413) and both lose net benefit. The frozen
rule already selects the highest-confidence subset — hash reaches 0.879 precision at k = 2 — so any
selector that expands that set necessarily admits cases the rule ranked *below* those already
included. Marginal precision declines by construction. "Maximize safely authorized coverage" is
still a quantity objective, and at a 0.88-precision operating point there is almost no headroom for
additional coverage to be net-positive.

This also bounds the candidate cap's effect: a wider search would surface candidates with *larger*
coverage gains, which is the losing direction, since no term in the score rewards precision.

**Conclusion.** No second-example selector tested beats an arbitrary in-region pick at a
two-judgment budget under the frozen rule. Strategic teaching-example selection does not pay at this
operating point.

**Decision.** Do not bank either selector. `teaching.py` unchanged. Algorithm development stops. The
selected mechanism is **Arm C plus the frozen authorization rule**, with the second teaching example
taken from the connected repair region without further optimization.

**Process note.** The first run of this experiment silently produced an invalid teachnext arm —
151/151 fallbacks and numbers byte-identical to hash — because `validate_shared_graph` rejects an
inference whose `parameters["decision"]` does not equal `decision_config()`, and the frozen config
differs from the yaml. A broad `except Exception` converted the error into a silent fallback. It was
caught only because two arms producing identical totals is implausible. Recorded because the same
failure mode would silently invalidate any future arm.

---

## Held-Out Confirmation

Held-out was opened **once**, after the mechanism and authorization rule were frozen and recorded,
and run exactly as frozen with no tuning. The frozen configuration was read from
`docs/benchmarks/phase36-authorization/frozen-operating-point.json` rather than retyped.

**Frozen mechanism on held-out** — 186 scenarios, 15,186 evaluated cases.

| | all | nonteacher |
|---|---|---|
| evaluated cases | 15,186 | 14,814 |
| affected | 757 | 540 |
| gold scope | 1,284 | 1,067 |
| precision | 0.8005 | 0.7204 |
| recall | 0.4720 | 0.3646 |
| benefit | 606 | 389 |
| damage | **9** | **9** |
| net benefit | 597 | 380 |
| unresolved fraction | 0.8796 | 0.9016 |

**Feasibility against the margin baseline recomputed on held-out.** The constraints are defined
relative to the margin heuristic, so the baseline is recomputed on the same split rather than
reusing development thresholds.

| constraint | required | achieved | |
|---|---|---|---|
| all precision | ≥ 0.5706 | 0.8005 | **PASS** |
| nonteacher precision | ≥ 0.4340 | 0.7204 | **PASS** |
| all damage | ≤ 18 | **9** | **PASS** |

The held-out margin baseline is weaker than development's, so that bar is lower in absolute terms.
**The frozen rule also clears the original development thresholds unchanged**: all precision
0.8005 ≥ 0.7287, nonteacher precision 0.7204 ≥ 0.6020, all damage 9 ≤ 105. Both readings pass.

**Direct comparison to the held-out margin baseline** — better on all four axes simultaneously.

| nonteacher | margin baseline | frozen mechanism |
|---|---|---|
| precision | 0.4340 | **0.7204** |
| recall | 0.2774 | **0.3646** |
| benefit | 296 | **389** |
| damage | 18 | **9** |
| net benefit | 278 | **380** |

**Development versus held-out (nonteacher).**

| | development | held-out |
|---|---|---|
| precision | 0.7644 | 0.7204 |
| recall | 0.2961 | 0.3646 |
| benefit | 1142 | 389 |
| damage | 70 | 9 |
| net benefit | 1072 | 380 |
| damage rate | 70 / 41,175 = 0.0017 | 9 / 14,814 = 0.0006 |

Precision falls 4.4 points — a modest and expected amount of selection optimism. Recall is higher on
held-out. Absolute counts are not comparable because held-out is roughly half the size.

**Independent replication of the k = 2 net-benefit peak.** The development finding that additional
teaching has diminishing and then negative marginal value reproduces on held-out, on data never used
for any selection decision.

| k | precision | benefit | damage | net benefit |
|---|---|---|---|---|
| 1 | 0.5115 | 133 | 8 | 125 |
| **2** | 0.8839 | 137 | 1 | **136** |
| 3 | 0.9520 | 119 | 0 | 119 |

**Evidence state (nonteacher).**

| state | scenarios | precision | benefit | damage | net |
|---|---|---|---|---|---|
| supporting only | 105 | 0.7289 | 363 | 9 | 354 |
| two-sided | 81 | 0.6190 | 26 | 0 | **26** |

Two-sided teaching produces zero damage on held-out, consistent with Arm C's development figure of 7.

**Population size (nonteacher).**

| size | scenarios | precision | recall | benefit | damage | net |
|---|---|---|---|---|---|---|
| small | 42 | 0.8500 | 0.8500 | 68 | 4 | 64 |
| medium | 102 | 0.7926 | 0.3895 | 298 | 5 | 293 |
| large | 42 | **0.2738** | 0.1036 | 23 | **0** | 23 |

**Strata reconciliation.** All three breakdowns sum exactly to the nonteacher totals —
benefit 389 and damage 9 across size, k and evidence-state.

### Caveats on the held-out result

**1. Held-out is compositionally easier than development.** It contains 8 large populations of 68
(12%) versus 30 of 131 (23%) in development. Large populations are where damage concentrates, so the
very low aggregate damage of 9 must not be attributed entirely to the mechanism — part of it is the
split's composition. The damage *rate* is also lower (0.0006 vs 0.0017), and the same compositional
caveat applies to that comparison.

**2. Large-population precision is low on held-out and should be treated as an open limitation.**
At 0.2738 it is far below development's 0.6027. Two facts qualify it without excusing it: damage in
that subgroup is **zero**, and the subgroup is small (42 scenarios over 8 populations, 23 benefit
units). With damage at zero, the non-true-positive affected cases are predominantly gold entries
carrying **multiple accepted URIs**, where the authorized change moves between two acceptable
answers — neither a repair nor a harm, but not counted as a true positive either. This is recorded
as an open question about large heterogeneous populations, not as a straightforward failure and not
as a result to be explained away. It is the same region that limited Experiments 1, 2, 3 and 5.

### Related: end-to-end system evaluation

The frozen mechanism was subsequently evaluated end to end against the official SemTab CEA metric
over all 84,907 targets, under a reviewer-effort budget — see `end-to-end-repair-evaluation.md`.
That evaluation applies this mechanism unchanged and does not retune it.

### Status: mechanism evaluation closed

The repair-boundary mechanism evaluation is **closed**. The frozen mechanism is:

- `operator = poisson_hybrid`
- `connection >= 0.75`
- `local >= 0.95`
- `relative_support >= 0.94`

It was frozen before held-out was opened, confirmed on held-out without modification, and **must not
be retuned on the basis of held-out results**. Any further threshold change would convert held-out
into another selection set and invalidate this confirmation. Subsequent work shifts to aligning
Views 5–7 with the frozen mechanism and planning the system and human evaluation.

---

## Current Design Conclusions

Only conclusions supported by the experiments above.

1. **Arm C is the current inference checkpoint.** Poisson-hybrid propagation is a Pareto improvement
   over Arm A on the development split and is checkpointed behind a flag, default off.
2. **Large populations remain the primary risk region.** They hold 315 of 388 damage units under
   unrestricted Arm C at ~0.50 precision, and they are where Experiments 2 and 3 both failed. Under
   the frozen authorization rule they retain useful coverage at 0.60 precision and 21 damage units.
3. **Hard row-context gating is not suitable as the default.** The signal is anti-correlated in
   medium populations and absent for roughly half of beneficial large-population repairs.
4. **More human effort is not automatically better.** On the paired random-teacher curve, net
   benefit peaks at **k = 2** and declines at k = 3.
5. **Influence/uncertainty-based active selection is misaligned with the repair objective**, because
   it rewards boundary movement rather than safe repair gain.
6. **A per-case `P(wrong)` estimate is not available**, so an expected benefit/damage objective is
   not computable at inference time. The next Teach Next design must use a **gold-free boundary
   objective** — reducing conflict/instability while controlling propagation reach — rather than
   estimated repair utility.
7. **A feasible selective operating point exists and is frozen.** `connection ≥ 0.75,
   local ≥ 0.95, relative support ≥ 0.94` over Arm C satisfies all three constraints with 33% damage
   margin, and beats the originally released configuration on precision *and* coverage
   simultaneously (+17% benefit and recall at higher precision).
8. **Population-relative support is the key scale-free authorization signal.** The original design's
   instinct to gate on support was right; the defect was that the gate was absolute.
9. **Strategic second-example selection does not pay at the frozen operating point.** Neither the
   influence/uncertainty scorer nor a worst-case safe-coverage selector beats an arbitrary in-region
   pick at a two-judgment budget. At 0.88 precision the rule has already taken the confident cases,
   so any coverage-expanding objective admits lower-precision ones by construction.
10. **Restricting teaching candidates to the connected repair region is worth keeping** as a
    constraint even though selection itself is not banked: it halved large-population damage versus
    unrestricted selection and removed cross-component failures.
11. **Algorithm development is closed.** The selected mechanism is Arm C plus the frozen
    authorization rule. No further graph, feature, weighting, or risk-model branches.
12. **The frozen mechanism is confirmed on held-out.** Opened once, after freezing, run unmodified:
    all precision 0.8005, nonteacher precision 0.7204, damage 9. It passes both the recomputed
    held-out feasibility bar and the original development thresholds, and beats the held-out margin
    baseline on precision, recall, benefit and damage simultaneously. The k = 2 net-benefit peak
    replicates independently.
13. **Large heterogeneous populations remain the open limitation.** Held-out large-population
    precision is 0.2738 with zero damage on a small subgroup; this is recorded as an open question,
    not a resolved result.
14. **The mechanism evaluation is closed.** No retuning on the basis of held-out.

---

## Caveats

- **Experiments 1-6 are development-split only.** Only the frozen mechanism was evaluated on
  held-out, once, after freezing. No individual experiment's findings were confirmed there.
- **Held-out is compositionally easier than development** (12% large populations versus 23%), so its
  low aggregate damage is partly a property of the split rather than of the mechanism.
- **Oracle-labeled simulation.** Second teaching examples are labelled from gold. Real reviewers
  will not always answer as gold does, so these figures are an upper bound on the human-in-the-loop
  behaviour they model.
- **The second-example baseline is deterministic, not random.** It is the harness's hash-ordered
  `pool[0]`, a fixed comparator rather than an average over random draws; no variance estimate over
  random second-example sampling was computed.
- **Damage and benefit are evaluation quantities, not calibrated per-case probabilities.** They
  count outcomes against gold under a hypothetical acceptance of all machine-included cases. They do
  not license statements of the form "this case has an X% chance of being wrong."
- **Arm A is not the originally released configuration** (see *Baseline lineage*). Comparisons in
  experiment 1 are Arm C vs Arm A, not against the shipped-at-project-start operating point.
- **Arm C strata vs totals.** Canonical Arm C *totals* come from the production code path
  (float64 eligibility-masked adjacency). The per-stratum breakdowns were computed with an
  experimental patch operating on the raw float32 adjacency; values are numerically identical
  (`max abs diff = 0.0`) but the Laplacian solve differs at the last bits, shifting one borderline
  case (patch nonteacher benefit 1663 / precision 0.6096 vs production 1662 / 0.6185).
- **Unrestricted Arm C is not a shippable operating point**, satisfying 1 of 3 constraints in
  `choose_operating_point`. The frozen selective point of Experiment 5 satisfies all three, but on
  development data only.
- **Authorization sweep `all`-group figures understate benefit.** The sweep applied its gates to
  teacher cases, which `decision_masks` force-includes after gating. Figures recorded for the frozen
  point come from the production code path; the `nonteacher` figures were identical under both.
- **The frozen operating point was selected on development data.** It must not be re-tuned after
  held-out is examined, or held-out becomes part of model selection.
- **Experiment 6 capped candidates at 20 per scenario** (≈18 examined on average), ordered by the
  same deterministic hash the baseline uses. Exhaustive evaluation of the connected region was not
  run; the structural argument in that section bounds the likely effect, but it was not measured.
- **Selector comparisons use a single fixed comparator.** The hash baseline is one deterministic
  choice, not an average over random in-region draws, so no variance estimate is available for the
  per-scenario deltas.
